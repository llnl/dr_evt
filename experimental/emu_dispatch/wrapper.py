"""Outbound-only allocation wrapper with DR_EVT and mock execution backends.

The mock starts jobs immediately and completes them after the supplied estimate.
Call results are deduplicated only in memory; restart recovery is not implemented.
"""

import argparse
import json
import math
import signal
import time

from broker import Broker


class MockBackend:
    """Own mock execution and free-node accounting for one allocation."""

    def __init__(self, nodes):
        self.nodes = nodes
        self.running = {}
        self.results = {}

    @property
    def free_nodes(self):
        return self.nodes - sum(job["nodes"] for job, _ in self.running.values())

    def call(self, call_id, command):
        if call_id in self.results:
            return self.results[call_id]
        if len(command) != 3 or command[:2] != ["emu-mock", "submit"]:
            raise ValueError("command not allowlisted")
        job = json.loads(command[2])
        if job["nodes"] > self.free_nodes:
            raise ValueError("mock allocation capacity exceeded")
        backend_id = f"mock-{call_id}"
        self.running[job["job_id"]] = (job, time.monotonic() + job["estimated_runtime"])
        result = {"call_id": call_id, "job_id": job["job_id"],
                  "backend_job_id": backend_id, "free_nodes": self.free_nodes}
        self.results[call_id] = result
        return result

    def completions(self):
        ready = [job_id for job_id, (_, end) in self.running.items() if end <= time.monotonic()]
        events = []
        for job_id in ready:
            del self.running[job_id]
            events.append({"job_id": job_id, "free_nodes": self.free_nodes})
        return events


def run(args):
    broker = Broker()
    iid = f"{broker.owner}.{args.machine}.{args.allocation}"
    queue = f"cmd.{iid}"
    broker.queue(queue, [("msched.cmd", iid), ("msched.broadcast", "")])
    backend = None
    register_at = time.monotonic() + args.register_after
    end_time = None
    registered = False
    active_since = None
    withdrawn = False
    configured = False
    admission_open = True
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    next_heartbeat = 0.0
    try:
        while not stopping and (end_time is None or time.time() < end_time):
            if not registered and time.monotonic() >= register_at:
                if args.backend == "simulator":
                    from cpp_bridge import SimulatorBackend
                    backend = SimulatorBackend(args.nodes)
                else:
                    backend = MockBackend(args.nodes)
                end_time = time.time() + args.lifetime
                broker.publish("msched.presence", f"presence.{args.machine}.{iid}", "register", {
                    "machine": args.machine, "nodes": args.nodes, "end_time": end_time,
                    "backend": "emu-simulator" if args.backend == "simulator" else "emu-mock",
                    "command_queue": queue,
                }, iid)
                registered = True
                print(f"wrapper registered {iid}", flush=True)
            if active_since is not None and not withdrawn and (
                time.monotonic() - active_since >= args.withdraw_after
            ):
                withdrawn = True
                admission_open = False
                broker.publish("msched.presence", f"presence.{args.machine}.{iid}",
                               "withdraw", {"reason": "scheduled_withdrawal"}, iid)
                print(f"wrapper withdrew {iid}", flush=True)
            received = broker.poll(queue)
            if received:
                tag, _, message = received
                body = message["body"]
                if message["type"] == "configure":
                    configured = True
                    admission_open = body["admission_open"]
                    if active_since is None:
                        active_since = time.monotonic()
                        if args.backend == "simulator":
                            backend.activate()
                    next_heartbeat = 0.0
                elif message["type"] == "backend_call":
                    result = backend.call(body["call_id"], body["command"])
                    broker.publish("msched.reply", "msched.dispatcher", "reply", result, iid)
                else:
                    raise ValueError("unsupported wrapper command")
                broker.ack(tag)
            for event in backend.completions() if backend else []:
                broker.publish("msched.events", f"events.{args.machine}.{iid}",
                               "backend_event", event, iid)
            if configured and time.monotonic() >= next_heartbeat:
                broker.publish("msched.presence", f"presence.{args.machine}.{iid}",
                               "heartbeat", {"admission_open": admission_open}, iid)
                next_heartbeat = time.monotonic() + args.heartbeat_interval
        if registered:
            broker.publish("msched.presence", f"presence.{args.machine}.{iid}",
                           "deregister", {"reason": "user_exit" if stopping else "walltime_ending"}, iid)
    finally:
        broker.close()
        if args.backend == "simulator" and backend:
            backend.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--machine", required=True)
    parser.add_argument("--allocation", required=True)
    parser.add_argument("--nodes", type=int, required=True)
    parser.add_argument("--lifetime", type=float, default=60.0)
    parser.add_argument("--heartbeat-interval", type=float, default=15.0)
    parser.add_argument("--backend", choices=["mock", "simulator"], default="mock")
    parser.add_argument("--register-after", type=float, default=0.0,
                        help="Delay resource registration by this many seconds")
    parser.add_argument("--withdraw-after", type=float, default=math.inf,
                        help="Close allocation admission this many seconds after activation")
    args = parser.parse_args()
    if args.nodes <= 0 or not math.isfinite(args.lifetime) or args.lifetime <= 0 or (
        not math.isfinite(args.heartbeat_interval) or args.heartbeat_interval <= 0
    ):
        parser.error("nodes, lifetime, and heartbeat-interval must be positive")
    if not math.isfinite(args.register_after) or args.register_after < 0 or (
        math.isnan(args.withdraw_after) or args.withdraw_after < 0
    ):
        parser.error("register-after must be finite and nonnegative; withdraw-after must be nonnegative")
    run(args)
