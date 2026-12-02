"""Real RabbitMQ end-to-end test with independent dispatcher/wrapper processes."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@unittest.skipUnless(os.environ.get("EMU_AMQP_URL"), "requires disposable RabbitMQ vhost")
class RabbitMQPoolTest(unittest.TestCase):
    def setUp(self):
        from broker import Broker
        self.broker = Broker()
        self.reply_queue = f"test.{uuid.uuid4()}"
        self.broker.queue(self.reply_queue, [("msched.reply", self.reply_queue)], durable=False)
        # Declare before spawning so the first request can wait for startup.
        self.broker.queue("msched.dispatcher", [
            ("msched.presence", "presence.#"), ("msched.status", "status.#"),
            ("msched.events", "events.#"), ("msched.reply", "msched.dispatcher"),
            ("msched.api", "msched.dispatcher"),
        ])
        self.broker.channel.queue_purge("msched.dispatcher")
        self.logs = tempfile.TemporaryDirectory()
        self.processes = []
        self.start("dispatcher.py", "--stale-after", "2")
        self.wait_for(lambda s: not s["allocations"], "empty dispatcher starts")

    def start(self, script, *args):
        log = open(Path(self.logs.name) / f"process-{len(self.processes)}.log", "w+")
        process = subprocess.Popen([sys.executable, str(ROOT / script), *args],
                                   stdout=log, stderr=subprocess.STDOUT)
        self.processes.append((process, log))
        return process

    def tearDown(self):
        for process, log in reversed(self.processes):
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            log.seek(0)
            print(log.read(), end="")
            log.close()
        self.broker.close()
        self.logs.cleanup()

    def request(self, kind, body=None, iid=""):
        correlation = str(uuid.uuid4())
        self.broker.publish("msched.api", "msched.dispatcher", kind, body or {}, iid,
                            correlation_id=correlation, reply_to=self.reply_queue)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            message = self.broker.poll(self.reply_queue)
            if message:
                tag, properties, envelope = message
                self.broker.ack(tag)
                if properties.correlation_id == correlation:
                    self.assertNotEqual(envelope["type"], "error", envelope)
                    return envelope["body"]
        self.fail(f"no reply to {kind}")

    def wait_for(self, predicate, description):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            snapshot = self.request("snapshot")
            if predicate(snapshot):
                print(f"PASS: {description}", flush=True)
                return snapshot
            self.assertIsNone(self.processes[0][0].poll(), "dispatcher stopped unexpectedly")
            time.sleep(0.05)
        self.fail(f"timed out: {description}; state={snapshot}")

    def allocation(self, name, nodes):
        process = self.start("wrapper.py", "--machine", "dane", "--allocation", name,
                             "--nodes", str(nodes), "--heartbeat-interval", "0.2")
        iid = f"{self.broker.owner}.dane.{name}"
        self.wait_for(lambda s: s["allocations"].get(iid, {}).get("eligible"),
                      f"allocation {name} joins")
        return iid, process

    def submit(self, name, nodes, runtime=0.4):
        return self.request("submit", {"job_id": name, "nodes": nodes,
                                      "walltime": 4, "estimates": {"dane": runtime}})

    def test_dynamic_pool_over_real_broker(self):
        self.submit("waiting", 3)
        self.assertEqual(self.request("snapshot")["jobs"]["waiting"]["state"], "pending")
        small, small_process = self.allocation("small", 2)
        self.assertEqual(self.request("snapshot")["jobs"]["waiting"]["state"], "pending")
        big, big_process = self.allocation("big", 4)
        state = self.wait_for(lambda s: s["jobs"]["waiting"]["state"] == "completed",
                              "pending job runs after sufficient allocation joins")
        self.assertEqual(state["jobs"]["waiting"]["iid"], big)
        self.request("withdraw", iid=small)
        self.submit("running", 2, runtime=2)
        self.wait_for(lambda s: s["jobs"]["running"]["state"] == "running", "job is running")
        self.request("withdraw", iid=big)
        self.submit("later", 3)
        state = self.wait_for(lambda s: s["jobs"]["running"]["state"] == "completed",
                              "running job completes after allocation withdrawal")
        self.assertEqual(state["jobs"]["later"]["state"], "pending")
        self.assertFalse(any(a["eligible"] for a in state["allocations"].values()))
        for process in (small_process, big_process):
            process.terminate()
            process.wait(timeout=5)
        self.wait_for(lambda s: all(a["retired"] for a in s["allocations"].values()),
                      "last allocations deregister without restarting dispatcher")
        replacement, replacement_process = self.allocation("replacement", 4)
        state = self.wait_for(lambda s: s["jobs"]["later"]["state"] == "completed",
                              "pool grows again and pending job runs")
        self.assertEqual(state["jobs"]["later"]["iid"], replacement)
        replacement_process.kill()  # No clean deregistration: exercise heartbeat timeout.
        replacement_process.wait(timeout=5)
        self.wait_for(lambda s: not s["allocations"][replacement]["eligible"],
                      "crashed wrapper becomes ineligible through heartbeat timeout")

    @unittest.skipUnless(os.environ.get("EMU_CPP_ENDPOINT"), "requires C++ simulator endpoint")
    def test_registered_simulators_with_timed_withdrawal(self):
        self.submit("awaiting-simulator", 3, runtime=0.4)
        delayed = f"{self.broker.owner}.dane.delayed-sim"
        self.start("wrapper.py", "--machine", "dane", "--allocation", "delayed-sim",
                   "--nodes", "4", "--backend", "simulator", "--register-after", "0.5",
                   "--withdraw-after", "1.3", "--heartbeat-interval", "0.2")
        self.assertNotIn(delayed, self.request("snapshot")["allocations"])
        self.wait_for(lambda s: s["jobs"]["awaiting-simulator"]["state"] == "completed",
                      "real DR_EVT starts pending work only after resource registration")
        self.submit("finishes-after-withdrawal", 2, runtime=2)
        self.wait_for(lambda s: s["jobs"]["finishes-after-withdrawal"]["state"] == "running",
                      "real simulator job starts before scheduled withdrawal")
        self.wait_for(lambda s: not s["allocations"][delayed]["admission_open"],
                      "simulator allocation withdraws automatically at configured time")
        self.submit("awaits-new-allocation", 3, runtime=0.3)
        self.assertEqual(self.request("snapshot")["jobs"]["awaits-new-allocation"]["state"],
                         "pending")
        self.start("wrapper.py", "--machine", "dane", "--allocation", "second-sim",
                   "--nodes", "4", "--backend", "simulator", "--heartbeat-interval", "0.2")
        state = self.wait_for(lambda s: s["jobs"]["awaits-new-allocation"]["state"] == "completed"
                              and s["jobs"]["finishes-after-withdrawal"]["state"] == "completed",
                              "new simulator accepts work while withdrawn simulator finishes")
        self.assertEqual(state["jobs"]["finishes-after-withdrawal"]["iid"], delayed)
        self.assertEqual(state["jobs"]["awaits-new-allocation"]["iid"],
                         f"{self.broker.owner}.dane.second-sim")


if __name__ == "__main__":
    unittest.main()
