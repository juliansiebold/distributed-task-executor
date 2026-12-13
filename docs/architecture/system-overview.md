# System overview

Every process in the system and who talks to whom. It shows the design as decided so far, and most of it isn't built yet. The [Task sequence](task-sequence.md) shows the same parts step by step, and the [glossary](../../GLOSSARY.md) defines the terms.

![The API Listener, Workers and Orchestrator Watchdog each call the Task Queue and the State Store, which run in one fakeredis server. The Task Runner inside each Worker does its work in the Task Sink, in a second fakeredis server. The Client submits Tasks to the API Listener and reads them back by Task ID. The Dashboard reads the State Store, and can kill a Worker or cut it off.](system-overview.svg)

Each arrow starts at the process that makes the call. Orange marks the recovery path. The Worker, API Listener and Orchestrator Watchdog never call each other: everything they know about one another comes from the Task Queue and the State Store. The Task Sink runs in a separate fakeredis server, because in production it would belong to someone else.

Every connection crosses the network, as it would between real machines. The Client calls the API Listener over HTTP, and every process reaches the two fakeredis servers over TCP. The Dashboard kills a Worker with `SIGKILL`. How it cuts a Worker off is open in [#17](https://github.com/juliansiebold/distributed-task-executor/issues/17).

## What each part does

| Part | Job | Calls |
| --- | --- | --- |
| **Client** | Submits a Task, gets its Task ID back, and asks for the Task by that ID | API Listener |
| **API Listener** | Records the Task as Pending, then queues its ID. Replies with the Task ID. Answers a Client asking for a Task from the State Store | State Store, Task Queue |
| **Worker** | Takes a Task ID, claims the Task with a Lease, runs it and reports Succeeded or Failed | Task Queue, State Store, Task Sink (through the Task Runner) |
| **Orchestrator Watchdog** | Regularly looks for expired Leases, Failed Tasks and Tasks stuck in Pending | State Store, Task Queue |
| **Dashboard** | Shows Tasks, Leases and Crash Reports, and has keys that kill a Worker or cut it off | State Store, Workers |
| **Task Sink** | Receives each Task's work, and refuses work it already has for that Task ID. In the demo it stands in for an outside system | Nobody |
| **Task Queue** | Keeps the line of waiting Task IDs | Nobody |
| **State Store** | Holds the truth about every Task and Lease | Nobody |

## Decided

- The demo submits its own Tasks over HTTP.
- Killing a Worker means `SIGKILL`, with no chance to clean up.
- The demo can also cut a Worker off from the fakeredis server while it keeps running. Killing a Worker only shows a Worker that stops. On real machines, a Worker can lose its connection, carry on with its Task, believe it still holds its Lease, and report late.
- Only the State Store's clock decides when a Lease expires ([ADR 005](../adr/005-state-store-clock-decides-lease-expiry.md)).
- The demo must behave like a system on about 10 machines.
- A Task may run more than once, because a Worker can die after doing the work but before reporting it. The system promises that a Task is never lost, not that it runs only once. That promise holds while the fakeredis server with the State Store and Task Queue survives (see below).
- The outside system the Task Runner calls makes repeats harmless. The Task Runner gives it the Task ID as the key, because the Task ID stays the same across every Retry and the Attempt number doesn't.
- When the Task Sink already has the work for a Task ID, the Task Runner treats the work as done, and the Worker reports the Task Succeeded. The work is done, whoever did it. Treating it as a failure would retry the Task until it ended in Dead Letter, although its work landed.
- The demo includes a Task Sink, a stand-in for such an outside system, so it can show that a killed Worker's Task was carried out exactly once.
- The Task Sink runs in its own fakeredis server, separate from the one that holds the State Store and Task Queue. One Redis transaction can't span two servers, so the code can't update the Task and record the work in one atomic step, which no real outside system would allow either.
- The Client can read a Task by its ID, not only submit it. Without a read path, a Client can't find out that its Task was lost.
- When the fakeredis server with the State Store and Task Queue dies, every Task is lost for good, even when the Client already has its Task ID. Asking for a Task by its ID then finds nothing, even for a Task that Succeeded. The Task Sink keeps only the work already done. The State Store is the source of truth: the Task Queue could be rebuilt from it, but nothing can rebuild the State Store, and the Task Sink only knows which Task IDs have work done. A Worker that finishes afterwards is refused, because its Lease is gone too (`LeaseLost`), so its work stays in the Task Sink under a Task ID the system no longer knows. The demo points this gap out instead of closing it. Closing it with durable writes would mean real Redis. fakeredis can't write to disk: its `SAVE` and `BGSAVE` only update a timestamp.
- A real system would close the gap in one of two ways, or both. The API Listener replies only once the write survives a crash, by syncing to disk on every write or waiting for a replica, at the cost of latency. Or the Client resubmits a Task it can't find with a key of its own that stays the same, so the Task Sink can recognise work it already has. The showcase builds neither.
- The rules in the `StateStore` port's docstring, such as "Tasks are never deleted" and "every expired Lease has one Crash Report", hold only while that server lives.
- The Client submits with `POST /tasks`. The API Listener creates the Task, which gets a new Task ID, and returns that ID. The Client uses it with `GET /tasks/{id}`. This replaces the decision in #50 that the Client chooses the Task ID, to keep the showcase simple (decided in [#6](https://github.com/juliansiebold/distributed-task-executor/issues/6)).
- **Known gap: a lost reply can run the work twice.** The API Listener stores the Task, but its reply never reaches the Client. The Client has no Task ID to ask for, so it submits again and gets a second Task with a different Task ID. Both run, and the Task Sink accepts both, because it only recognises a repeat by its Task ID. The demo points this out instead of closing it. The Task Sink still makes a Retry of one Task harmless.
- A real system would close that gap by recognising the second submission. It would know who the Client is and compare the new submission with that Client's earlier ones. The Task Payload alone isn't enough, because a Client may want the same work done twice on purpose, so the Client also sends a key that stays the same when it submits again.
- The showcase has no Client identity and no authentication, so anyone with a Task ID can read that Task. A Task therefore has no Client ID (decided in [#6](https://github.com/juliansiebold/distributed-task-executor/issues/6)).
- Tracing needs a unique request ID that follows a request across every process. It's separate from the Task ID: a refused request never gets a Task ID, and reading one Task twice is two requests. It comes with [#54](https://github.com/juliansiebold/distributed-task-executor/issues/54).
- The Orchestrator Watchdog keeps no state of its own: Leases and their expiry live in the State Store. When it dies and starts again, it finds the expired Leases and recovers their Tasks, so nothing is lost. While it is down, recovery stops, and nothing notices: the Task of a killed or cut-off Worker stays Running, Failed Tasks are neither Retried nor sent to Dead Letter, and Tasks stuck in Pending aren't re-queued. Restarting it and alerting on its silence belong outside it, to a process supervisor and the Observability component (#54).

## Still open

Each question is settled in the issue that builds the part, just before building it.

| Question | Issue |
| --- | --- |
| What happens when the API Listener fails? | [#12](https://github.com/juliansiebold/distributed-task-executor/issues/12) |
| What happens when a Worker or the Task Sink's server fails? | [#13](https://github.com/juliansiebold/distributed-task-executor/issues/13) |
| Does "a Task may run more than once" or "the Task Sink runs in its own server" need an ADR? | [#13](https://github.com/juliansiebold/distributed-task-executor/issues/13) |
| What is left half-done when the Orchestrator Watchdog dies in the middle of a sweep? | [#14](https://github.com/juliansiebold/distributed-task-executor/issues/14) |
| How does the demo cut a Worker off, and does it cut it off from the Task Sink as well? | [#17](https://github.com/juliansiebold/distributed-task-executor/issues/17) |
| Where does a late report go when the server restarted empty, so there is no Crash Report to add it to? | [#18](https://github.com/juliansiebold/distributed-task-executor/issues/18) |
| What happens when the Dashboard fails or closes, does it run as its own process, and does anything restart dead parts? | [#20](https://github.com/juliansiebold/distributed-task-executor/issues/20) |
| Who creates the request ID used for tracing, and how does it travel with the Task ID through the Task Queue to the Worker? | [#54](https://github.com/juliansiebold/distributed-task-executor/issues/54) |

The demo starts three Workers ([#20](https://github.com/juliansiebold/distributed-task-executor/issues/20)).
