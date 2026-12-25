"""GenericQuantity: a dimension-agnostic quantity usable as a Pydantic field."""

import pytest
import pint
from pydantic import BaseModel, ValidationError
from typing_extensions import TypeAliasType

from kanne.kanne import Kanne
from kanne.registry import KanneRegistry
from kanne import GenericQuantity, Quantity, ElectricPotential
from kanne.scalars import DEFAULT_COERCERS, aserialize_pint


class Model(BaseModel):
    value: GenericQuantity


@pytest.fixture(autouse=True)
def _registry():
    with Kanne(registry=KanneRegistry()):
        yield


# --- acceptance across dimensions --------------------------------------------


@pytest.mark.parametrize(
    "raw",
    ["0.12 S/cm2", "-54.3 mV", "2 mM", "1 mA/cm2", "35.4 ohm*cm", "0.5 dimensionless"],
)
def test_accepts_any_dimension(raw):
    m = Model(value=raw)
    assert isinstance(m.value, GenericQuantity)


def test_compact_exponent_spelling_accepted():
    # "cm2" (not pint-parseable on its own) is normalized to "cm**2", so the two
    # spellings yield the same dimensionality.
    assert Model(value="0.12 S/cm2").value.dimensionality == Model(
        value="0.12 S/cm**2"
    ).value.dimensionality


def test_preserves_given_unit():
    m = Model(value="10 mV")
    # unit is kept (not converted to a reference); serializes back abbreviated.
    assert "mV" in m.value.to_pint_string()


def test_dimensionality_is_exposed():
    volts = Model(value="10 mV").value.dimensionality
    amps = Model(value="1 mA/cm2").value.dimensionality
    assert volts != amps


# --- rejection ---------------------------------------------------------------


def test_bare_number_rejected():
    # A bare number has no unit -> ValueError, surfaced by pydantic as a ValidationError.
    with pytest.raises(ValidationError):
        Model(value=0.12)


def test_unparseable_unit_rejected():
    # Unparseable units raise a pint error (library convention: some Exception).
    with pytest.raises(Exception):
        Model(value="0.12 notaunit")


# --- pydantic round-trip -----------------------------------------------------


def test_json_round_trip_is_a_string():
    m = Model(value="0.12 S/cm2")
    dumped = m.model_dump(mode="json")
    assert isinstance(dumped["value"], str)
    # re-validates from the serialized string
    assert isinstance(Model(**dumped).value, GenericQuantity)


def test_json_schema_is_string():
    assert Model.model_json_schema()["properties"]["value"]["type"] == "string"


# --- interop with a dimension-locked type ------------------------------------


def test_accepts_a_pintquantity_instance():
    m = Model(value=ElectricPotential("10 mV"))
    assert "mV" in m.value.to_pint_string()


# --- parametrized aliases (Quantity[...] / GenericQuantity.define) ------------


def test_subscript_alias_locks_dimension_and_round_trips():
    # What `type Duration = ...` makes, spelled so that Python 3.11 can read it too.
    Duration = TypeAliasType("Duration", Quantity["[length]", "µm", "nm", "mm"])

    class M(BaseModel):
        dur: Duration

    m = M(dur="5 mm")
    assert isinstance(m.dur, GenericQuantity)
    # the given unit is preserved, not converted to the reference unit
    assert "mm" in m.dur.to_pint_string()
    dumped = m.model_dump(mode="json")
    assert dumped["dur"] == "5 mm"
    assert isinstance(M(**dumped).dur, GenericQuantity)
    # wrong dimension is rejected
    with pytest.raises(ValidationError):
        M(dur="3 s")


def test_dimension_is_inferred_when_omitted():
    inferred = Quantity["µm"]
    assert inferred.declared_dimension == "[length]"
    assert inferred.reference_unit == "µm"

    class M(BaseModel):
        length: inferred

    assert "nm" in M(length="200 nm").length.to_pint_string()
    with pytest.raises(ValidationError):
        M(length="3 s")


def test_subscript_and_define_share_the_same_cached_class():
    from_subscript = Quantity["[length]", "µm", "nm", "mm"]
    from_factory = Quantity.define("µm", "nm", "mm", dimension="[length]")
    assert from_subscript is from_factory
    # proposed units and dimension are carried through
    assert from_factory.proposed_units == ("nm", "mm")
    assert from_factory.declared_dimension == "[length]"
    # each synthesized class registers a serializer for the rath link
    assert DEFAULT_COERCERS.get(from_factory) is aserialize_pint


def test_mismatched_dimension_and_unit_is_rejected():
    # "m" is [length], not [time] -> the declared dimension contradicts the reference unit.
    with pytest.raises(TypeError):
        Quantity.define("m", dimension="[time]")


def test_compact_exponent_spelling_inherited_by_aliases():
    # the alias subclasses GenericQuantity, so "cm2" -> "cm**2" normalization still applies
    CurrentDensity = Quantity["[current] / [length] ** 2", "A/cm2"]

    class M(BaseModel):
        j: CurrentDensity

    assert M(j="1 mA/cm2").j.dimensionality == M(j="1 mA/cm**2").j.dimensionality
