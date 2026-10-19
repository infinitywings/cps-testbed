"""Finite product custody. Service completion and physical completion share one contract."""
from collections import deque
import numpy as np


class Downstream:
    def __init__(self, spec, event):
        self.spec, self.event = spec, event
        self.queue = deque()
        self.active = None
        self.items = {}
        self.completed = []
        self.next_item = self.next_job = 0
        self.shipped = np.zeros(4)
        self.rejected = np.zeros(4)
        self.service_remaining = 0.0

    @property
    def full(self):
        return len(self.queue) >= self.spec["queue_slots"]

    def accept(self, packet, record, now):
        if self.full:
            raise RuntimeError("Custody queue overflow")
        self.next_item += 1
        identity = f"item-{self.next_item:06d}"
        item = {"id": identity, "packet": packet.copy(), **record, "custody": "queue", "queued_at": now}
        self.items[identity] = item
        self.queue.append(identity)
        self.event("item_enqueued", now, item_id=identity, line=record["line"], mass_kg=float(packet[0]))
        return identity

    def claim(self, now, backend):
        if self.active is not None or len(self.queue) < self.spec["items_per_job"]:
            return None
        self.next_job += 1
        ids = [self.queue.popleft() for _ in range(self.spec["items_per_job"])]
        self.active = {"id": f"job-{self.next_job:06d}", "items": ids, "backend": backend, "started_at": now}
        for identity in ids:
            assert self.items[identity]["custody"] == "queue"
            self.items[identity]["custody"] = "robot"
        self.event("job_claimed", now, **self.active)
        return self.job_view()

    def job_view(self):
        if self.active is None:
            return None
        mass = sum(self.items[i]["packet"][0] for i in self.active["items"])
        return {**self.active, "contents_kg": float(mass), "tare_kg": self.spec["carrier_tare_kg"],
                "payload_kg": float(mass + self.spec["carrier_tare_kg"])}

    def complete(self, job_id, now, delivered, evidence):
        if self.active is None or self.active["id"] != job_id:
            raise ValueError("Unknown, stale or already completed job")
        if not evidence:
            raise ValueError("Completion requires explicit evidence")
        for identity in self.active["items"]:
            item = self.items[identity]
            assert item["custody"] == "robot"
            good = delivered and item["good"]
            item["custody"] = "shipped" if good else "rejected"
            (self.shipped if good else self.rejected)[:] += item["packet"]
        result = {**self.active, "completed_at": now, "delivered": delivered, "evidence": evidence,
                  "contents_kg": float(sum(self.items[i]["packet"][0] for i in self.active["items"]))}
        self.completed.append(result)
        self.event("job_completed", now, **result)
        self.active = None
        return result

    def step_service(self, now, dt, stopped):
        if stopped:
            return
        if self.active is None:
            # Products from the just-integrated interval arrive at now + dt.
            # Starting service there avoids claiming a product before it exists.
            if self.claim(now + dt, "event-service"):
                self.service_remaining = self.spec["service_cycle_s"]
            return
        if self.active is not None:
            if self.active["backend"] != "event-service":
                raise RuntimeError("Cannot use event completion for a physical-robot job")
            self.service_remaining -= dt
            if self.service_remaining <= 1e-9:
                self.complete(self.active["id"], now + dt, True, {"model": "declared_service_duration", "seconds": self.spec["service_cycle_s"]})

    def inventory(self):
        ids = list(self.queue) + (self.active["items"] if self.active else [])
        return sum((self.items[i]["packet"] for i in ids), start=np.zeros(4))

    def custody_valid(self):
        queue = set(self.queue)
        active = set(self.active["items"]) if self.active else set()
        done = [i for job in self.completed for i in job["items"]]
        return (len(queue) == len(self.queue) and not queue & active and not (queue | active) & set(done)
                and len(done) == len(set(done)) and queue | active | set(done) == set(self.items))
