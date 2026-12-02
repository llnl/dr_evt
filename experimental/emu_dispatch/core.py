"""Single-threaded allocation registry and first-fit dispatch prototype.

This module owns allocation and job state. Transport and execution are external.
Times are epoch seconds supplied by the caller, allowing deterministic tests.
"""

from dataclasses import dataclass
import math


@dataclass
class Allocation:
    owner: str
    machine: str
    nodes: int
    end_time: float
    last_seen: float
    free_nodes: int
    backend: str = "emu-mock"
    active: bool = False
    admission_open: bool = True
    retired: bool = False
    next_call: int = 1


@dataclass
class Job:
    owner: str
    nodes: int
    walltime: float
    estimates: dict
    state: str = "pending"
    iid: str | None = None
    call_id: int | None = None
    backend_job_id: str | None = None


class Dispatcher:
    """Own the dynamic pool and jobs, retaining retired identities for late events."""

    def __init__(self, stale_after=45.0, safety_margin=0.0, selector=None):
        self.allocations = {}
        self.jobs = {}
        self.stale_after = stale_after
        self.safety_margin = safety_margin
        self.selector = selector

    def register(self, iid, owner, machine, nodes, end_time, now, backend="emu-mock"):
        """Register an allocation once; a retired IID cannot be reused."""
        if not iid.startswith(f"{owner}.{machine}."):
            raise ValueError("IID must be owner.machine.allocation_id")
        if nodes <= 0 or not math.isfinite(end_time) or end_time <= now:
            raise ValueError("allocation needs positive capacity and future end time")
        old = self.allocations.get(iid)
        if old:
            if (old.owner, old.machine, old.nodes, old.end_time) != (
                owner, machine, nodes, end_time
            ):
                raise ValueError("registration changed an allocation's identity or resources")
            if old.retired:
                raise ValueError("retired IID cannot register again")
            return
        self.allocations[iid] = Allocation(owner, machine, nodes, end_time, now, nodes, backend)

    def heartbeat(self, iid, now):
        """Refresh liveness without reopening withdrawn admission."""
        allocation = self.allocations[iid]
        if not allocation.retired:
            allocation.last_seen = now
            allocation.active = True

    def status(self, iid, free_nodes):
        """Update backend availability; membership is not changed by telemetry."""
        allocation = self.allocations[iid]
        if not 0 <= free_nodes <= allocation.nodes:
            raise ValueError("free nodes outside allocation capacity")
        allocation.free_nodes = free_nodes

    def withdraw(self, iid):
        """Close admission, retaining calls and running jobs for reconciliation."""
        self.allocations[iid].admission_open = False

    def retire(self, iid):
        """Retire membership without inventing outcomes for outstanding jobs."""
        allocation = self.allocations[iid]
        allocation.admission_open = False
        allocation.active = False
        allocation.retired = True

    def submit(self, job_id, owner, nodes, walltime, estimates):
        """Keep a job pending until a registered allocation can run it."""
        if job_id in self.jobs:
            raise ValueError("duplicate job ID")
        if nodes <= 0 or not math.isfinite(walltime) or walltime <= 0 or walltime != int(walltime):
            raise ValueError("job needs positive nodes and whole-second walltime")
        if not estimates or any(
            not math.isfinite(value) or value <= 0 for value in estimates.values()
        ):
            raise ValueError("execution-time estimates must be finite and positive")
        self.jobs[job_id] = Job(owner, nodes, walltime, dict(estimates))

    def eligible(self, allocation, now):
        """Return whether the allocation currently accepts new submissions."""
        return (
            allocation.active and allocation.admission_open and not allocation.retired
            and now - allocation.last_seen < self.stale_after
            and now + self.safety_margin < allocation.end_time
        )

    def dispatch(self, now):
        """Return submit calls, reserving capacity until backend outcome is known.

        First-fit is deterministic by IID. In-flight claims are subtracted
        from sampled free nodes; acknowledged jobs use subsequent telemetry.
        The prototype starts only jobs fitting now, without backend queueing.
        """
        calls = []
        for job_id, job in self.jobs.items():
            if job.state != "pending":
                continue
            candidates = []
            for iid, allocation in sorted(self.allocations.items()):
                claimed = sum(
                    other.nodes for other in self.jobs.values()
                    if other.iid == iid and other.state == "submitting"
                )
                estimate = job.estimates.get(allocation.machine)
                if (
                    self.eligible(allocation, now) and job.owner == allocation.owner
                    and estimate is not None and estimate <= job.walltime
                    and job.nodes <= allocation.free_nodes - claimed
                    and now + job.walltime + self.safety_margin <= allocation.end_time
                ):
                    candidates.append({"iid": iid, "nodes": allocation.nodes,
                                       "free_nodes": allocation.free_nodes - claimed,
                                       "estimated_runtime": estimate})
            if not candidates:
                continue
            iid = (self.selector.choose(job_id, job, candidates, now)
                   if self.selector else candidates[0]["iid"])
            if iid is None:
                continue
            allocation = self.allocations[iid]
            job.iid = iid
            job.call_id = allocation.next_call
            allocation.next_call += 1
            job.state = "submitting"
            calls.append({
                "iid": iid, "call_id": job.call_id, "job_id": job_id,
                "nodes": job.nodes, "walltime": job.walltime,
                "estimated_runtime": job.estimates[allocation.machine],
                "backend": allocation.backend,
            })
        return calls

    def accepted(self, iid, call_id, job_id, backend_job_id, free_nodes):
        """Reconcile acceptance and resource telemetry atomically."""
        job = self.jobs[job_id]
        if (job.iid, job.call_id) != (iid, call_id):
            raise ValueError("reply does not match original submission")
        if job.state == "submitting":
            self.status(iid, free_nodes)
            job.state = "running"
            job.backend_job_id = backend_job_id

    def completed(self, iid, job_id, free_nodes):
        """Apply an observed completion, including on withdrawn allocations."""
        job = self.jobs[job_id]
        if job.iid != iid or job.state not in {"running", "completed"}:
            raise ValueError("completion does not match an accepted job")
        if job.state == "completed":
            return
        self.status(iid, free_nodes)
        job.state = "completed"

    def snapshot(self, now):
        """Return an observation of pool eligibility and job outcomes."""
        return {
            "allocations": {
                iid: {"machine": a.machine, "nodes": a.nodes,
                      "free_nodes": a.free_nodes, "eligible": self.eligible(a, now),
                      "admission_open": a.admission_open, "retired": a.retired}
                for iid, a in self.allocations.items()
            },
            "jobs": {
                job_id: {"state": j.state, "iid": j.iid,
                         "backend_job_id": j.backend_job_id}
                for job_id, j in self.jobs.items()
            },
        }
