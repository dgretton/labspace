"""Receipt-verified observations and a durable application delivery queue."""

from .outbox import ObservationOutbox

__all__ = ["ObservationOutbox"]
