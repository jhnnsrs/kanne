"""pint is imported when a value needs it, and not by ``import kanne``."""

import subprocess
import sys


def _run(script: str) -> None:
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_declaring_a_model_does_not_import_pint():
    _run("""
import sys
import kanne, kanne.scalars, kanne.registry, kanne.vars
from pydantic import BaseModel

class Exposure(BaseModel):
    time: kanne.Duration
    unit: kanne.Unit | None = None

assert "pint" not in sys.modules
assert Exposure(time="5 ms").model_dump() == {"time": "5 ms", "unit": None}
assert "pint" in sys.modules
""")


def test_units_and_the_registry_are_found_on_the_package():
    _run("""
import pint
import kanne.registry
from kanne import mV, registry
from kanne.registry import KanneRegistry, get_global_registry

assert registry is get_global_registry() is kanne.registry
assert isinstance(registry, KanneRegistry)
assert kanne.mV is mV and isinstance(mV, pint.Unit)
assert "mV" in kanne.__all__ and not hasattr(kanne, "furlong_per_fortnight")
""")


def test_a_star_import_has_everything():
    _run("from kanne import *; assert registry is not None and (5 * ms).to(s).magnitude == 0.005")
