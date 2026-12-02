"""Local pipes to the shared C++ policy and persistent DR_EVT simulator."""

import json
import os
import subprocess
import tempfile
import time


class CppEndpoint:
    """Own one C++ process; exchange local requests without a network listener."""

    def __init__(self):
        self.empty_trace = None
        self.process = subprocess.Popen(
            [os.environ["EMU_CPP_ENDPOINT"]], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True,
        )

    def call(self, request):
        if request["op"] == "init" and "infile" not in request:
            self.empty_trace = tempfile.NamedTemporaryFile(mode="w", suffix=".csv")
            self.empty_trace.write("job_submit_time,num_nodes,time_limit\n")
            self.empty_trace.flush()
            request = {**request, "infile": self.empty_trace.name}
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("C++ endpoint exited without replying")
        response = json.loads(line)
        if "error" in response:
            raise ValueError(response["error"])
        return response

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        self.process.stdout.close()
        if self.empty_trace:
            self.empty_trace.close()


class CppPolicy:
    """Adapt eligible registry candidates to the existing choose_system policy."""

    def __init__(self, policy="turnaround"):
        self.endpoint = CppEndpoint()
        self.policy = policy

    def choose(self, job_id, job, candidates, now):
        response = self.endpoint.call({
            "op": "choose", "time": now, "policy": self.policy,
            "job": {"job_id": job_id, "nodes": job.nodes, "walltime": job.walltime},
            "candidates": candidates,
        })
        return response["iid"] or None

    def close(self):
        self.endpoint.close()


class SimulatorBackend:
    """Own one DR_EVT endpoint and start its clock after registration activation."""

    def __init__(self, nodes):
        self.endpoint = CppEndpoint()
        self.endpoint.call({"op": "init", "nodes": nodes})
        self.origin = None
        self.free_nodes = nodes
        self.results = {}
        self.completed_ids = set()

    def activate(self):
        if self.origin is None:
            self.origin = time.monotonic()

    def clock(self):
        if self.origin is None:
            raise ValueError("simulator is not registered and activated")
        return time.monotonic() - self.origin

    def call(self, call_id, command):
        if call_id in self.results:
            return self.results[call_id]
        if len(command) != 3 or command[:2] != ["emu-simulator", "submit"]:
            raise ValueError("command not allowlisted")
        job = json.loads(command[2])
        response = self.endpoint.call({"op": "append", "time": self.clock(), **job})
        self.free_nodes = int(response["free_nodes"])
        result = {"call_id": call_id, "job_id": job["job_id"],
                  "backend_job_id": job["job_id"], "free_nodes": self.free_nodes}
        self.results[call_id] = result
        return result

    def completions(self):
        if self.origin is None:
            return []
        response = self.endpoint.call({"op": "advance", "time": self.clock()})
        self.free_nodes = int(response["free_nodes"])
        events = []
        for job_id, status in (response["jobs"] or {}).items():
            if status["state"] == "completed" and job_id not in self.completed_ids:
                self.completed_ids.add(job_id)
                events.append({"job_id": job_id, "free_nodes": self.free_nodes,
                               "start_time": float(status["start_time"]),
                               "end_time": float(status["end_time"])})
        return events

    def close(self):
        self.endpoint.close()
