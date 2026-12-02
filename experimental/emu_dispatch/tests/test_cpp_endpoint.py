"""Checks against real C++ selection and independent DR_EVT instances."""

import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@unittest.skipUnless(os.environ.get("EMU_CPP_ENDPOINT"), "requires compiled C++ endpoint")
class CppEndpointTest(unittest.TestCase):
    def test_policy_uses_supplied_execution_estimates(self):
        from cpp_bridge import CppEndpoint
        endpoint = CppEndpoint()
        self.addCleanup(endpoint.close)
        candidates = [{"iid": "alice.slow.a", "nodes": 4, "free_nodes": 4,
                       "estimated_runtime": 3},
                      {"iid": "alice.fast.b", "nodes": 4, "free_nodes": 4,
                       "estimated_runtime": 1}]
        request = {"op": "choose", "time": 0, "policy": "turnaround",
                   "job": {"job_id": "j", "nodes": 2, "walltime": 4},
                   "candidates": candidates}
        self.assertEqual(endpoint.call(request)["iid"], "alice.fast.b")
        request["policy"] = "WaitTimeOnly"
        self.assertEqual(endpoint.call(request)["iid"], "alice.slow.a")

    def test_simulator_has_no_work_until_append_and_observes_completions(self):
        from cpp_bridge import CppEndpoint
        endpoint = CppEndpoint()
        self.addCleanup(endpoint.close)
        state = endpoint.call({"op": "init", "nodes": 4})
        self.assertEqual(int(state["free_nodes"]), 4)
        self.assertFalse(state["jobs"])
        state = endpoint.call({"op": "append", "time": 0, "job_id": "j", "nodes": 3,
                               "estimated_runtime": 2, "walltime": 4})
        self.assertEqual(state["jobs"]["j"]["state"], "running")
        self.assertEqual(int(state["free_nodes"]), 1)
        state = endpoint.call({"op": "advance", "time": 2})
        self.assertEqual(state["jobs"]["j"]["state"], "completed")
        self.assertEqual(float(state["jobs"]["j"]["end_time"]), 2)
        self.assertEqual(int(state["free_nodes"]), 4)
