# Task sequence

One Task from submission to its outcome, including what happens when a Worker stops responding, and how the Client reads it back. For the parts and how they connect, see the [system overview](system-overview.md). Terms are defined in the [glossary](../../GLOSSARY.md).

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Listener as API Listener
    participant Store as State Store
    participant Queue as Task Queue
    participant Orch as Orchestrator Watchdog
    participant Worker
    participant Sink as Task Sink

    %% Submission
    rect rgb(240, 244, 248)
    note over Client, Queue: 1. Submission
    Client->>Listener: POST /tasks (Task Payload)
    activate Listener
    Listener->>Store: Add Task (Pending)
    Listener->>Queue: Push Task ID
    Listener-->>Client: 202 Accepted (Task ID)
    deactivate Listener
    end

    %% Claim and execution
    rect rgb(245, 248, 240)
    note over Queue, Sink: 2. Claim and execution
    Worker->>Queue: Pop next Task ID
    activate Worker
    Queue-->>Worker: Task ID
    Worker->>Store: Claim Task (Running), get Lease (Task ID, Worker ID, Attempt)

    loop Every Heartbeat interval
        Worker->>Store: Heartbeat (renew Lease for its TTL)
    end

    Worker->>Sink: Task Runner does the work, keyed by Task ID
    alt Work is new
        Sink-->>Worker: Work applied
    else Task Sink already has the work, from an earlier Attempt
        Sink-->>Worker: Already there, so the work is done
    end

    alt Lease still valid
        alt Work done
            Worker->>Store: Report outcome (Succeeded) and release Lease
        else Task Runner failed
            Worker->>Store: Report outcome (Failed) and release Lease
        end
    else Lease lost: expired, or Attempt no longer current
        Worker->>Store: Report refused, Task unchanged, report kept in Crash Report
    end
    deactivate Worker
    end

    %% Recovery
    rect rgb(253, 242, 242)
    note over Orch, Store: 3. Recovery (Orchestrator Watchdog sweep)
    loop Every sweep interval
        Orch->>Store: Find Running Tasks whose Lease expired, by the State Store's clock
        Orch->>Store: Mark each one Failed and save a Crash Report

        Orch->>Store: Find Failed Tasks
        alt Retry count below Retry limit
            Orch->>Store: Retry Task (Pending, Retry count + 1)
            Orch->>Queue: Re-queue Task ID
        else Retry limit reached
            Orch->>Store: Mark Task Dead Letter
        end

        Orch->>Store: Find Tasks stuck in Pending past the time limit
        Orch->>Queue: Re-queue Task ID
    end
    end

    %% Reading a Task
    rect rgb(244, 240, 248)
    note over Client, Store: 4. Reading a Task
    Client->>Listener: GET /tasks/{id}
    activate Listener
    Listener->>Store: Get Task
    alt Task found
        Listener-->>Client: 200 OK (Task and its state)
    else No such Task: never submitted, or lost with the server
        Listener-->>Client: 404 Not Found
    end
    deactivate Listener
    end
```
