"""The registry class. Importing this imports pint, which nothing needs before a value."""

from typing import Any

import pint


class KanneRegistry(pint.UnitRegistry[Any]):
    """Custom Pint UnitRegistry for Kanne with predefined units."""
