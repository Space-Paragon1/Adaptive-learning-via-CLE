"""Server-side time for client-reported events.

Client clocks can be wrong by minutes or hours, and event times are what the
load-feature windows and effort labels are aligned on. Every ingestion batch
carries ``sent_at_ms`` (the client clock when the batch was sent). The
server compares it to its own receive time to get the client's clock offset
for that batch, and stores each event in server time:

    ts_ms          = client_ts_ms + (received_at_ms - sent_at_ms)

The offset also absorbs network latency (typically well under a second),
which is fine for 10 s+ feature windows. Raw client times are kept in
``client_ts_ms``.

Corrected times later than the receive time are clamped to it, since an event
can't happen after its batch arrived. Events older than MAX_AGE_MS (e.g. a
buffer replayed after a day offline) are dropped.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

MAX_AGE_MS = 24 * 60 * 60 * 1000


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass(frozen=True)
class ClockCorrection:
    received_at_ms: int
    offset_ms: int

    @classmethod
    def for_batch(cls, sent_at_ms: int | None, received_at_ms: int | None = None) -> "ClockCorrection":
        received = now_ms() if received_at_ms is None else received_at_ms
        # Without sent_at_ms we can't estimate skew: trust the client clock but
        # still clamp, so no event lands in the future.
        offset = 0 if sent_at_ms is None else received - sent_at_ms
        return cls(received_at_ms=received, offset_ms=offset)

    def correct(self, client_ts_ms: int) -> int | None:
        """Server-time version of ``client_ts_ms``, or None if it's too old to keep."""
        ts = min(client_ts_ms + self.offset_ms, self.received_at_ms)
        if ts < self.received_at_ms - MAX_AGE_MS:
            return None
        return ts
