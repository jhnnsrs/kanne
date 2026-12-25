# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownParameterType=false, reportUnknownArgumentType=false
# pint's ``Quantity`` resolves to a partially-unknown generic under strict type
# checkers, so any annotation referencing it would otherwise be flagged here.
import re
from functools import cache
from typing import TYPE_CHECKING, Any, ClassVar, TypeAlias, TypeVar, Union
from collections.abc import Awaitable, Callable

from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema

from kanne.vars import get_current_registry

if TYPE_CHECKING:
    import pint

_Q = TypeVar("_Q", bound="PintQuantity")

#: Anything that can be coerced into a dimension quantity at runtime: a unit-bearing
#: string Pint can parse (``"2 s"``), an existing :class:`pint.Quantity`, or another
#: :class:`PintQuantity`. A bare number is intentionally *not* coercible — without a
#: unit it is dimensionless and ambiguous.
CoercibleValue: TypeAlias = Union[str, "pint.Quantity[Any]", "PintQuantity"]


def _to_quantity(v: Any, cls: "type[PintQuantity]") -> "pint.Quantity[Any]":  # noqa: ANN401
    """Coerce a *coercible* value into a :class:`pint.Quantity` of the dimension
    declared by ``cls``, preserving whatever unit the value carries.

    Coercible inputs are: a :class:`PintQuantity`, an existing
    :class:`pint.Quantity`, or a unit-bearing string Pint can parse (``"1 mm"``).
    A bare number is rejected — there is no canonical unit to attach it to.
    """
    import pint

    registry = get_current_registry()
    if isinstance(v, PintQuantity):
        q: "pint.Quantity[Any]" = v._quantity
    elif isinstance(v, pint.Quantity):
        q = v
    elif isinstance(v, str):
        try:
            q = registry(cls._normalize_string(v))
        except pint.UndefinedUnitError as error:
            # An AttributeError of pint's, which pydantic would let through without its field.
            raise ValueError(f"{v!r} is no {cls.__name__}: {error}") from error
    else:
        raise ValueError(
            f"Invalid input for {cls.__name__}: {v!r}. Pass a unit-bearing string "
            f'(e.g. "2 s"), a pint.Quantity, or another PintQuantity — not a bare number.'
        )
    # Pin the value onto the *current* registry. A quantity built from a different
    # pint.UnitRegistry may carry unit/dimension definitions that disagree with
    # ours, and Pint refuses arithmetic across registries — so a foreign quantity
    # would either break later or have its dimensionality compared unreliably
    # (the check below uses the current registry's notion of dimensions). Re-express
    # it here, and fail loudly now if the foreign registry defined the unit
    # differently — or not at all — instead of letting it slip through.
    q = _into_current_registry(q, registry, v, cls)
    # Dimension-locked types enforce their dimensionality; a type with no
    # reference_unit (GenericQuantity) accepts any dimension.
    if cls.reference_unit:
        expected = registry.get_dimensionality(cls.reference_unit)
        if q.dimensionality != expected:
            raise ValueError(
                f"{v!r} has dimensionality {q.dimensionality} but {cls.__name__} "
                f"requires {expected}"
            )
    return q


def _into_current_registry(
    q: "pint.Quantity[Any]",
    registry: Any,  # noqa: ANN401
    original: Any,  # noqa: ANN401
    cls: "type[PintQuantity]",
) -> "pint.Quantity[Any]":
    """Re-express ``q`` on ``registry`` if it came from a different one.

    A no-op when ``q`` already belongs to ``registry`` (the common case). Otherwise
    the unit is re-parsed against the current registry: if that registry defines the
    unit differently — a mismatched dimensionality is caught by the caller — or does
    not define it at all, raise an explicit error rather than store a value tied to a
    foreign registry.
    """
    if q._REGISTRY is registry:
        return q
    import pint

    try:
        return registry.Quantity(q.magnitude, str(q.units))
    except pint.UndefinedUnitError as e:
        raise ValueError(
            f"{original!r} comes from a different pint registry: its unit "
            f"{str(q.units)!r} is not defined in {cls.__name__}'s registry, so the "
            "two registries describe units differently. Build the value from the "
            "current registry — e.g. units from `kanne.units` — rather than a "
            "separate pint.UnitRegistry()."
        ) from e


def _as_operand(value: Any) -> Any:  # noqa: ANN401
    """Promote a :class:`PintQuantity` to a real ``pint.Quantity`` for arithmetic;
    leave everything else (numbers, quantities) untouched so Pint handles it."""
    if isinstance(value, PintQuantity):
        return value.quantity
    return value


class PintQuantity:
    """A dimensionful quantity constrained to a single physical *dimension*.

    Unlike a unit-pegged scalar, a ``PintQuantity`` subclass is not tied to one
    unit: it accepts *any* value of the right dimensionality and preserves the unit
    it was given. The dimension is declared via :attr:`reference_unit` — a unit
    whose dimensionality defines what the type accepts (it is never used as a
    conversion target)::

        Duration("5 ms")              # <Quantity(5, 'millisecond')>, unit preserved
        Duration("1 hour")            # <Quantity(1, 'hour')>
        Duration("3 m")               # raises — wrong dimension
        Duration(5)                   # raises — bare numbers are ambiguous

    For Pydantic (and therefore turms / JSON) it presents as a **string**: it
    validates from a unit-bearing pint string and serializes back to one (abbreviated
    pint format, e.g. ``"5 ms"``), so the matching server library can parse it back
    into a real quantity.

    At runtime it is dimensionful — arithmetic and comparison operators promote it to
    a real :class:`pint.Quantity` (using the registry bound to the current context)::

        Duration("5 ms") + Duration("1 s")        # <Quantity(1005.0, 'millisecond')>
        (Duration("2 s") * 2).to("second")        # <Quantity(4.0, 'second')>
        Duration("1000 ms") == Duration("1 s")    # True — compared dimensionfully
    """

    #: A unit whose *dimensionality* defines what this type accepts. Subclasses must
    #: set it. It is NOT a conversion target — values keep the unit they were given.
    reference_unit: ClassVar[str] = ""

    #: Units a UI should offer as a dropdown for this dimension. These are *proposals*,
    #: not a restriction — any unit of the same dimension remains valid input. Each entry
    #: must be a pint-parseable unit string of this dimension. Empty means a consumer
    #: falls back to just :attr:`reference_unit`.
    proposed_units: ClassVar[tuple[str, ...]] = ()

    #: The declared pint dimensionality string (e.g. ``"[time]"``), for introspection only.
    #: Set on types built via :meth:`GenericQuantity.define` / ``GenericQuantity[...]`` —
    #: either the dimension passed explicitly or the one inferred from :attr:`reference_unit`.
    #: The dimension *lock* still rides :attr:`reference_unit` (see :func:`_to_quantity`),
    #: not this attribute. Empty on the hand-written dimension classes.
    declared_dimension: ClassVar[str] = ""

    #: When True, the type imposes no dimension (any unit-bearing value is accepted) and
    #: an empty :attr:`reference_unit` is permitted. Set via the ``allow_any_dimension``
    #: subclass keyword — see :class:`GenericQuantity`.
    _allow_any_dimension: ClassVar[bool] = False

    __slots__ = ("_quantity",)

    def __init__(self, value: "CoercibleValue") -> None:
        self._quantity: "pint.Quantity[Any]" = _to_quantity(value, type(self))

    def __init_subclass__(
        cls, allow_any_dimension: bool = False, **kwargs: Any
    ) -> None:  # noqa: ANN401
        super().__init_subclass__(**kwargs)
        cls._allow_any_dimension = allow_any_dimension
        if not allow_any_dimension and not cls.reference_unit:
            raise TypeError(f"{cls.__name__} must define a non-empty `reference_unit`")

    @classmethod
    def _normalize_string(cls, value: str) -> str:
        """Hook to rewrite a unit string before Pint parses it.

        Identity by default; :class:`GenericQuantity` overrides it to accept compact
        exponent spelling like ``"cm2"``.
        """
        return value

    # -- numeric / pint bridge -----------------------------------------
    @property
    def quantity(self) -> "pint.Quantity[Any]":
        """This value as a real :class:`pint.Quantity`, in its own unit."""
        return self._quantity

    @property
    def magnitude(self) -> float:
        """The raw magnitude, in the value's own unit."""
        return float(self._quantity.magnitude)

    @property
    def dimensionality(self) -> Any:  # noqa: ANN401
        """The pint dimensionality of this value (e.g. ``[length] / [time]``).

        Useful for :class:`GenericQuantity`, whose dimension is only known at runtime.
        """
        return self._quantity.dimensionality

    def to(self, unit: str) -> "pint.Quantity[Any]":
        """Convert to ``unit`` and return a :class:`pint.Quantity`."""
        return self._quantity.to(unit)

    def to_pint_string(self) -> str:
        """Render as an abbreviated pint string (the wire form), e.g. ``"5 ms"``.

        This doubles as the Pydantic serializer, so ``self`` is whatever sits in
        the field at dump time — which is *not* guaranteed to be a coerced
        :class:`PintQuantity`. Pydantic coerces on construction but not on plain
        attribute assignment, so a later ``obj.field = 5 * ureg.um`` stores the
        raw value untouched and it only blows up here. Detect that and raise an
        explicit error instead of the opaque ``'float' object has no attribute
        '_quantity'`` that Pint would surface.
        """
        if isinstance(self, PintQuantity):
            # The micro sign, whichever of its two spellings the installed pint writes
            # (a Greek mu since 0.26): the wire form does not depend on a version of pint.
            return f"{self._quantity:~}".replace("\u03bc", "\u00b5")
        import pint

        if isinstance(self, pint.Quantity):
            cause = (
                f"a raw pint.Quantity ({self!r}) was assigned straight to the "
                "field. Pydantic only coerces on construction, so a later "
                "`obj.field = 5 * ureg.um` is stored as-is and never wrapped."
            )
        else:
            cause = (
                f"a bare {type(self).__name__} ({self!r}) reached the field with "
                "no unit attached."
            )
        raise TypeError(
            "Cannot serialize a dimension-quantity field: " + cause + " Build the "
            "value through the field so it gets coerced — pass a unit-bearing "
            'string ("5 um"), a pint.Quantity, or a unit from kanne.units — or set '
            "`validate_assignment=True` on the model so assignments are coerced too."
        )

    def __float__(self) -> float:
        return float(self._quantity.magnitude)

    def __int__(self) -> int:
        return int(self._quantity.magnitude)

    def __bool__(self) -> bool:
        return bool(self._quantity.magnitude)

    def __hash__(self) -> int:
        return hash((type(self).reference_unit, self._quantity))

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.to_pint_string()!r})"

    # -- pydantic ------------------------------------------------------
    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source_type: Any,  # noqa: ANN401
        handler: GetCoreSchemaHandler,
    ) -> CoreSchema:
        """Validate from a unit-bearing pint string into ``cls`` and serialize back
        to an abbreviated pint string.

        The wire form is a ``string``: the generated JSON schema is a ``string`` (what
        turms expects) and JSON input must be a string — bare numbers are rejected. In
        Python an existing :class:`pint.Quantity` or :class:`PintQuantity` is also
        accepted.
        """
        ser = core_schema.plain_serializer_function_ser_schema(
            cls.to_pint_string,
            return_schema=core_schema.str_schema(),
            when_used="always",
        )
        return core_schema.json_or_python_schema(
            json_schema=core_schema.no_info_after_validator_function(
                cls._coerce, core_schema.str_schema()
            ),
            python_schema=core_schema.no_info_before_validator_function(
                cls._coerce, core_schema.any_schema()
            ),
            serialization=ser,
        )

    @classmethod
    def _coerce(cls: type[_Q], v: Any) -> _Q:  # noqa: ANN401
        return v if isinstance(v, cls) else cls(v)

    @classmethod
    def validate(cls: type[_Q], value: CoercibleValue) -> _Q:
        """Coerce any *coercible* value into an instance of this dimension type.

        Accepts a unit-bearing string (``"2 s"``), a :class:`pint.Quantity`, or
        another :class:`PintQuantity`; the unit is preserved and the dimensionality
        is checked. This is the same coercion Pydantic applies, exposed for use
        outside a model (and as the hook turms can call)::

            Duration.validate("2 s")          # Duration("2 s")
            Duration.validate("3 m")          # raises — wrong dimension
        """
        return cls(value)

    # -- arithmetic (returns dimensionful pint.Quantity) ---------------
    def __add__(self, other: Any) -> "pint.Quantity[Any]":  # pyright: ignore[reportUnknownMemberType] # noqa: ANN401
        return self.quantity + _as_operand(other)

    def __radd__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return _as_operand(other) + self.quantity

    def __sub__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return self.quantity - _as_operand(other)

    def __rsub__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return _as_operand(other) - self.quantity

    def __mul__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return self.quantity * _as_operand(other)

    def __rmul__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return _as_operand(other) * self.quantity

    def __truediv__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return self.quantity / _as_operand(other)

    def __rtruediv__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return _as_operand(other) / self.quantity

    def __pow__(self, other: Any) -> "pint.Quantity[Any]":  # noqa: ANN401
        return self.quantity ** _as_operand(other)

    def __neg__(self) -> "pint.Quantity[Any]":
        return -self.quantity

    def __pos__(self) -> "pint.Quantity[Any]":
        return +self.quantity

    def __abs__(self) -> "pint.Quantity[Any]":
        return abs(self.quantity)

    # -- comparisons (dimensionful against quantity-like operands) -----
    def __eq__(self, other: object) -> bool:
        import pint

        if isinstance(other, (PintQuantity, pint.Quantity)):
            return bool(self.quantity == _as_operand(other))
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        result = self.__eq__(other)
        if result is NotImplemented:
            return NotImplemented
        return not result

    def __lt__(self, other: Any) -> bool:  # noqa: ANN401
        return bool(self.quantity < _as_operand(other))

    def __le__(self, other: Any) -> bool:  # noqa: ANN401
        return bool(self.quantity <= _as_operand(other))

    def __gt__(self, other: Any) -> bool:  # noqa: ANN401
        return bool(self.quantity > _as_operand(other))

    def __ge__(self, other: Any) -> bool:  # noqa: ANN401
        return bool(self.quantity >= _as_operand(other))


# Backwards-compatible alias for the original base-class name.
PintScalar = PintQuantity


# --- Concrete dimension types ---------------------------------------------
# Each is a real, importable class so turms can reference it by name. Adding a new
# dimension is a one-liner: subclass and set `reference_unit` to any unit of that
# dimension (its *dimensionality* — not the unit itself — is what gets enforced).


class Duration(PintQuantity):
    """A quantity of time (``"5 ms"``, ``"2 s"``, ``"1 hour"``)."""

    reference_unit = "second"
    proposed_units = ("ns", "us", "ms", "s")


class Frequency(PintQuantity):
    """A quantity of frequency (``"50 Hz"``, ``"1 kHz"``)."""

    reference_unit = "hertz"
    proposed_units = ("Hz", "kHz", "MHz")


class Length(PintQuantity):
    """A spatial length (``"2.5 µm"``, ``"1 mm"``, ``"3 m"``)."""

    reference_unit = "meter"
    proposed_units = ("nm", "um", "mm", "m")


class Area(PintQuantity):
    """An area (``"4 µm ** 2"``, ``"2 mm^2"``)."""

    reference_unit = "meter ** 2"
    proposed_units = ("um ** 2", "mm ** 2", "m ** 2")


class Volume(PintQuantity):
    """A volume (``"5 µL"``, ``"2 mL"``)."""

    reference_unit = "liter"
    proposed_units = ("nL", "uL", "mL", "L")


class Velocity(PintQuantity):
    """A velocity / speed (``"3 µm/s"``, ``"2 m/s"``)."""

    reference_unit = "meter / second"
    proposed_units = ("um / s", "mm / s", "m / s")


class Mass(PintQuantity):
    """A mass (``"5 mg"``, ``"2 kg"``)."""

    reference_unit = "gram"
    proposed_units = ("ug", "mg", "g", "kg")


class Temperature(PintQuantity):
    """A temperature (``"310 K"``, ``"37 degC"``)."""

    reference_unit = "kelvin"
    proposed_units = ("degC", "K")


class AmountOfSubstance(PintQuantity):
    """An amount of substance (``"5 mmol"``, ``"2 mol"``)."""

    reference_unit = "mole"
    proposed_units = ("nmol", "umol", "mmol", "mol")


class Concentration(PintQuantity):
    """A molar concentration (``"5 nM"``, ``"2 µM"``, ``"1 mM"``)."""

    reference_unit = "molar"
    proposed_units = ("pM", "nM", "uM", "mM", "M")


class ElectricCurrent(PintQuantity):
    """An electric current (``"5 pA"``, ``"2 nA"``)."""

    reference_unit = "ampere"
    proposed_units = ("pA", "nA", "uA", "mA", "A")


class ElectricPotential(PintQuantity):
    """An electric potential / voltage (``"-70 mV"``, ``"5 V"``)."""

    reference_unit = "volt"
    proposed_units = ("uV", "mV", "V")


class ElectricCharge(PintQuantity):
    """An electric charge (``"5 pC"``, ``"2 nC"``)."""

    reference_unit = "coulomb"
    proposed_units = ("pC", "nC", "C")


class Capacitance(PintQuantity):
    """A capacitance (``"5 pF"``, ``"100 nF"``)."""

    reference_unit = "farad"
    proposed_units = ("pF", "nF", "uF", "F")


class ElectricalConductance(PintQuantity):
    """An electrical conductance (``"5 nS"``, ``"2 µS"``)."""

    reference_unit = "siemens"
    proposed_units = ("nS", "uS", "mS", "S")


class ElectricalResistance(PintQuantity):
    """An electrical resistance (``"100 MΩ"``, ``"5 GΩ"``)."""

    reference_unit = "ohm"
    proposed_units = ("ohm", "kiloohm", "megaohm", "gigaohm")


class Power(PintQuantity):
    """A power (``"5 mW"``, ``"2 W"``)."""

    reference_unit = "watt"
    proposed_units = ("mW", "W")


class Energy(PintQuantity):
    """An energy (``"5 mJ"``, ``"2 J"``)."""

    reference_unit = "joule"
    proposed_units = ("mJ", "J")


class Pressure(PintQuantity):
    """A pressure (``"5 kPa"``, ``"2 bar"``)."""

    reference_unit = "pascal"
    proposed_units = ("Pa", "kPa", "bar")


class MagneticFluxDensity(PintQuantity):
    """A magnetic flux density (``"3 T"``, ``"50 mT"``)."""

    reference_unit = "tesla"
    proposed_units = ("uT", "mT", "T")


class Angle(PintQuantity):
    """A plane angle (``"90 deg"``, ``"1.57 rad"``)."""

    reference_unit = "degree"
    proposed_units = ("deg", "rad")


class Resistivity(PintQuantity):
    """An axial resistivity (NEURON Ra, ``"35.4 Ω*cm"``, ``"100 Ω*cm"``)."""

    reference_unit = "ohm * centimeter"
    proposed_units = ("ohm * centimeter",)


class SpecificCapacitance(PintQuantity):
    """A specific membrane capacitance (NEURON cm, ``"1 µF/cm**2"``)."""

    reference_unit = "farad / centimeter ** 2"
    proposed_units = ("microfarad / centimeter ** 2",)


#: A letter immediately followed by digits denotes an exponent ("cm2" -> "cm**2"),
#: which Pint writes as "**". The lookbehind avoids mangling scientific notation.
_COMPACT_EXPONENT_RE = re.compile(r"(?<![0-9.])([a-zA-Z])(\d+)")


class GenericQuantity(PintQuantity, allow_any_dimension=True):
    """A dimensionful quantity of *any* dimension.

    Like :class:`PintQuantity` it accepts a unit-bearing string (``"0.12 S/cm2"``,
    ``"-54.3 mV"``, ``"2 mM"``), a :class:`pint.Quantity`, or another
    :class:`PintQuantity`, preserves the unit it was given, presents to Pydantic as a
    string, and rejects bare numbers. Unlike the dimension-locked types it enforces
    *no* particular dimension — use it where the expected dimension is only known at
    runtime (e.g. a value whose unit is declared elsewhere), then check
    :attr:`dimensionality` yourself. Compact exponent spelling (``"S/cm2"``) is
    accepted as a convenience::

        class SectionParam(BaseModel):
            value: GenericQuantity

        SectionParam(value="0.12 S/cm2").value.dimensionality   # [current] ** 2 ...
        SectionParam(value=0.12)                                 # raises — bare number

    **Parametrized aliases.** Subscripting (or :meth:`define`) builds a *dimension-locked*
    subclass on the fly — a lightweight alternative to hand-writing one. The first argument
    may be a pint dimension string (it contains ``[``); if omitted, the dimension is inferred
    from the reference unit. Remaining arguments are proposed units::

        type Duration = GenericQuantity["[time]", "µs", "ms", "s"]  # dim asserted vs unit
        type Length   = Quantity["µm", "nm", "mm"]                  # dim inferred ([length])
        Duration = GenericQuantity.define("µs", "ms", "s", dimension="[time]")  # same, typed

        class Sweep(BaseModel):
            step: Duration          # validates dimension, keeps the given unit

    The subscript form is validated at *runtime* only — a bare unit string or a list of
    proposed units is not a valid static type argument, so type checkers will flag
    ``GenericQuantity[...]``; use :meth:`define` (returns ``type[GenericQuantity]``) where a
    type-checker-clean spelling matters.

    Such aliases also work directly as rekuest-next function-parameter annotations
    (``def f(x: Quantity["[length]", "µm"]): ...``) — rekuest reflects any
    :class:`PintQuantity` subclass with a non-empty :attr:`reference_unit` into a QUANTITY
    port. A *bare*, unparametrized ``GenericQuantity`` has no reference unit and so cannot
    form such a port; parametrize it for that use.
    """

    reference_unit = ""  # no fixed dimension; any unit-bearing value is accepted

    @classmethod
    def _normalize_string(cls, value: str) -> str:
        return _COMPACT_EXPONENT_RE.sub(r"\1**\2", value)

    @classmethod
    def define(
        cls, reference_unit: str, *proposed_units: str, dimension: str = ""
    ) -> "type[GenericQuantity]":
        """Build a dimension-locked quantity type defaulting to ``reference_unit`` and
        offering ``proposed_units``.

        ``dimension`` is optional — omit it to infer the dimension from the unit, or pass a
        pint dimension string (``"[length]"``) to *assert* it (a mismatch raises
        :class:`TypeError`). This is the static-checker-clean alternative to the
        ``GenericQuantity[...]`` subscript form; the two return the same cached class object.
        """
        # Normalize compact-exponent spelling ("A/cm2" -> "A/cm**2") in the declared units so
        # they parse as real pint units, and so both spellings resolve to one cached class.
        reference_unit = cls._normalize_string(reference_unit)
        proposed = tuple(cls._normalize_string(u) for u in proposed_units)
        return _define_quantity(dimension, reference_unit, proposed)

    def __class_getitem__(cls, item: Any) -> "type[GenericQuantity]":  # noqa: ANN401
        """Runtime-validated subscript sugar for :meth:`define`.

        ``GenericQuantity["[time]", "µs", "ms", "s"]`` -> dimension ``[time]``, reference unit
        ``µs``, proposed units ``ms``/``s``. A leading pint dimension string is detected
        because it contains ``[``; drop it (``GenericQuantity["µs", "ms"]``) to infer the
        dimension from the unit.
        """
        params = list(item) if isinstance(item, tuple) else [item]
        if params and "[" in params[0]:  # leading pint dimension string
            dimension, rest = params[0], params[1:]
        else:  # dimension omitted -> infer from the reference unit
            dimension, rest = "", params
        if not rest:
            raise TypeError("GenericQuantity[...] expects at least a reference unit")
        reference_unit, *proposed = rest
        return cls.define(reference_unit, *proposed, dimension=dimension)


#: Short, natural name for :class:`GenericQuantity` — reads well subscripted, e.g.
#: ``Quantity["[length]", "µm"]`` or ``Quantity["µs", "ms", "s"]``.
Quantity = GenericQuantity


@cache
def _define_quantity(
    dimension: str, reference_unit: str, proposed_units: tuple[str, ...]
) -> "type[GenericQuantity]":
    """Synthesize (and cache) a dimension-locked :class:`GenericQuantity` subclass.

    The cache is load-bearing twice over: equal parameters return the *same* class object
    (stable identity, so :data:`DEFAULT_COERCERS` and repeated alias evaluation stay
    consistent), and it keeps every synthesized class alive for the process lifetime — which
    rekuest-next's reverse ``reference_unit`` lookup relies on, as it walks
    ``PintQuantity.__subclasses__()`` when expanding a wire value back into a quantity.
    """
    import pint

    reg = get_current_registry()
    if dimension:
        # Explicit dimension: assert the reference unit belongs to it (catch typos). Skipped
        # silently if the unit/dimension can't be resolved in the current registry yet (e.g.
        # a custom unit only defined inside a later Kanne context) — the per-value lock in
        # `_to_quantity` still enforces dimensionality at validation time regardless.
        try:
            if reg.get_dimensionality(reference_unit) != reg.get_dimensionality(
                dimension
            ):
                raise TypeError(
                    f"reference unit {reference_unit!r} is not of dimension {dimension!r}"
                )
        except pint.UndefinedUnitError:
            pass
        resolved = dimension
    else:
        # No dimension given: infer it from the reference unit for the class name and
        # `declared_dimension`. The dimension lock still rides `reference_unit`.
        try:
            resolved = str(reg.get_dimensionality(reference_unit))
        except pint.UndefinedUnitError:
            resolved = ""
    cls = type(
        f"GenericQuantity[{resolved or reference_unit}]",
        (GenericQuantity,),
        {
            "reference_unit": reference_unit,  # drives the dimension lock; the unit is kept
            # Always offer at least the reference unit as a proposal (matches rekuest's own
            # `proposed_units_of` fallback), so a dropdown is never empty.
            "proposed_units": proposed_units or (reference_unit,),
            "declared_dimension": resolved,  # introspection only
            "__doc__": f"A {resolved or reference_unit} quantity "
            f"(default unit {reference_unit!r}).",
        },
    )
    DEFAULT_COERCERS[cls] = aserialize_pint  # rath link matches by exact type()
    return cls


# --- Unit and Dimension scalars -------------------------------------------
# Validated *metadata* strings (not quantities): a Unit is a parseable pint unit
# ("mV", "S/cm2"); a Dimension is a parseable pint dimensionality ("[length]").
# Both accept the arbitrary-units opt-out ("a.u.") and present to Pydantic as strings.

#: Deliberate opt-out for arbitrary units — a normalized signal with no defined
#: physical dimension. Explicit, so a typo'd real unit still fails. "au" is excluded
#: (it is pint's astronomical unit).
ARBITRARY_UNIT = "a.u."
ARBITRARY_DIMENSION = "[arbitrary]"
_ARBITRARY_SPELLINGS = frozenset(
    {"a.u.", "a.u", "arb", "arbitrary unit", "arbitrary units", "arbitrary_unit"}
)


def is_arbitrary_unit(text: object) -> bool:
    """True if ``text`` is a recognized spelling of arbitrary units (``"a.u."``)."""
    return isinstance(text, str) and text.strip().lower() in _ARBITRARY_SPELLINGS


def _render_dimensionality(dims: Any) -> str:  # noqa: ANN401
    """Deterministic, order-stable string form of a pint dimensionality."""
    positive = sorted((d, e) for d, e in dims.items() if e > 0)
    negative = sorted((d, e) for d, e in dims.items() if e < 0)
    if not positive and not negative:
        return "dimensionless"

    def term(d: str, e: Any) -> str:  # noqa: ANN401
        e = abs(e)
        return d if e == 1 else f"{d} ** {e:g}"

    rendered = " * ".join(term(d, e) for d, e in positive) if positive else "1"
    for d, e in negative:
        rendered += f" / {term(d, e)}"
    return rendered


def parse_unit(raw: object) -> str:
    """Validate that ``raw`` is a parseable pint unit and return it (given spelling
    preserved; compact ``"cm2"`` accepted). Rejects a quantity (``"5 mV"``), a bare
    number, an unknown unit, a dimension, or empty. ``"a.u."`` is accepted."""
    if not isinstance(raw, str):
        raise ValueError(f"Unit: expected a unit string, got {raw!r}")
    text = raw.strip()
    if not text:
        raise ValueError("Unit: an empty string is not a unit")
    if is_arbitrary_unit(text):
        return ARBITRARY_UNIT
    normalized = _COMPACT_EXPONENT_RE.sub(r"\1**\2", text)
    try:
        get_current_registry().Unit(normalized)
    except Exception as exc:
        raise ValueError(f"Unit: {raw!r} is not a valid unit: {exc}") from exc
    return text


def parse_dimension(raw: object) -> str:
    """Validate that ``raw`` is a parseable pint dimensionality and return its
    canonical, order-stable form. A unit is accepted and reduced to its dimensionality;
    ``"dimensionless"``/empty canonicalize to ``"dimensionless"`` and ``"a.u."`` to
    ``"[arbitrary]"``."""
    if not isinstance(raw, str):
        raise ValueError(f"Dimension: expected a dimension string, got {raw!r}")
    text = raw.strip()
    if is_arbitrary_unit(text) or text == ARBITRARY_DIMENSION:
        return ARBITRARY_DIMENSION
    if not text or text == "dimensionless":
        return "dimensionless"
    normalized = _COMPACT_EXPONENT_RE.sub(r"\1**\2", text)
    try:
        dims = get_current_registry().get_dimensionality(normalized)
    except Exception as exc:
        raise ValueError(
            f"Dimension: {raw!r} is not a valid pint dimension: {exc}"
        ) from exc
    return _render_dimensionality(dims)


def _string_scalar_schema(coerce: "Callable[[Any], Any]") -> CoreSchema:
    return core_schema.no_info_after_validator_function(
        coerce,
        core_schema.str_schema(),
        serialization=core_schema.plain_serializer_function_ser_schema(
            str, return_schema=core_schema.str_schema(), when_used="always"
        ),
    )


class Unit(str):
    """A physical unit of measurement (``"mV"``, ``"S/cm2"``, ``"second"``, ``"a.u."``).

    A ``str`` subclass validated against the current pint registry — a bad unit, a bare
    quantity (``"5 mV"``), or a dimension is rejected. Compact spelling (``"cm2"``) is
    accepted and the given spelling preserved. Presents to Pydantic as a string.
    """

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source_type: Any,
        handler: GetCoreSchemaHandler,  # noqa: ANN401
    ) -> CoreSchema:
        return _string_scalar_schema(lambda v: cls(parse_unit(v)))


class Dimension(str):
    """A physical dimension (``"[length]"``, ``"[current] / [length] ** 2"``, ``"dimensionless"``, ``"[arbitrary]"``).

    A ``str`` subclass validated against the current pint registry and canonicalized to an
    order-stable string. A unit expression is accepted and reduced to its dimensionality.
    """

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source_type: Any,
        handler: GetCoreSchemaHandler,  # noqa: ANN401
    ) -> CoreSchema:
        return _string_scalar_schema(lambda v: cls(parse_dimension(v)))


UnitCoercible: TypeAlias = str
DimensionCoercible: TypeAlias = str


# --- Coercible aliases ----------------------------------------------------
# Stable public names describing what each dimension type accepts as runtime input:
# a unit-bearing pint string (``"2 s"``), a :class:`pint.Quantity`, or another
# :class:`PintQuantity`. They are all :data:`CoercibleValue`.
#
# These are *input typing hints* — e.g. for the signature of a helper that builds a
# quantity — not Pydantic field annotations: ``CoercibleValue`` is a Union containing
# ``pint.Quantity``, which has no Pydantic core schema, so a model field annotated with
# one would fail to build. Use the dimension type directly as a field type
# (``exposure: Duration``); its validator already accepts a string and coerces it.
Coercible: TypeAlias = CoercibleValue

DurationCoercible: TypeAlias = CoercibleValue
FrequencyCoercible: TypeAlias = CoercibleValue
LengthCoercible: TypeAlias = CoercibleValue
AreaCoercible: TypeAlias = CoercibleValue
VolumeCoercible: TypeAlias = CoercibleValue
VelocityCoercible: TypeAlias = CoercibleValue
MassCoercible: TypeAlias = CoercibleValue
TemperatureCoercible: TypeAlias = CoercibleValue
AmountOfSubstanceCoercible: TypeAlias = CoercibleValue
ConcentrationCoercible: TypeAlias = CoercibleValue
ElectricCurrentCoercible: TypeAlias = CoercibleValue
ElectricPotentialCoercible: TypeAlias = CoercibleValue
ElectricChargeCoercible: TypeAlias = CoercibleValue
CapacitanceCoercible: TypeAlias = CoercibleValue
ElectricalConductanceCoercible: TypeAlias = CoercibleValue
ElectricalResistanceCoercible: TypeAlias = CoercibleValue
PowerCoercible: TypeAlias = CoercibleValue
EnergyCoercible: TypeAlias = CoercibleValue
PressureCoercible: TypeAlias = CoercibleValue
MagneticFluxDensityCoercible: TypeAlias = CoercibleValue
AngleCoercible: TypeAlias = CoercibleValue
ResistivityCoercible: TypeAlias = CoercibleValue
SpecificCapacitanceCoercible: TypeAlias = CoercibleValue
GenericQuantityCoercible: TypeAlias = CoercibleValue


# --- Serialization helpers (used by the rath contrib link) ----------------


async def aserialize_pint(q: PintQuantity) -> str:
    """Render a dimension quantity as its abbreviated pint string for the wire
    (e.g. when sending GraphQL variables). The unit is preserved."""
    return q.to_pint_string()


Coercer = Callable[[Any], Awaitable[Any]]

#: Map every dimension type to the shared string serializer. Serialization no longer
#: depends on a target unit, so they all share :func:`aserialize_pint`.
DEFAULT_COERCERS: dict[Any, Coercer] = {
    cls: aserialize_pint
    for cls in (
        Duration,
        Frequency,
        Length,
        Area,
        Volume,
        Velocity,
        Mass,
        Temperature,
        AmountOfSubstance,
        Concentration,
        ElectricCurrent,
        ElectricPotential,
        ElectricCharge,
        Capacitance,
        ElectricalConductance,
        ElectricalResistance,
        Power,
        Energy,
        Pressure,
        MagneticFluxDensity,
        Angle,
        Resistivity,
        SpecificCapacitance,
        GenericQuantity,
    )
}
