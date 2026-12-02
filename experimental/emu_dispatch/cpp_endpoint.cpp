// Copyright 2026 Lawrence Livermore National Security, LLC
// SPDX-License-Identifier: MIT

/** Local JSON-lines adapter for the shared C++ policy and DR_EVT endpoint.
 * Python owns AMQP transport; each simulator process owns one Simulation.
 * stdout contains replies only. Diagnostics and simulator logs use stderr.
 */
#include "../multi-cluster/dispatch_policy.hpp"
#include "../multi-cluster/simulation_endpoint.hpp"
#include <boost/property_tree/json_parser.hpp>
#include <boost/property_tree/ptree.hpp>
#include <iostream>
#include <map>
#include <memory>
#include <sstream>

namespace {
using namespace dr_evt::experimental::dispatch;
using Tree = boost::property_tree::ptree;

/** Evaluate the existing policy on a caller-filtered allocation snapshot.
 * @param[in] input Job and eligible instance candidates with supplied
 * estimates.
 * @return Selected IID and wait estimate, or an empty IID when none fits.
 * @throws std::exception if a required field is missing or invalid.
 */
Tree choose(const Tree &input) {
  const auto &data = input.get_child("job");
  Job job{data.get<std::string>("job_id"),
          input.get<double>("time"),
          data.get<std::uint32_t>("nodes"),
          "1",
          1.0,
          data.get<double>("walltime")};
  std::vector<System> systems;
  std::vector<Response> snapshots;
  Workload workload{"provided-estimate", "", 1, SystemRequirement::CpuOnly, {}};
  for (const auto &[unused, candidate] : input.get_child("candidates")) {
    const double runtime = candidate.get<double>("estimated_runtime");
    if (!std::isfinite(runtime) || runtime <= 0)
      throw std::invalid_argument(
          "runtime estimate must be positive and finite");
    systems.push_back({candidate.get<std::string>("iid"),
                       candidate.get<std::uint32_t>("nodes"), false, "", ""});
    workload.performance.push_back(
        {PerformancePair{1.0 / runtime, 1.0 / runtime}, {}});
    Response snapshot;
    snapshot.window.current_time = job.submit_time;
    snapshot.window.available_nodes =
        candidate.get<std::uint32_t>("free_nodes");
    snapshot.window.shadow_time =
        candidate.get<double>("shadow_time", job.submit_time);
    snapshot.prediction_horizon =
        candidate.get<double>("prediction_horizon", 0);
    snapshots.push_back(std::move(snapshot));
  }
  Tree output;
  const auto policy = input.get<std::string>("policy", "turnaround");
  DispatchPolicy selection;
  if (policy == "turnaround")
    selection = DispatchPolicy::Turnaround;
  else if (policy == "WaitTimeOnly")
    selection = DispatchPolicy::WaitTimeOnly;
  else if (policy == "RelPerfOnly")
    selection = DispatchPolicy::RelPerfOnly;
  else
    throw std::invalid_argument("unsupported dispatch policy");
  const auto choice =
      choose_system(job, workload, systems, snapshots, job.limit_time,
                    selection, WallTimePolicy::RequestedLimit);
  output.put("iid", choice ? systems[choice->index].id : "");
  if (choice)
    output.put("estimated_wait", choice->estimated_wait);
  return output;
}

/** Own the persistent simulator and the mapping from external job IDs.
 * Completed records are retained for this experiment's process lifetime.
 */
class Endpoint {
  std::unique_ptr<dr_evt::Simulation> simulation;
  std::map<std::string, dr_evt::job_no_t> jobs;

public:
  /** Apply a local request, creating the simulator only on explicit init.
   * @param[in] input Parsed JSON request.
   * @return Snapshot or policy result. Numeric leaves use PropertyTree strings.
   * @throws std::exception for invalid operations or simulator errors.
   */
  Tree apply(const Tree &input) {
    const auto operation = input.get<std::string>("op");
    if (operation == "choose")
      return choose(input);
    if (operation == "init") {
      if (simulation)
        throw std::invalid_argument("endpoint already initialized");
      dr_evt::Sim_Params params;
      params.m_infile = input.get<std::string>("infile");
      params.m_total_nodes = input.get<dr_evt::num_nodes_t>("nodes");
      if (params.m_total_nodes == 0)
        throw std::invalid_argument("zero capacity");
      params.m_trace_format = "simple";
      params.m_timestamp_format = "epoch";
      params.m_run_time_mode = dr_evt::RunTimeMode::ACTUAL;
      params.m_backfill_policy = dr_evt::BackfillPolicy::EASY;
      params.m_priority_policy = dr_evt::PriorityPolicy::FCFS;
      params.m_queue_impl = dr_evt::QueueImplementation::CIRCULAR;
      params.set_outfile("/dev/null");
      params.set_resource_trace("/dev/null");
      params.m_verbose = false;
      simulation = std::make_unique<dr_evt::Simulation>(params);
    } else {
      if (!simulation)
        throw std::invalid_argument(
            "init required before simulation operations");
      Request request;
      request.target_time = input.get<double>("time");
      if (operation == "advance") {
        request.operation = Operation::Snapshot;
      } else if (operation == "append") {
        const auto id = input.get<std::string>("job_id");
        if (jobs.contains(id))
          throw std::invalid_argument("duplicate backend job ID");
        request.operation = Operation::Append;
        request.job = {request.target_time, input.get<std::uint32_t>("nodes"),
                       "1", input.get<double>("estimated_runtime"),
                       input.get<double>("walltime")};
        const auto response = handle_request(*simulation, request);
        if (!response.ok)
          throw std::runtime_error(response.error);
        jobs.emplace(id, response.job_idx);
        return snapshot();
      } else {
        throw std::invalid_argument("unsupported simulator operation");
      }
      const auto response = handle_request(*simulation, request);
      if (!response.ok)
        throw std::runtime_error(response.error);
    }
    return snapshot();
  }

private:
  /** Read current execution state without advancing time.
   * @return Free nodes and states/start/end times for all submitted jobs.
   */
  Tree snapshot() const {
    Tree output, states;
    output.put("free_nodes", simulation->get_available_nodes());
    for (const auto &[id, index] : jobs) {
      const auto status = simulation->get_job_statuses({index}).front();
      Tree state;
      switch (status.state) {
      case dr_evt::Simulation::Job_State::PENDING:
        state.put("state", "pending");
        break;
      case dr_evt::Simulation::Job_State::RUNNING:
        state.put("state", "running");
        break;
      case dr_evt::Simulation::Job_State::COMPLETED:
        state.put("state", "completed");
        break;
      case dr_evt::Simulation::Job_State::REJECTED:
        state.put("state", "rejected");
        break;
      }
      if (status.start_time)
        state.put("start_time", *status.start_time);
      if (status.end_time)
        state.put("end_time", *status.end_time);
      states.push_back({id, state});
    }
    output.add_child("jobs", states);
    return output;
  }
};
} // namespace

/** Serve local JSON-lines requests until stdin closes.
 * @return Zero after a clean input close; request failures are reply objects.
 */
int main() {
  Endpoint endpoint;
  std::string line;
  while (std::getline(std::cin, line)) {
    Tree output;
    try {
      Tree input;
      std::istringstream stream(line);
      boost::property_tree::read_json(stream, input);
      // Keep library logging out of the local reply stream.
      auto *old = std::cout.rdbuf(std::cerr.rdbuf());
      try {
        output = endpoint.apply(input);
      } catch (...) {
        std::cout.rdbuf(old);
        throw;
      }
      std::cout.rdbuf(old);
    } catch (const std::exception &error) {
      output.put("error", error.what());
    }
    boost::property_tree::write_json(std::cout, output, false);
    std::cout.flush();
  }
}
