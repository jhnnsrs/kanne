"""Client-side Unit and Dimension scalars (Pydantic-usable validated strings)."""

import pytest
from pydantic import BaseModel, ValidationError

from kanne.kanne import Kanne
from kanne.registry import KanneRegistry
from kanne import Unit, Dimension
from kanne.scalars import parse_dimension


class UModel(BaseModel):
    u: Unit


class DModel(BaseModel):
    d: Dimension


@pytest.fixture(autouse=True)
def _registry():
    with Kanne(registry=KanneRegistry()):
        yield


# --- Unit --------------------------------------------------------------------


@pytest.mark.parametrize("unit", ["mV", "S/cm2", "second", "mS/cm2", "dimensionless"])
def test_unit_accepts_valid_units(unit):
    assert UModel(u=unit).u == unit  # spelling preserved


def test_unit_rejects_unknown_quantity_dimension_empty():
    for bad in ["notaunit", "5 mV", "[length]", "   "]:
        with pytest.raises(ValidationError):
            UModel(u=bad)


def test_unit_serializes_as_string():
    dumped = UModel(u="mV").model_dump(mode="json")
    assert dumped == {"u": "mV"} and isinstance(dumped["u"], str)
    assert UModel(**dumped).u == "mV"


def test_unit_json_schema_is_string():
    assert UModel.model_json_schema()["properties"]["u"]["type"] == "string"


# --- Dimension ---------------------------------------------------------------


def test_dimension_accepts_and_canonicalizes():
    assert DModel(d="[length]").d == "[length]"
    # a unit is reduced to its (order-stable) dimensionality
    assert DModel(d="S/cm2").d == parse_dimension("mS/cm**2")
    assert DModel(d="dimensionless").d == "dimensionless"


def test_dimension_rejects_bogus():
    with pytest.raises(ValidationError):
        DModel(d="[bogus]")


# --- arbitrary units (a.u.) --------------------------------------------------


@pytest.mark.parametrize("spelling", ["a.u.", "A.U.", "arbitrary units", "arb"])
def test_arbitrary_unit_and_dimension(spelling):
    assert UModel(u=spelling).u == "a.u."
    assert DModel(d=spelling).d == "[arbitrary]"


def test_bare_au_is_astronomical_unit_not_arbitrary():
    assert UModel(u="au").u == "au"
    assert DModel(d="au").d != "[arbitrary]"


# --- Hounsfield units --------------------------------------------------------


def test_hounsfield_is_a_unit_of_its_own():
    assert UModel(u="HU").u == "HU"
    assert DModel(d="HU").d == "[hounsfield]"


def test_what_a_detector_counts_is_no_plain_number():
    dimensions = [DModel(d=unit).d for unit in ("photons", "electron", "ADU", "count")]
    assert dimensions == ["[photon]", "[electron]", "[adu]", "dimensionless"]
