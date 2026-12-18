"""Host integration example for models that consume plain reasoning text.

Call only AFTER the host validates the complete original history and matches
all pending tool receipts. This module does not authenticate any messages.
It never runs just because you installed the Hermes plugin.
"""

from __future__ import annotations

from dataclasses import dataclass

if __package__:
    from .detector import _HistoryBursts
else:
    from detector import _HistoryBursts


@dataclass(frozen=True)
class VerifiedStep:
    """One already validated batch, even if several tools ran in parallel.

    The host sets eligible only for a new private, closed tool batch. Never
    opt in signed, imported, unfinished or failed-to-assemble data.
    """

    reasoning: str
    eligible: bool = False


def render_steps(steps: list[VerifiedStep]) -> list[str]:
    """Compute a detached prompt view from original, ordered workflow events.

    Use the same returned view for token accounting and generation. Rebuild
    from originals on the next append. Start over on a new workflow or rebase.
    """
    scan = _HistoryBursts()
    return [
        scan.clean(step.reasoning)
        if step.eligible is True and isinstance(step.reasoning, str)
        else step.reasoning
        for step in steps
    ]
