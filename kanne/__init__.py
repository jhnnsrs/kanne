# pyright: reportUnknownVariableType=false
# The re-exported ``*Coercible`` aliases contain ``pint.Quantity``, which resolves to
# a partially-unknown generic under strict type checkers; suppress at the import site.
from typing import TYPE_CHECKING, Any

from .scalars import (
    PintQuantity,
    PintScalar,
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
    Quantity,
    Unit,
    Dimension,
    CoercibleValue,
    Coercible,
    DurationCoercible,
    FrequencyCoercible,
    LengthCoercible,
    AreaCoercible,
    VolumeCoercible,
    VelocityCoercible,
    MassCoercible,
    TemperatureCoercible,
    AmountOfSubstanceCoercible,
    ConcentrationCoercible,
    ElectricCurrentCoercible,
    ElectricPotentialCoercible,
    ElectricChargeCoercible,
    CapacitanceCoercible,
    ElectricalConductanceCoercible,
    ElectricalResistanceCoercible,
    PowerCoercible,
    EnergyCoercible,
    PressureCoercible,
    MagneticFluxDensityCoercible,
    AngleCoercible,
    ResistivityCoercible,
    SpecificCapacitanceCoercible,
    GenericQuantityCoercible,
    UnitCoercible,
    DimensionCoercible,
)
from .helpers import define_unit
from .vars import get_current_registry

if TYPE_CHECKING:
    from .units import (
        registry,
        s, ms, us, ns, minute, hour,
        Hz, kHz, MHz,
        m, cm, mm, um, nm,
        L, mL, uL, nL,
        kg, g, mg, ug,
        K, degC,
        mol, mmol, umol, nmol,
        M, mM, uM, nM, pM,
        A, mA, uA, nA, pA,
        V, mV, uV,
        C, nC, pC,
        F, uF, nF, pF,
        S, mS, uS, nS,
        ohm, kohm, Mohm, Gohm,
        W, mW,
        J, mJ,
        Pa, kPa, bar,
    )
else:
    # Importing kanne does not import pint: the units, and the registry they are of, are
    # made when one is first used.
    del registry  # the submodule of that name, which the instance takes the place of

    def __getattr__(name: str) -> Any:  # noqa: ANN401
        if name in __all__:
            from . import units

            value = globals()[name] = getattr(units, name)
            return value
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "define_unit",
    "get_current_registry",
    # base
    "PintQuantity",
    "PintScalar",
    # dimension types
    "Duration",
    "Frequency",
    "Length",
    "Area",
    "Volume",
    "Velocity",
    "Mass",
    "Temperature",
    "AmountOfSubstance",
    "Concentration",
    "ElectricCurrent",
    "ElectricPotential",
    "ElectricCharge",
    "Capacitance",
    "ElectricalConductance",
    "ElectricalResistance",
    "Power",
    "Energy",
    "Pressure",
    "MagneticFluxDensity",
    "Angle",
    "Resistivity",
    "SpecificCapacitance",
    "GenericQuantity",
    "Quantity",
    "Unit",
    "Dimension",
    # coercible input aliases
    "CoercibleValue",
    "Coercible",
    "DurationCoercible",
    "FrequencyCoercible",
    "LengthCoercible",
    "AreaCoercible",
    "VolumeCoercible",
    "VelocityCoercible",
    "MassCoercible",
    "TemperatureCoercible",
    "AmountOfSubstanceCoercible",
    "ConcentrationCoercible",
    "ElectricCurrentCoercible",
    "ElectricPotentialCoercible",
    "ElectricChargeCoercible",
    "CapacitanceCoercible",
    "ElectricalConductanceCoercible",
    "ElectricalResistanceCoercible",
    "PowerCoercible",
    "EnergyCoercible",
    "PressureCoercible",
    "MagneticFluxDensityCoercible",
    "AngleCoercible",
    "ResistivityCoercible",
    "SpecificCapacitanceCoercible",
    "GenericQuantityCoercible",
    "UnitCoercible",
    "DimensionCoercible",
    # units registry
    "registry",
    # time
    "s", "ms", "us", "ns", "minute", "hour",
    # frequency
    "Hz", "kHz", "MHz",
    # length
    "m", "cm", "mm", "um", "nm",
    # volume
    "L", "mL", "uL", "nL",
    # mass
    "kg", "g", "mg", "ug",
    # temperature
    "K", "degC",
    # amount of substance
    "mol", "mmol", "umol", "nmol",
    # concentration
    "M", "mM", "uM", "nM", "pM",
    # electric current
    "A", "mA", "uA", "nA", "pA",
    # electric potential
    "V", "mV", "uV",
    # electric charge
    "C", "nC", "pC",
    # capacitance
    "F", "uF", "nF", "pF",
    # electrical conductance
    "S", "mS", "uS", "nS",
    # electrical resistance
    "ohm", "kohm", "Mohm", "Gohm",
    # power
    "W", "mW",
    # energy
    "J", "mJ",
    # pressure
    "Pa", "kPa", "bar",
]
