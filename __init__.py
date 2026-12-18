"""Hermes Repetition Guard. Intercepts only new, eligible tool-call replies."""

from __future__ import annotations

import logging
from functools import partial

from . import history

logger = logging.getLogger(__name__)


def observe_execution(request, next_call, *, observe_only=True, **context):
    """Pass along the exact request. Never catch or retry a provider failure."""
    try:
        ticket = history.begin(request, context)
    except Exception as error:
        # Do not log exception text. It may contain a provider payload.
        logger.warning("Repetition guard skipped request (%s)", type(error).__name__)
        ticket = None

    response = next_call(request)
    if ticket is None:
        return response
    try:
        candidate, removed = history.incoming(
            request, response, ticket, observe_only=observe_only
        )
    except Exception as error:
        logger.warning(
            "Repetition guard kept original reply (%s)", type(error).__name__
        )
        return response
    if removed:
        logger.info(
            "Repetition guard mode=%s candidate_chars=%d",
            "observe" if observe_only else "fold",
            removed,
        )
    return candidate


def register(ctx):
    """Use one middleware only. Incompatible hosts should report a clear error."""
    install = getattr(ctx, "register_middleware", None)
    if not callable(install):
        raise RuntimeError("Hermes with llm_execution middleware is required")
    read = getattr(ctx, "get_config", None)
    mode = read("mode", "observe") if callable(read) else "observe"
    if mode not in ("observe", "fold"):
        raise ValueError("mode must be observe or fold")
    install("llm_execution", partial(observe_execution, observe_only=mode == "observe"))
    logger.info("hermes-repetition-guard registered mode=%s", mode)
