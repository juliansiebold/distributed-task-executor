# Build Plan

## Next step

- **Issue:** [#58](https://github.com/juliansiebold/distributed-task-executor/issues/58) fakeredis State Store: store and claim a Task
- **Stage:** Implement, on the branch `julian/fakeredis-claim`. The grill is done
- **Handoff:** [handoff comment on #58](https://github.com/juliansiebold/distributed-task-executor/issues/58#issuecomment-7921014353)
- **Grill outcome:** [post-grill comment on #58](https://github.com/juliansiebold/distributed-task-executor/issues/58#issuecomment-7995984377)

## About this plan

This is a showcase codebase: built to production standards and deliberately overkill, but run locally. Running it on production infrastructure is out of scope, and the design leaves that open for later.

**The goal:** a reviewer starts the system with one command, kills a Worker in the middle of a Task, and watches the Task recover with nothing lost. The code should hold up when they read it afterwards.

Every feature is judged by whether it strengthens that moment or that code.

This file holds the order and the reasoning. [Issues](https://github.com/juliansiebold/distributed-task-executor/issues) hold what to build and when each is done, and the [project board](https://github.com/users/juliansiebold/projects/1) holds status. The [milestones page](https://github.com/juliansiebold/distributed-task-executor/milestones) shows how far each milestone is. `GLOSSARY.md` defines the terms used here.

## Target layout

```
src/distributed_task_executor/
├── cli.py          # entry point: demo, api, worker, watchdog
├── core/           # Task and its lifecycle
├── application/    # use cases, ports, Lease
├── adapters/       # fakeredis, SQLite, timer
└── services/       # api, worker, watchdog, dashboard
tests/              # lifecycle, contract, chaos
```

**Dependency rule**, enforced by `import-linter`:

```
cli
 ├── services   (driving adapters)
 └── adapters   (driven adapters)
      application
           core
```

Each layer may import only the layers below it. `services` and `adapters` may not import each other, and `cli` is the only place that connects them. See [ADR 003](adr/003-full-hexagon-for-a-showcase.md) and [ADR 004](adr/004-async-throughout.md).

## Milestones

The build starts with one thin end-to-end slice and then adds failure paths, so the system can be demonstrated early and mistakes in the ports appear before much depends on them. Issues are listed in build order.

Design only what the next issue needs, then build it. Questions about a part that doesn't exist yet wait in the issue that builds it.

### 1. Hexagon and first Task end to end

One Task goes from `POST /tasks` to Succeeded across separate processes. That works once #13 is done. The CI checks and test quality come after it, so a running Task comes first.

- [#16](https://github.com/juliansiebold/distributed-task-executor/issues/16) Restructure into one package with a working entry point
- [#7](https://github.com/juliansiebold/distributed-task-executor/issues/7) Complete the Task lifecycle
- [#8](https://github.com/juliansiebold/distributed-task-executor/issues/8) New Tasks always start Pending
- [#11](https://github.com/juliansiebold/distributed-task-executor/issues/11) Task state transition test suite
- [#10](https://github.com/juliansiebold/distributed-task-executor/issues/10) Define State Store and Task Queue ports
- [#41](https://github.com/juliansiebold/distributed-task-executor/issues/41) Document the system architecture
- [#50](https://github.com/juliansiebold/distributed-task-executor/issues/50) Work out the failure modes of the running system
- [#6](https://github.com/juliansiebold/distributed-task-executor/issues/6) Map Tasks to and from storage
- [#3](https://github.com/juliansiebold/distributed-task-executor/issues/3) fakeredis Task Queue
- [#58](https://github.com/juliansiebold/distributed-task-executor/issues/58) fakeredis State Store: store and claim a Task
- [#59](https://github.com/juliansiebold/distributed-task-executor/issues/59) fakeredis State Store: finish or recover a Task
- [#9](https://github.com/juliansiebold/distributed-task-executor/issues/9) Create app config
- [#5](https://github.com/juliansiebold/distributed-task-executor/issues/5) Wire adapters at startup
- [#12](https://github.com/juliansiebold/distributed-task-executor/issues/12) API Listener
- [#13](https://github.com/juliansiebold/distributed-task-executor/issues/13) Worker
- [#43](https://github.com/juliansiebold/distributed-task-executor/issues/43) Add lint, format, type and link checks to CI, and require it to pass
- [#49](https://github.com/juliansiebold/distributed-task-executor/issues/49) Measure test coverage and test quality

### 2. Recovery

A Task survives a crashed Worker, and a Task that keeps failing ends in Dead Letter.

- [#18](https://github.com/juliansiebold/distributed-task-executor/issues/18) Crash Reports
- [#14](https://github.com/juliansiebold/distributed-task-executor/issues/14) Orchestrator Watchdog
- [#17](https://github.com/juliansiebold/distributed-task-executor/issues/17) Worker handles a lost Lease
- [#19](https://github.com/juliansiebold/distributed-task-executor/issues/19) Retry backoff

### 3. Demo and chaos tests

The headline moment, and the proof behind it.

- [#60](https://github.com/juliansiebold/distributed-task-executor/issues/60) Stop the fakeredis server using CPU for idle and closed connections
- [#20](https://github.com/juliansiebold/distributed-task-executor/issues/20) demo command and dashboard
- [#21](https://github.com/juliansiebold/distributed-task-executor/issues/21) Chaos tests

**This is the MVP: the project is presentable at the end of this milestone.**

### 4. Observability and Worker shutdown

- [#22](https://github.com/juliansiebold/distributed-task-executor/issues/22) Logs, metrics and health endpoints
- [#23](https://github.com/juliansiebold/distributed-task-executor/issues/23) Graceful Worker shutdown

### 5. Second wave

A bonus, led by the SQLite adapter because a hexagon with one adapter proves nothing.

- [#24](https://github.com/juliansiebold/distributed-task-executor/issues/24) SQLite State Store adapter
- [#25](https://github.com/juliansiebold/distributed-task-executor/issues/25) Worker membership
- [#26](https://github.com/juliansiebold/distributed-task-executor/issues/26) Worker concurrency limits

## Forecast

Updated at every handoff to the next issue, together with "Next step". It counts the issues in milestones 1 to 3, which make up the MVP.

| Date | Done | Left | Pace | MVP expected |
| --- | --- | --- | --- | --- |
| 2026-12-12 | 7 | 14 | 7 issues in 40 days | Early March 2027 |
| 2026-12-13 | 8 | 13 | 8 issues in 41 days | Mid to late February 2027 |
| 2026-12-21 | 9 | 15 | 9 issues in 49 days | Mid March 2027 |

The date assumes the same pace for the issues left. It's a placeholder until #59 is done, because the pace so far comes mostly from design and domain work. The first estimate, from November 2, was 4 to 6 weeks through milestone 4, and it didn't hold. Splitting #3 into #3, #58 and #59 adds two issues to the count but no work, and #60 is new work found while building #3.

## Options after the MVP

Ideas that came up while designing and aren't needed for the MVP. Pick from this list to go deeper once it runs.

- **Switch auto-restart off in the demo:** show what each failure looks like when nothing restarts the dead part. It adds a second outcome to build and test for every failure, and needs a key that kills the Orchestrator Watchdog. From the grill for [#50](https://github.com/juliansiebold/distributed-task-executor/issues/50).
- **Move an unreadable Task aside:** when the State Store can't read a Task's record (`TaskUnreadable`), nothing can apply `Task.dead_letter` to it, so the Watchdog keeps re-queuing it. A fallback would move its Task ID to Dead Letter anyway and keep the error message somewhere outside the broken record. The MVP accepts the loop instead, because nothing is lost. From the grill for [#58](https://github.com/juliansiebold/distributed-task-executor/issues/58).
- **Break a record on purpose in the demo:** show what happens when a stored record can't be read: the loop above, and with the fallback, the Task moved aside. From the grill for [#58](https://github.com/juliansiebold/distributed-task-executor/issues/58).
- **Observability with OpenTelemetry:** [#54](https://github.com/juliansiebold/distributed-task-executor/issues/54) follows a Task across processes and raises an alert when a part fails. It widens [#22](https://github.com/juliansiebold/distributed-task-executor/issues/22).

## Parked

These are out of scope for now and have no issues, because they don't strengthen the recovery story:

- Scheduler / clock trigger
- Rate limiting

Also left out on purpose:

- **A code-running Task Runner:** the timer is the only adapter for now, and the port leaves room for a real one.
- **Grafana and distributed tracing:** both would need more infrastructure. #54 looks at tracing again after the MVP (see above).
- **Docker and real Redis:** the demo runs with `uv run` on fakeredis in server mode. A real Redis later is a connection change.
