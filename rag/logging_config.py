"""Centralized logging configuration for the RAG engine."""

import logging
import sys
import time

from rag.config import RAG_LOG_LEVEL


def configure_logging() -> None:
    """Configure application logs without exposing request data."""

    logger = logging.getLogger("rag")

    logger.setLevel(RAG_LOG_LEVEL)

    logger.propagate = False

    for handler in logger.handlers:

        if getattr(handler, "_rag_managed_handler", False):

            handler.setLevel(RAG_LOG_LEVEL)

            return

    handler = logging.StreamHandler(sys.stdout)

    handler.setLevel(RAG_LOG_LEVEL)

    formatter = logging.Formatter(
        fmt=(
            "%(asctime)sZ | "
            "%(levelname)s | "
            "%(name)s | "
            "%(message)s"
        ),
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    formatter.converter = time.gmtime

    handler.setFormatter(formatter)

    handler._rag_managed_handler = True

    logger.addHandler(handler)
