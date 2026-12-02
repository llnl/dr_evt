"""Run the single-user AMQP dispatcher skeleton (state is in memory)."""

import argparse
import json
import os
import signal
import time

from broker import Broker
from core import Dispatcher


def run(stale_after, policy):
    broker = Broker()
    queue = "msched.dispatcher"
    broker.queue(queue, [
        ("msched.presence", "presence.#"), ("msched.status", "status.#"),
        ("msched.events", "events.#"), ("msched.reply", queue),
        ("msched.api", queue),
    ])
    selector = None
    if os.environ.get("EMU_CPP_ENDPOINT"):
        from cpp_bridge import CppPolicy
        selector = CppPolicy(policy)
    dispatcher = Dispatcher(stale_after=stale_after, selector=selector)
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print("dispatcher ready", flush=True)
    try:
        while not stopping:
            received = broker.poll(queue)
            if received:
                tag, properties, message = received
                kind, iid, body = message["type"], message["iid"], message["body"]
                now = time.time()
                try:
                    if kind == "register":
                        dispatcher.register(iid, properties.user_id, body["machine"],
                                            body["nodes"], body["end_time"], now,
                                            backend=body["backend"])
                        broker.publish("msched.cmd", iid, "configure", {
                            "admission_open": dispatcher.allocations[iid].admission_open,
                        }, iid)
                    elif kind == "heartbeat":
                        dispatcher.heartbeat(iid, now)
                    elif kind == "status":
                        dispatcher.status(iid, body["free_nodes"])
                    elif kind == "deregister":
                        dispatcher.retire(iid)
                    elif kind == "reply":
                        dispatcher.accepted(iid, body["call_id"], body["job_id"],
                                            body["backend_job_id"], body["free_nodes"])
                    elif kind == "backend_event":
                        dispatcher.completed(iid, body["job_id"], body["free_nodes"])
                    elif kind == "submit":
                        dispatcher.submit(body["job_id"], properties.user_id, body["nodes"],
                                          body["walltime"], body["estimates"])
                    elif kind == "withdraw":
                        if dispatcher.allocations[iid].owner != properties.user_id:
                            raise ValueError("allocation owner mismatch")
                        dispatcher.withdraw(iid)
                        broker.publish("msched.cmd", iid, "configure",
                                       {"admission_open": False}, iid)
                    elif kind != "snapshot":
                        raise ValueError(f"unknown message type: {kind}")
                    if properties.reply_to:
                        broker.publish("msched.reply", properties.reply_to, "api_reply",
                                       dispatcher.snapshot(now), correlation_id=properties.correlation_id)
                except (ValueError, KeyError, TypeError) as error:
                    print(json.dumps({"error": str(error), "type": kind, "iid": iid}), flush=True)
                    if properties.reply_to:
                        broker.publish("msched.reply", properties.reply_to, "error",
                                       {"error": str(error)}, correlation_id=properties.correlation_id)
                broker.ack(tag)
            for call in dispatcher.dispatch(time.time()):
                # The driver builds an opaque command; the wrapper relays it.
                broker.publish("msched.cmd", call["iid"], "backend_call", {
                    "call_id": call["call_id"],
                    "command": [call["backend"], "submit", json.dumps(call)],
                }, call["iid"])
    finally:
        broker.close()
        if selector:
            selector.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stale-after", type=float, default=45.0)
    parser.add_argument("--policy", choices=["turnaround", "WaitTimeOnly", "RelPerfOnly"],
                        default="turnaround")
    args = parser.parse_args()
    if args.stale_after <= 0:
        parser.error("stale-after must be positive")
    run(args.stale_after, args.policy)
