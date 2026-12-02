// Copyright 2023 Lawrence Livermore National Security, LLC
// SPDX-License-Identifier: MIT
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <optional>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

/** Shared selection model for MPI and dynamically registered allocations. */
namespace dr_evt::experimental::dispatch {

enum class Operation : std::uint8_t { Snapshot, Append, Finish };
enum class DispatchPolicy : std::uint8_t {
  Turnaround,
  RelPerfOnly,
  WaitTimeOnly
};
enum class WallTimePolicy : std::uint8_t {
  AdaptedLimit,
  ActualDuration,
  RequestedLimit
};

struct JobMessage {
  double submit_time = 0.0;
  std::uint32_t num_nodes = 0;
  std::string queue;
  double duration = 0.0;
  double limit_time = 0.0;

  /** Serialize the transport record.
   * @tparam Archive Archive accepting this record's fields.
   * @param[in,out] archive Archive used to read or write fields.
   */
  template <class Archive> void serialize(Archive &archive) {
    archive(submit_time, num_nodes, queue, duration, limit_time);
  }
};

struct Request {
  Operation operation = Operation::Snapshot;
  double target_time = 0.0;
  double prediction_utilization = 1.0;
  JobMessage job;

  /** Serialize the transport record.
   * @tparam Archive Archive accepting this record's fields.
   * @param[in,out] archive Archive used to read or write fields.
   */
  template <class Archive> void serialize(Archive &archive) {
    archive(operation, target_time, prediction_utilization, job);
  }
};

struct ReleaseMessage {
  double time = 0.0;
  std::uint32_t nodes_released = 0;

  /** Serialize the transport record.
   * @tparam Archive Archive accepting this record's fields.
   * @param[in,out] archive Archive used to read or write fields.
   */
  template <class Archive> void serialize(Archive &archive) {
    archive(time, nodes_released);
  }
};

struct WindowMessage {
  double current_time = 0.0;
  std::uint32_t available_nodes = 0;
  double shadow_time = -1.0;
  std::vector<ReleaseMessage> releases;

  /** Serialize the transport record.
   * @tparam Archive Archive accepting this record's fields.
   * @param[in,out] archive Archive used to read or write fields.
   */
  template <class Archive> void serialize(Archive &archive) {
    archive(current_time, available_nodes, shadow_time, releases);
  }
};

struct StatisticsMessage {
  std::uint64_t jobs_submitted = 0;
  std::uint64_t jobs_completed = 0;
  double avg_turnaround_time = 0.0;
  double avg_bounded_slowdown = 0.0;
  double makespan = 0.0;

  /** Serialize the transport record.
   * @tparam Archive Archive accepting this record's fields.
   * @param[in,out] archive Archive used to read or write fields.
   */
  template <class Archive> void serialize(Archive &archive) {
    archive(jobs_submitted, jobs_completed, avg_turnaround_time,
            avg_bounded_slowdown, makespan);
  }
};

struct Response {
  bool ok = true;
  std::string error;
  WindowMessage window;
  double prediction_horizon = 0.0;
  std::uint64_t job_idx = 0;
  StatisticsMessage statistics;

  /** Serialize the transport record.
   * @tparam Archive Archive accepting this record's fields.
   * @param[in,out] archive Archive used to read or write fields.
   */
  template <class Archive> void serialize(Archive &archive) {
    archive(ok, error, window, prediction_horizon, job_idx, statistics);
  }
};

struct Job {
  std::string id;
  double submit_time;
  std::uint32_t num_nodes;
  std::string queue;
  double duration;
  double limit_time;
};

enum class SystemRequirement { CpuOnly, GpuOnly, GpuPortable };

struct System {
  std::string id;
  std::uint32_t physical_nodes;
  bool gpu_enabled;
  std::string cpu_performance_column;
  std::string gpu_performance_column;
};

struct PerformancePair {
  double ground_truth;
  std::optional<double> predicted;
};

struct SystemPerformance {
  std::optional<PerformancePair> cpu;
  std::optional<PerformancePair> gpu;
};

struct Workload {
  std::string app;
  std::string args;
  std::uint32_t ranks;
  SystemRequirement requirement;
  std::vector<SystemPerformance> performance;
};

/** Estimate wait from running-job releases.
 * @param[in] window Current resource window.
 * @param[in] required_nodes Requested node count.
 * @return Wait in seconds, or infinity when releases cannot provide capacity.
 */
inline double estimate_release_wait(const WindowMessage &window,
                                    std::uint32_t required_nodes) {
  auto available = window.available_nodes;
  if (available >= required_nodes)
    return 0.0;
  for (const auto &release : window.releases) {
    available += release.nodes_released;
    if (available >= required_nodes)
      return std::max(0.0, release.time - window.current_time);
  }
  return std::numeric_limits<double>::infinity();
}

/** Estimate queue wait using the head shadow and queue horizon.
 * @param[in] window Current resource window.
 * @param[in] required_nodes Requested node count.
 * @param[in] runtime Submitted walltime used for backfill feasibility.
 * @param[in] prediction_horizon Estimated queued-work horizon.
 * @return Estimated wait in seconds, potentially infinite.
 */
inline double estimate_wait(const WindowMessage &window,
                            std::uint32_t required_nodes, double runtime,
                            double prediction_horizon) {
  const bool has_waiting_head = window.shadow_time > window.current_time;
  const bool can_start_now = window.available_nodes >= required_nodes;
  const bool can_backfill_now =
      can_start_now && (!has_waiting_head ||
                        window.current_time + runtime <= window.shadow_time);
  if (can_backfill_now)
    return 0.0;
  if (!has_waiting_head)
    return estimate_release_wait(window, required_nodes);
  return window.shadow_time - window.current_time + prediction_horizon;
}

struct Choice {
  std::size_t index;
  const char *execution_mode;
  double ground_truth_relative_performance;
  double predicted_relative_performance;
  bool prediction_fallback;
  double estimated_wait;
  double estimated_duration;
  double actual_duration;
  double predicted_time_limit;
  double actual_time_limit;
  double submitted_time_limit;
  std::uint32_t time_limit_doublings;
  double predicted_turnaround;
};

/** Increase a predicted wall-time limit enough to admit the known runtime.
 *
 * This models a user correcting the request before the successful submission;
 * failed attempts consume no simulated resources.
 *
 * @param[in] predicted_limit Initial performance-scaled limit.
 * @param[in] actual_duration Ground-truth runtime on the candidate system.
 * @param[in] maximum_limit Largest permitted wall-time request.
 * @return Final capped limit and the number of doublings performed.
 */
inline std::pair<double, std::uint32_t>
adjust_time_limit(double predicted_limit, double actual_duration,
                  double maximum_limit) {
  double limit = std::min(predicted_limit, maximum_limit);
  std::uint32_t doublings = 0;
  while (limit < actual_duration && limit < maximum_limit) {
    limit = std::min(limit * 2.0, maximum_limit);
    ++doublings;
  }
  return {limit, doublings};
}

/** Select a feasible system using predicted turnaround or paper Algorithm 2.
 * @param[in] job Job request with its effective node count.
 * @param[in] workload Sampled application workload.
 * @param[in] systems Configured execution systems.
 * @param[in] snapshots Current scheduler state for each system.
 * @param[in] max_time_limit Maximum permitted submitted wall-time limit.
 * @param[in] dispatch_policy System-selection policy. Wait-only dispatch does
 * not use predicted relative performance to rank systems. Turnaround and
 * RelPerfOnly fall back to wait-only selection when no feasible execution mode
 * has a prediction.
 * @param[in] wall_time_policy Submitted wall-time calculation policy;
 * RequestedLimit preserves the caller's limit without performance scaling.
 * @return Best compatible system whose ground-truth runtime is within the
 * maximum and, when a prediction is available, whose predicted runtime is also
 * within the maximum; returns no choice if none qualifies.
 */
inline std::optional<Choice>
choose_system(const Job &job, const Workload &workload,
              const std::vector<System> &systems,
              const std::vector<Response> &snapshots, double max_time_limit,
              DispatchPolicy dispatch_policy, WallTimePolicy wall_time_policy) {
  bool prediction_available = dispatch_policy == DispatchPolicy::WaitTimeOnly;
  for (std::size_t i = 0; !prediction_available && i < systems.size(); ++i) {
    if (job.num_nodes > systems[i].physical_nodes)
      continue;
    const auto available = [&](const auto &performance) {
      return performance && performance->predicted &&
             job.duration / performance->ground_truth <= max_time_limit;
    };
    if (workload.requirement == SystemRequirement::CpuOnly)
      prediction_available = available(workload.performance[i].cpu);
    else if (workload.requirement == SystemRequirement::GpuOnly)
      prediction_available =
          systems[i].gpu_enabled && available(workload.performance[i].gpu);
    else
      prediction_available =
          available(workload.performance[i].cpu) ||
          (systems[i].gpu_enabled && available(workload.performance[i].gpu));
  }
  const bool prediction_fallback =
      dispatch_policy != DispatchPolicy::WaitTimeOnly && !prediction_available;
  const auto effective_policy =
      prediction_fallback ? DispatchPolicy::WaitTimeOnly : dispatch_policy;
  std::optional<Choice> best;
  bool best_available_now = false;
  for (std::size_t i = 0; i < systems.size(); ++i) {
    if (job.num_nodes > systems[i].physical_nodes)
      continue;
    std::optional<PerformancePair> performance;
    const char *execution_mode = "CPU";
    if (workload.requirement == SystemRequirement::CpuOnly) {
      performance = workload.performance[i].cpu;
      if (effective_policy != DispatchPolicy::WaitTimeOnly && performance &&
          !performance->predicted)
        performance = std::nullopt;
    } else if (workload.requirement == SystemRequirement::GpuOnly) {
      if (!systems[i].gpu_enabled)
        continue;
      performance = workload.performance[i].gpu;
      if (effective_policy != DispatchPolicy::WaitTimeOnly && performance &&
          !performance->predicted)
        performance = std::nullopt;
      execution_mode = "GPU";
    } else if (!systems[i].gpu_enabled) {
      performance = workload.performance[i].cpu;
      if (effective_policy != DispatchPolicy::WaitTimeOnly && performance &&
          !performance->predicted)
        performance = std::nullopt;
    } else {
      if (workload.performance[i].cpu &&
          (effective_policy == DispatchPolicy::WaitTimeOnly ||
           workload.performance[i].cpu->predicted) &&
          job.duration / workload.performance[i].cpu->ground_truth <=
              max_time_limit)
        performance = workload.performance[i].cpu;
      if (workload.performance[i].gpu &&
          (effective_policy == DispatchPolicy::WaitTimeOnly ||
           workload.performance[i].gpu->predicted) &&
          job.duration / workload.performance[i].gpu->ground_truth <=
              max_time_limit &&
          (!performance || effective_policy == DispatchPolicy::WaitTimeOnly ||
           *workload.performance[i].gpu->predicted > *performance->predicted)) {
        performance = workload.performance[i].gpu;
        execution_mode = "GPU";
      }
    }
    if (!performance)
      continue;
    const double predicted_speedup =
        effective_policy == DispatchPolicy::WaitTimeOnly
            ? 1.0
            : *performance->predicted;
    const double predicted_duration = job.duration / predicted_speedup;
    const double actual_duration = job.duration / performance->ground_truth;
    if ((effective_policy != DispatchPolicy::WaitTimeOnly &&
         predicted_duration > max_time_limit) ||
        actual_duration > max_time_limit)
      continue;
    const double predicted_limit = job.limit_time / predicted_speedup;
    const double actual_limit = job.limit_time / performance->ground_truth;
    auto [submitted_limit, doublings] =
        wall_time_policy == WallTimePolicy::RequestedLimit
            ? std::pair{job.limit_time, std::uint32_t{0}}
        : wall_time_policy == WallTimePolicy::ActualDuration
            ? std::pair{actual_duration, std::uint32_t{0}}
            : adjust_time_limit(predicted_limit, actual_duration,
                                max_time_limit);
    submitted_limit = std::ceil(submitted_limit);
    if (submitted_limit > max_time_limit)
      continue;
    const double wait =
        estimate_wait(snapshots[i].window, job.num_nodes, submitted_limit,
                      snapshots[i].prediction_horizon);
    if (effective_policy != DispatchPolicy::RelPerfOnly && !std::isfinite(wait))
      continue;
    Choice choice{i,
                  execution_mode,
                  performance->ground_truth,
                  predicted_speedup,
                  prediction_fallback,
                  wait,
                  predicted_duration,
                  actual_duration,
                  predicted_limit,
                  actual_limit,
                  submitted_limit,
                  doublings,
                  wait + predicted_duration};
    const bool available_now =
        snapshots[i].window.available_nodes >= job.num_nodes;
    const bool rel_perf_only_better =
        effective_policy == DispatchPolicy::RelPerfOnly &&
        (!best || (available_now && !best_available_now) ||
         (available_now == best_available_now &&
          (choice.predicted_relative_performance >
               best->predicted_relative_performance ||
           (choice.predicted_relative_performance ==
                best->predicted_relative_performance &&
            choice.index < best->index))));
    const bool turnaround_better =
        effective_policy == DispatchPolicy::Turnaround &&
        (!best ||
         std::tie(choice.predicted_turnaround, choice.estimated_wait,
                  choice.index) < std::tie(best->predicted_turnaround,
                                           best->estimated_wait, best->index));
    const bool wait_better =
        effective_policy == DispatchPolicy::WaitTimeOnly &&
        (!best || std::tie(choice.estimated_wait, choice.index) <
                      std::tie(best->estimated_wait, best->index));
    if (rel_perf_only_better || turnaround_better || wait_better) {
      best = choice;
      best_available_now = available_now;
    }
  }
  return best;
}

} // namespace dr_evt::experimental::dispatch
