
"""Public interface of the RAG engine.

Public functions are imported lazily to avoid loading
models or initializing external clients during package
initialization.
"""

from importlib import import_module


__all__ = [
    "retrieve_chunks",
    "query_rag",
    "generate_answer",
    "build_sources"
]


_LAZY_IMPORTS = {
    "retrieve_chunks": (
        "rag.retriever",
        "retrieve_chunks"
    ),
    "query_rag": (
        "rag.pipeline",
        "query_rag"
    ),
    "generate_answer": (
        "rag.pipeline",
        "generate_answer"
    ),
    "build_sources": (
        "rag.pipeline",
        "build_sources"
    )
}


def __getattr__(name):
    """Resolve public functions only when requested."""

    if name not in _LAZY_IMPORTS:

        raise AttributeError(
            f"module {__name__!r} "
            f"has no attribute {name!r}"
        )

    module_name, attribute_name = _LAZY_IMPORTS[name]

    module = import_module(module_name)

    value = getattr(
        module,
        attribute_name
    )

    # Cache the resolved public function.

    globals()[name] = value

    return value


def __dir__():
    """Expose lazy public functions during introspection."""

    return sorted(
        set(globals()) | set(__all__)
    )
