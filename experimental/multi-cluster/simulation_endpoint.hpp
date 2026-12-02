// Copyright 2023 Lawrence Livermore National Security, LLC
// SPDX-License-Identifier: MIT
#pragma once
#include "dispatch_policy.hpp"
#include "sim/sim.hpp"

namespace dr_evt::experimental::dispatch {
/** Apply a request to the simulation owned by its endpoint.
 * @param[in,out] simulation Persistent simulation for one allocation.
 * @param[in] request Snapshot, append, or drain request.
 * @return Response with a snapshot, appended job ID, or completion statistics;
 * exceptions from the simulation are returned as an error response.
 */
inline Response handle_request(dr_evt::Simulation &simulation,
                               const Request &request) {
  Response response;
  try {
    if (request.operation == Operation::Snapshot) {
      simulation.advance_to(request.target_time);
      const auto window = simulation.get_backfill_window();
      response.window.current_time = window.current_time;
      response.window.available_nodes = window.available_nodes;
      response.window.shadow_time = window.shadow_time;
      for (const auto &release : window.releases)
        response.window.releases.push_back(
            {release.time, release.nodes_released});
      response.prediction_horizon =
          simulation.estimate_queue_horizon(request.prediction_utilization);
    } else if (request.operation == Operation::Append) {
      response.job_idx = simulation.append_job(
          request.job.submit_time, request.job.num_nodes, request.job.queue,
          request.job.limit_time, request.job.duration);
      simulation.advance_to(request.job.submit_time);
    } else {
      simulation.advance_to(std::numeric_limits<dr_evt::sim_time_t>::max());
      const auto stats = simulation.get_statistics();
      response.statistics = {static_cast<std::uint64_t>(stats.jobs_submitted),
                             static_cast<std::uint64_t>(stats.jobs_completed),
                             stats.avg_turnaround_time,
                             stats.avg_bounded_slowdown, stats.makespan};
    }
  } catch (const std::exception &error) {
    response.ok = false;
    response.error = error.what();
  }
  return response;
}

} // namespace dr_evt::experimental::dispatch
