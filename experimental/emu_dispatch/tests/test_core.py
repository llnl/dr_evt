"""Behavioral checks independent of RabbitMQ and wall-clock timing."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import Dispatcher


class DynamicPoolTest(unittest.TestCase):
    def setUp(self):
        self.dispatcher = Dispatcher(stale_after=5)

    def add(self, iid="alice.dane.a", nodes=4, end=100):
        self.dispatcher.register(iid, "alice", "dane", nodes, end, 0)
        self.dispatcher.heartbeat(iid, 0)

    def job(self, name="job", nodes=3, walltime=10, owner="alice"):
        self.dispatcher.submit(name, owner, nodes, walltime, {"dane": 2})

    def test_empty_pool_and_late_sufficient_allocation(self):
        self.job(nodes=6)
        self.assertEqual(self.dispatcher.dispatch(0), [])
        self.add(nodes=4)
        self.assertEqual(self.dispatcher.dispatch(0), [])
        self.add("alice.dane.b", nodes=8)
        calls = self.dispatcher.dispatch(0)
        self.assertEqual([c["iid"] for c in calls], ["alice.dane.b"])
        self.assertEqual(calls[0]["nodes"], 6)

    def test_registration_requires_heartbeat_and_is_not_additive(self):
        self.job()
        self.dispatcher.register("alice.dane.a", "alice", "dane", 4, 100, 0)
        self.assertEqual(self.dispatcher.dispatch(0), [])
        self.add()
        self.add()
        self.assertEqual(len(self.dispatcher.allocations), 1)
        self.assertEqual(len(self.dispatcher.dispatch(0)), 1)

    def test_inflight_claim_prevents_overcommit(self):
        self.add()
        self.job("first")
        self.job("second")
        self.assertEqual(len(self.dispatcher.dispatch(0)), 1)
        self.assertEqual(self.dispatcher.dispatch(0), [])

    def test_withdrawal_keeps_accepted_job_and_never_reopens(self):
        self.add()
        self.job("first")
        call = self.dispatcher.dispatch(0)[0]
        self.dispatcher.withdraw(call["iid"])
        self.dispatcher.accepted(call["iid"], call["call_id"], "first", "backend-1", 1)
        self.dispatcher.heartbeat(call["iid"], 1)
        self.job("second")
        self.assertEqual(self.dispatcher.dispatch(1), [])
        self.dispatcher.completed(call["iid"], "first", 4)
        self.assertEqual(self.dispatcher.jobs["first"].state, "completed")
        self.assertEqual(self.dispatcher.jobs["second"].state, "pending")

    def test_unknown_submission_not_redispatched_after_removal(self):
        self.add()
        self.job()
        self.dispatcher.dispatch(0)
        self.dispatcher.retire("alice.dane.a")
        self.add("alice.dane.b")
        self.assertEqual(self.dispatcher.dispatch(0), [])
        self.assertEqual(self.dispatcher.jobs["job"].iid, "alice.dane.a")
        self.assertEqual(self.dispatcher.jobs["job"].state, "submitting")

    def test_remove_last_then_add_and_late_heartbeat_cannot_revive(self):
        self.add()
        self.dispatcher.retire("alice.dane.a")
        self.dispatcher.heartbeat("alice.dane.a", 1)
        self.job()
        self.assertEqual(self.dispatcher.dispatch(1), [])
        with self.assertRaises(ValueError):
            self.add()
        self.add("alice.dane.b")
        self.assertEqual(self.dispatcher.dispatch(1)[0]["iid"], "alice.dane.b")

    def test_owner_expiry_and_stale_filtering(self):
        self.add(end=10)
        self.job(owner="bob")
        self.assertEqual(self.dispatcher.dispatch(0), [])
        self.job("too-long", walltime=20)
        self.assertEqual(self.dispatcher.dispatch(0), [])
        self.job("stale", walltime=3)
        self.assertEqual(self.dispatcher.dispatch(5), [])
        self.dispatcher.heartbeat("alice.dane.a", 5)
        self.assertEqual([c["job_id"] for c in self.dispatcher.dispatch(5)], ["stale"])

    def test_duplicate_result_cannot_restore_old_free_capacity(self):
        self.add()
        self.job()
        call = self.dispatcher.dispatch(0)[0]
        self.dispatcher.accepted(call["iid"], call["call_id"], "job", "backend-1", 1)
        self.dispatcher.completed(call["iid"], "job", 4)
        self.dispatcher.status(call["iid"], 0)
        self.dispatcher.accepted(call["iid"], call["call_id"], "job", "backend-1", 1)
        self.dispatcher.completed(call["iid"], "job", 4)
        self.assertEqual(self.dispatcher.allocations[call["iid"]].free_nodes, 0)

    def test_invalid_requests(self):
        for nodes, walltime, estimates in [(0, 1, {"dane": 1}), (1, 0, {"dane": 1}),
                                          (1, 1.5, {"dane": 1}),
                                          (1, 1, {"dane": float("nan")})]:
            with self.assertRaises(ValueError):
                self.dispatcher.submit("bad", "alice", nodes, walltime, estimates)


if __name__ == "__main__":
    unittest.main()
