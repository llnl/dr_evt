# Dispatch with dynamically added and removed allocations

Status: runnable Python/RabbitMQ skeleton and integration design, based on the
November 20, 2026 draft
`RFC Multi-Instance Meta-Scheduler for User-Owned HPC Scheduler Instances.docx`
in the repository root. The experiment reuses the existing C++ multi-cluster
selection policies and simulation request handler. RabbitMQ registration and
membership are handled by a Python bridge, with a persistent DR_EVT simulator
process behind each allocation wrapper. A full C++ control service and real
job launcher remain future work.

## Run the skeleton

From the repository root, run the unit tests with Python 3.10 or newer:

```bash
python3 -m unittest discover -s experimental/emu_dispatch/tests -v
```

The broker integration test skips unless `EMU_AMQP_URL` is set. Run the
complete test against a real RabbitMQ container with:

```bash
docker compose -p drevt-emu-dispatch -f experimental/emu_dispatch/compose.yaml \
    up --build --abort-on-container-exit --exit-code-from test
docker compose -p drevt-emu-dispatch -f experimental/emu_dispatch/compose.yaml \
    down --volumes
```

Compose builds the C++ endpoint from this checkout and runs RabbitMQ and a
test container on an isolated Docker network without exposing broker ports to
the host. The test container starts separate dispatcher, allocation-wrapper,
and simulator processes. Wrappers and the dispatcher have their own AMQP
connections; local pipes connect them to C++. The credentials and vhost in `compose.yaml` are disposable test
settings. Teardown removes this experiment's containers and broker volume.

The integration test submits a job to an empty pool, adds an insufficient
allocation, then adds a sufficient one. It withdraws allocations while a job
runs, verifies that job completes and later work stays pending, removes the
last allocation, and registers a replacement. Finally it kills a wrapper and
checks heartbeat-based removal from eligibility. The dispatcher stays running
throughout. Test heartbeat and timeout intervals are accelerated; normal
defaults are 15 and 45 seconds.

A second broker scenario uses real DR_EVT endpoints: registration is delayed,
one allocation withdraws automatically, its running job finishes, and a new
allocation registers to run pending work. Backend unit tests verify exact
simulated completion times and selection using supplied execution estimates.

## Delayed registration and timed deallocation

Set `EMU_CPP_ENDPOINT` to the compiled `emu_dispatch_endpoint` executable and
`EMU_AMQP_URL` to the disposable broker URL. Within that broker environment:

```bash
python dispatcher.py --policy turnaround
python wrapper.py --machine dane --allocation alloc-a --nodes 4 \
    --backend simulator --register-after 2 --withdraw-after 10 --lifetime 30
```

Run these as separate processes. The wrapper registers four nodes after two
seconds. Its simulator is initialized with that capacity but advances only
after registration is acknowledged. Ten seconds after activation, the wrapper
withdraws the allocation through RabbitMQ: all four nodes become unavailable
for **new dispatch**, while submitted jobs keep running in that simulator.
At the allocation's 30-second lifetime it deregisters and exits. Jobs still
running at that hard endpoint are not marked complete or automatically retried.
Register another allocation to add resources without restarting the dispatcher.

Timed deallocation here means withdrawing selected whole allocations from
the dispatch pool. Partial node removal inside an allocation is not implemented.
Submitted walltimes are positive whole seconds; supplied execution estimates
also drive simulated durations in this experiment. They are not measurements
from running real applications. The old MPI experiment retains its original
ground-truth/prediction inputs and walltime policies.

| File | Implemented role |
|---|---|
| `core.py` | Transport-independent registry, pending jobs, eligibility filtering, in-flight capacity claims, and retained retired identities. |
| `broker.py` | AMQP exchanges, queues, persistent messages, publisher confirms, broker `user_id`, and manual acknowledgments. |
| `dispatcher.py` | Single-threaded dispatcher process, registration acknowledgment, withdrawal, submission, and job-event handling. |
| `wrapper.py` | Outbound-only allocation process, delayed registration, timed withdrawal, and simulator/mock-backend relay. |
| `cpp_bridge.py`, `cpp_endpoint.cpp` | Local adapter to shared C++ policy selection and one persistent DR_EVT simulator per allocation. |
| `tests/test_core.py` | Deterministic membership, ownership, expiry, stale-state, and in-flight submission checks. |
| `tests/test_rabbitmq.py` | Real broker test across separate processes. |
| `tests/test_cpp_endpoint.py` | Supplied-estimate selection and real simulator execution checks. |
| `Dockerfile`, `compose.yaml` | C++/Python test image and RabbitMQ environment. |

This skeleton uses one test user/vhost and an AMQP test API in place of
northbound gRPC. It starts only jobs that fit immediately; backend queueing
is deferred. With `EMU_CPP_ENDPOINT` set, it uses the shared C++ turnaround,
`WaitTimeOnly`, or `RelPerfOnly` policy; without it, the Python first-fit
reference remains available. State and call deduplication are
in memory, so it does not support dispatcher/wrapper restart recovery.
Durable broker queues alone do not make application state recoverable.
Command deadlines, full schema validation, reconnect handling, a general
CLI execution relay, and production tenant isolation remain follow-on work.
Retired records and mock call results are retained for the process lifetime.
Use a fresh disposable vhost for each test run.

The sections below describe the intended integration beyond this skeleton.

The RFC supplies discovery, communication, backend control, and recovery.
DR_EVT supplies a simulated scheduler backend and the existing dispatch-policy
experiment. Execution-time estimation is assumed to exist and is supplied to
the dispatcher; building or training that estimator is outside this work.

The primary requirement is **adding and removing user-owned allocations
while dispatch continues**, through registration and lifecycle messages over
RabbitMQ. The pool may start empty, grow, shrink, and become empty again
without restarting the dispatcher. Several allocations can belong to the same machine; each
registered instance has its own queue, capacity, backend, owner, and allocation
expiration. Machine profiles describe execution performance, while the live
allocation registry defines which resources the dispatcher can actually use.

## Allocation registration and dispatch flow

1. A user acquires a batch or interactive allocation through the site's
   system scheduler and starts the wrapper inside it. The meta-scheduler does
   not acquire the allocation in this first version.
2. The wrapper opens an outbound connection to RabbitMQ and registers its
   IID, machine, allocation ID, end time, backend kind, and command queue.
   Backend resource reports supply the allocation's usable capacity. The
   meta-scheduler derives ownership from the broker-authenticated identity.
3. The meta-scheduler acknowledges registration and configures reporting.
   After the first acknowledged-registration heartbeat, the allocation is
   eligible for dispatch, subject to resource and telemetry checks.
4. On a job request, the dispatcher obtains execution-time estimates and
   selects among that user's active registered allocations. It checks queue
   wait, resource fit, and whether the requested walltime fits before expiry.
5. The backend driver publishes a submit call to the selected IID's command
   queue. RabbitMQ delivers it over the wrapper's existing outbound connection;
   the wrapper invokes the allocation's backend locally and publishes its
   reply. The meta-scheduler records the returned backend job ID.
6. Heartbeats, collector reports, and backend events update the allocation
   and job views. Draining, expiry, deregistration, or stale liveness removes
   the allocation from the eligible set without assuming its running jobs
   have finished.

This changes the meaning of a destination from "machine with a configured
size" to "allocation the user currently owns and has registered." For example,
two Dane allocations of 32 and 64 nodes are two independently scheduled
destinations sharing Dane's execution-time profile. They are not one 96-node
destination; a 48-node job can use only the 64-node allocation.

## Dynamic allocation membership

The registry owns the current allocation pool. Dispatch evaluates a snapshot
of its eligible members; a startup machines table or an MPI rank list does
not define membership. Machine metadata and execution-time estimates can
remain available when that machine has no registered allocations.

| Event | Pool update | Dispatch action |
|---|---|---|
| New allocation registers and completes activation | Add one eligible IID with its own backend state and capacity | Reconsider pending jobs immediately. |
| Allocation begins draining or approaches expiry | Close admission for that IID | Send no new submissions; reconcile existing backend jobs. |
| User deregisters an allocation | Remove it from the eligible pool | Reconsider jobs that have not been submitted; retain tracking for existing jobs and calls. |
| Heartbeats time out | Suspend eligibility as stale | Stop new submissions; reconcile in-flight calls and jobs. |
| A stale allocation reconnects | Refresh the existing IID and state | Restore eligibility only if it is still open for admission and has usable telemetry. |
| Allocation ends or its removal becomes final | Retire the IID | Preserve unresolved calls and job outcomes; release registry/backend state only when reconciled or explicitly recorded as unresolved. |

Removing an allocation from the dispatch pool does not itself terminate the
allocation or cancel a running job. Graceful withdrawal stops new admission
and allows existing jobs to finish where the allocation's lifetime permits.
An allocation can also disappear abruptly through failure, revocation, or
expiry. In that case the dispatcher records loss or uncertainty based on
backend evidence; it does not assume successful completion or automatic
migration.

Keep a dispatcher-owned pending queue for jobs not yet submitted to any
backend. If the pool is empty or no current allocation fits, keep the job
pending. Reevaluate it when an allocation joins, leaves, or changes its
reported availability. A request too large for today's pool may fit an
allocation registered later; do not truncate it or drop it for that reason.

When an allocation leaves, handle jobs according to their submission state:

| Job state | Removal behavior |
|---|---|
| Still pending at the dispatcher | Choose among the remaining allocations, or continue waiting. |
| Submit call sent, outcome not established | Reconcile the original call; do not submit a second copy elsewhere. |
| Accepted but queued in the backend | On graceful withdrawal, allow completion if feasible. Redispatch only after confirmed cancellation or confirmed absence of the original job. |
| Running | Track completion during a graceful drain. On abrupt loss, record the observed failure or unresolved outcome; restarting requires an explicit retry policy. |

Process membership changes on the registry's event loop and revalidate an
IID's admission state before publishing a submit. Invalidate policy snapshots
when the eligible set changes. Keep retirement records sufficient to reject
late messages that would otherwise revive a removed allocation. Duplicate
registration refreshes an existing instance rather than adding its capacity
again; a genuinely new allocation gets a distinct instance identity.

The simulation experiment must represent allocation arrival and departure as
events, not just capacity changes in a fixed machine. Create an independent
DR_EVT backend when an IID joins, close its admission when it withdraws, and
retain its execution state while existing jobs finish or are reconciled. The
current MPI implementation's fixed worker set is a baseline, not the dynamic
pool implementation.

## Relationship to existing experiments

The existing C++ multi-cluster dispatcher supplies `choose_system`,
`estimate_wait`, and `estimate_release_wait` through the shared
`../multi-cluster/dispatch_policy.hpp`. Its simulation request handler is
shared in `../multi-cluster/simulation_endpoint.hpp`. Both the original MPI
driver and the new local endpoint consume these headers, avoiding separate
copies of the policy or simulator request handling. The Python registry feeds
eligible instance candidates to the C++ policy and submits through RabbitMQ.

The additions are dynamic membership, a pending-job lifecycle, allocation
expiry/admission checks, and AMQP call/result handling. Destination identity
changes from a worker index to an IID. The assumed execution-time estimator
supplies the policy inputs; the existing study's ground-truth execution and
walltime-adjustment controls remain in simulation comparisons.

| Existing component | Reuse in this experiment | Required adaptation |
|---|---|---|
| [`../multi-cluster/mpi_performance_dispatch.cpp`](../multi-cluster/mpi_performance_dispatch.cpp) | C++ policy calculations and one independent simulation per destination | Separate policy evaluation from MPI worker orchestration; replace fixed worker indices with registry IIDs. |
| [`../multi-cluster/grpc_performance_dispatch.py`](../multi-cluster/grpc_performance_dispatch.py) | Python policy reference: `choose_system`, compatibility, wait and turnaround estimates | Evaluate registered allocation snapshots using the supplied execution-time estimates. |
| [`../multi-cluster/README.md`](../multi-cluster/README.md) | Application requirements and machine/execution-mode performance tables | Keep performance keyed by machine and mode; obtain schedulable capacity from each allocation. |
| [`../multi-cluster/replay_dispatch.py`](../multi-cluster/replay_dispatch.py) | Replay fixed assignments to isolate queueing effects | Record and replay IID assignments and instance lifetimes, including multiple IIDs on one machine. |
| [`../../src/sim/sim.hpp`](../../src/sim/sim.hpp) | `append_job(s)`, `advance_to`, backfill windows, queue estimates, job status | Add a persistent local backend adapter; use an external experiment clock for simulated instances. |
| [`../../src/proto/dr_evt_service.proto`](../../src/proto/dr_evt_service.proto) | Reference for the existing simulation operations | Keep the RFC's user API separate from `SimulationService`; simulation request IDs are not durable call tracking. |
| [`../multi-cluster-bf/README.md`](../multi-cluster-bf/README.md) | Alternative policy experiment with a shared queue and late binding | Evaluate separately; it assumes one scheduler controls every partition, unlike independent Flux or other backends. |

`emu_dispatch` is warranted because dynamic instances and message recovery
change the experiment's model. Preserve the current fixed-machine MPI/gRPC
study as the reference rather than adding broker dependencies to it.

## Architecture

```mermaid
flowchart LR
    U[User or workflow] -->|gRPC| MS[C++ meta-scheduler]
    MS --- R[Registry and dispatch policy]
    MS --- D[Backend drivers]
    MS -->|outbound AMQP connection| Q[RabbitMQ]
    W1[Wrapper in allocation A] -->|outbound AMQP connection| Q
    W2[Wrapper in allocation B] -->|outbound AMQP connection| Q
    W1 -->|local backend call| S[Persistent DR_EVT backend]
    W2 -->|local backend call| F[Flux or allocation launcher]
    S --> L[Simulated launcher]
```

AMQP commands, replies, and events travel over these client connections in
both directions. No wrapper or simulator needs a network listener on a compute
node. The existing gRPC simulator servers remain useful for the old study;
they are not the RFC's southbound transport. A simulator adapter can expose a
local CLI talking to a persistent process through local IPC. Starting a fresh
batch `simulator` for every submit would lose the instance's queue and state.

The wrapper remains a generic command relay. It validates an allowlisted
command and returns opaque output. A DR_EVT backend driver in the
meta-scheduler constructs that command and interprets the result. Scheduling
stays in the backend, and destination selection stays in the dispatcher.

## Dispatch model

Keep three identities separate:

- **Machine:** hardware and performance profile, such as `dane` or `tioga`.
- **Instance (IID):** one allocation on that machine, with its own resources,
  backend, lifecycle, and telemetry timestamps.
- **Job:** the user's `ms_job_id`, mapped to `(IID, backend_job_id)` after an
  acknowledged submission. A wrapper `call_id` identifies an operation.

For each job, filter instances by authenticated owner, active lifecycle,
supported backend operations, resource requirements, data/executable
availability, and allocation lifetime. Never truncate a live job's node
request to the largest available instance, as the current synthetic study
does. If none is eligible, retain the job as pending with a reason.

For eligible instance `i`, the existing turnaround objective becomes:

```text
predicted_turnaround(i) = estimated_wait(i) + predicted_runtime(machine(i), mode)
estimated_start(i) + requested_walltime(i) + safety_margin <= allocation_end(i)
```

`predicted_runtime` comes from the assumed execution-time estimator. Its
interface must identify the job, machine, execution mode, and requested
resources. The estimator need not discover allocations or speak AMQP;
allocation discovery and ownership belong to the registry.

The allocation check uses the submitted walltime, rather than the predicted
runtime alone. It is a feasibility estimate, not a guarantee: recheck before
publishing a submit, and define what happens if a queued job no longer fits
before the allocation ends. Use first-fit as the RFC's initial reference,
then compare `WaitTimeOnly`, `RelPerfOnly`, and turnaround policies with a
deterministic IID tie-break.

Preserve sample timestamps for each resource, queue, and time-left report.
An active heartbeat does not imply fresh queue telemetry. Evaluate one
registry snapshot without waiting for every instance to reply, unlike the
existing all-worker snapshot barrier. If evaluation runs off the I/O thread,
revalidate the selected IID and snapshot generation before dispatch.

Account for submissions awaiting backend acknowledgment when evaluating
later jobs. Keep these tentative claims separately from sampled backend
state, and reconcile them on replies or refreshed telemetry so resources
are not counted twice. Do not treat RabbitMQ command backlog as a backend
job queue or as an estimate of scheduler wait.

Machine-wide `system_queue_estimates` concerns pending **allocations** in the
site scheduler. It does not estimate a job's wait inside an existing
allocation. A machine reporter and a parser for that machine's system
scheduler handle it separately from the instance backend. Allocation
acquisition remains outside the initial experiment, as in the RFC.

## Simulation and live execution

DR_EVT is the simulated backend. Each IID owns one persistent
simulation initialized with that allocation's capacity and scheduler settings.
The test harness supplies jobs and advances simulated time; the backend
reports resources, queue state, and job transitions through the same wrapper
path intended for real backends. Wrapper liveness and command deadlines use
the control-plane clock. Keep that clock distinct from simulation time, with
an explicit mapping for allocation lifetimes in accelerated tests.

Use the assumed estimator for policy-visible execution times. The current
study also reads ground truth to simulate execution and adjust walltime
limits; retain those controls only in the simulated backend and reference
comparisons. The allocation dispatcher uses supplied estimates, user-requested
walltimes, and observed allocation state. No new estimation model is needed
for this integration.

Using DR_EVT as a user scheduler that actually launches `srun` is a later,
separate capability. `advance_to` provides an external clock already, but the
current simulation schedules completion from a selected duration; it does
not provide a complete live launch/acknowledge/finish/cancel contract. A live
adapter needs launch acknowledgment, observed completion and failure input,
cancellation, drain behavior, and resource release exactly once. Predicted
completion must never release resources still used by a real process. The
recorded-schedule replay mode is not a replacement for that contract.

For the initial mixed-backend trial, use DR_EVT to emulate queues and Flux to
run real jobs. This exercises the RFC without first turning the simulator
into a production launcher. Data movement is outside the RFC: compatibility
must include whether the requested executable and data are already usable
on the target instance.

## RFC details to resolve before protocol implementation

These are draft inconsistencies and recovery gaps found during the fit review:

| Detail | Proposed resolution for M1 |
|---|---|
| IID terminology says `<user>.<machine>.<alloc_jobid>`, but the envelope example uses `dane.alice.123456`. | Choose one canonical format and validate it consistently. Prefer the terminology's user-first form; keep owner and machine as explicit fields and verify owner against broker identity. |
| The generic call contract carries `command`, while the message-type table gives `op, args`. | Specify one wire representation. An argv array avoids quoting ambiguities; if retaining a string, define `shlex` parsing and exact allowlist matching. The wrapper still does not interpret scheduler semantics. |
| A command deadline is described as preventing both failure and execution. | A deadline prevents starting an expired command. It cannot undo a submit that started before the deadline and lost its reply. Treat timeout as uncertain until the driver reconciles backend state. |
| Call counters and the job map can be lost because MS storage is optional. | Persist per-IID call allocation, pending calls, job mappings, and the MS epoch before publishing. Rebuildable registry telemetry can remain optional; recovery-critical state cannot. |
| Wrapper `started` can mean the backend side effect happened but its result was never saved. | Require backend-specific reconciliation. When available, attach `ms_job_id` as a backend job label or idempotency key. If the outcome cannot be established, expose `outcome_unknown` and hold the job rather than submitting elsewhere. |
| `responded` duplicates are dropped, although the text promises exactly one reply per command. | Define one logical result per call, with possible duplicate deliveries and replies. A confirmed durable reply must survive until MS handling is durable; responded marks alone cannot reconstruct a lost backend job ID. |
| A recovering heartbeat is said to restore `active`, even if the instance was draining. | Track liveness separately from admission state. Recover connectivity without reopening a draining or expiring instance. Distinguish wrapper restart from MS epoch changes. |

Retain the RFC's per-user vhosts, authenticated ownership, durable queues,
publisher confirms, manual acknowledgments, and opaque backend output. A
local transport test double can test state transitions; it cannot establish
RabbitMQ durability, broker authorization, or site network reachability.

## Implementation sequence and verification

1. **M1: freeze the protocol and record format.** Resolve the table above;
   define registration, calls, replies, job events, lifecycle, and backend
   capabilities. Record IID, machine, backend job ID, call ID, sample times,
   policy inputs, requested walltime, and decision reason for each dispatch.
2. **M2: dynamic simulated allocations and generic wrapper.** Create persistent
   DR_EVT backends as allocations join and withdraw them while others keep
   operating. Exercise submit, status, external time advancement, and simulated
   job events. Advertise
   unsupported cancel/drain operations explicitly until implemented. One
   simulated IID must match a directly driven simulation with identical
   input, configuration, and event ordering.
3. **M3: adapt the existing C++ multi-cluster dispatcher.** Separate its
   policy calculations from MPI orchestration, connect them to the allocation
   registry and AMQP command router, and add a small northbound API. Keep
   first-fit as the membership reference alongside the borrowed policies.
   Verify an empty pool,
   late registration making a pending job runnable, addition during execution,
   withdrawal of one allocation while another keeps running, and removal of
   the final allocation followed by a later addition. With fixed instances and
   matched policy inputs, compare assignments and job intervals to the
   existing multi-cluster reference. Match recorded workload selections;
   a shared random seed alone does not align Python and C++ sampling.
4. **M4: membership races and recovery.** Test two allocations on one
   machine, allocation expiry, stale telemetry, drain/recovery,
   and several submissions before acknowledgment. Inject duplicate delivery,
   lost replies, and crashes around each persisted call transition. An
   uncertain submission must not produce a second job on another instance.
5. **M5–M6: real backends and scale.** Add Flux and plain-allocation drivers
   behind the same wrapper contract. Verify broker/MS restarts and tenant
   isolation against real RabbitMQ, then the RFC's 50-instance/two-machine
   trial and heartbeat-to-registry p99 target below 2 seconds. Site deployment
   depends on the RFC's unresolved connectivity and service questions.

Measure policy outcome and control-plane overhead separately: wait,
turnaround, utilization over each allocation's lifetime, expired/pending
jobs, dispatch latency, telemetry age, message traffic, and durable-state
growth. Record input, scheduler configuration, simulator version, backend
version, and transport settings with every run.
