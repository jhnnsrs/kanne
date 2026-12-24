"""The global registry. pint is imported when a registry is first asked for."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from kanne.pint_registry import KanneRegistry as KanneRegistry
else:

    def __getattr__(name: str) -> Any:  # noqa: ANN401
        if name == "KanneRegistry":
            from kanne.pint_registry import KanneRegistry

            return KanneRegistry
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


GLOBAL_REGISTRY: "KanneRegistry | None" = None


def get_global_registry() -> "KanneRegistry":
    """Get or create the global KanneRegistry instance."""
    global GLOBAL_REGISTRY
    if GLOBAL_REGISTRY is None:
        from kanne.pint_registry import KanneRegistry

        # ``autoconvert_offset_to_baseunit`` lets offset units (degC, degF) be used
        # in multiplication and string parsing — so ``"37 degC"`` / ``37 * degC``
        # work like any other unit instead of raising OffsetUnitCalculusError.
        GLOBAL_REGISTRY = KanneRegistry(autoconvert_offset_to_baseunit=True)
    return GLOBAL_REGISTRY


def reset_global_registry() -> None:
    """Reset the global KanneRegistry instance."""
    global GLOBAL_REGISTRY
    GLOBAL_REGISTRY = None
