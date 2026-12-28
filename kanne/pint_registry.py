"""The registry class. Importing this imports pint, which nothing needs before a value."""

from typing import Any

import pint

#: What pint does not know. HU, a CT's numbers: a scale with its nothing at water's, which
#: converts to no other unit.
DEFINITIONS = ("hounsfield_unit = [hounsfield] = HU = hounsfield",)


class KanneRegistry(pint.UnitRegistry[Any]):
    """Custom Pint UnitRegistry for Kanne with predefined units."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # noqa: ANN401
        super().__init__(*args, **kwargs)
        for definition in DEFINITIONS:
            self.define(definition)
