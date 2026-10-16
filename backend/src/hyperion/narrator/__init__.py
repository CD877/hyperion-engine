"""Legacy narration library exports.

The HTTP caller-fact endpoint is disabled with503. Canonical evidence projection
lives in narrator.evidence and requires trusted saved-item lookup before any
future provider activation. This legacy callable is not the ranking/reason path.
"""

from hyperion.narrator.caller import NarratorError, NarratorUnavailableError, narrate

__all__ = ["narrate", "NarratorError", "NarratorUnavailableError"]
