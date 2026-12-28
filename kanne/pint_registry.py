"""The registry class. Importing this imports pint, which nothing needs before a value."""

from typing import Any

import pint

#: What pint does not know, each converting to no other unit. HU, a CT's numbers: a scale with
#: its nothing at water's. What a detector counted: photons, electrons, or the steps of its
#: converter (analog-to-digital units), which are neither.
DEFINITIONS = (
    "hounsfield_unit = [hounsfield] = HU = hounsfield",
    "photon = [photon]",
    "electron = [electron]",
    "adu = [adu] = _ = ADU",
)


class KanneRegistry(pint.UnitRegistry[Any]):
    """Custom Pint UnitRegistry for Kanne with predefined units."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # noqa: ANN401
        super().__init__(*args, **kwargs)
        for definition in DEFINITIONS:
            self.define(definition)
