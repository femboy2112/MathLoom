"""A bounded, best-effort delivery channel beside an authoritative run result."""

from queue import Empty, Full, Queue
from threading import Event

from .observe import ScopeClosure


LIVE_QUEUE_SIZE = 64
LIVE_BATCH_SIZE = 16


class RunFeed:
    def __init__(self, run_id, *, max_pending=LIVE_QUEUE_SIZE):
        if max_pending < 1:
            raise ValueError("A live feed needs a positive buffer size.")
        self.run_id = run_id
        self.pending = Queue(maxsize=max_pending)
        self.done = Event()
        self.dropped_live = 0
        self.outcome = None

    def record(self, record):
        try:
            self.pending.put_nowait(record)
        except Full:
            self.dropped_live += 1

    def finish(self, kind, payload):
        self.outcome = kind, payload
        self.done.set()

    def frames(self):
        yield {"kind": "start"}
        while not self.done.is_set() or not self.pending.empty():
            try:
                batch = [self.pending.get(timeout=0.04)]
            except Empty:
                continue
            for _ in range(LIVE_BATCH_SIZE - 1):
                try:
                    batch.append(self.pending.get_nowait())
                except Empty:
                    break
            yield {"kind": "events", "events": [item for item in batch if not isinstance(item, ScopeClosure)],
                   "closures": [item for item in batch if isinstance(item, ScopeClosure)],
                   "dropped_live": self.dropped_live}
        kind, payload = self.outcome
        yield {"kind": kind, kind: payload, "dropped_live": self.dropped_live}
