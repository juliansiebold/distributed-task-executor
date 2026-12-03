# Task sequence

One Task from submission to its outcome, including what happens when a Worker stops responding. For the parts and how they connect, see the [system overview](system-overview.svg). Terms are defined in the [glossary](../../GLOSSARY.md).

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Listener as API Listener
    participant DB as State Store
    participant Queue as Task Queue
    participant Orch as Orchestrator Watchdog
    participant Worker

    %% Task Submission Phase
    rect rgb(240, 244, 248)
    note over Client, Queue: 1. Submission & Ingestion Phase
    Client->>Listener: POST /tasks (Task Payload)
    activate Listener
    Listener->>DB: Write Task (status = "Pending")
    Listener->>Queue: Push Task ID
    Listener-->>Client: 202 Accepted (returns task_id)
    deactivate Listener
    end

    %% Dispatch & Execution Phase
    rect rgb(245, 248, 240)
    note over Queue, Worker: 2. Claim & Execution Phase
    Worker->>Queue: Pop Next Task ID
    activate Worker
    Queue-->>Worker: Return Task ID
    Worker->>DB: Acquire Lease (status = "Running", assigned_worker = worker_id, lease_ttl)
    
    loop Heartbeat Loop (Every N seconds)
        Worker->>DB: Send Heartbeat (extend lease_ttl)
    end

    Worker->>Worker: Execute Task Logic
    
    alt Worker still holds the Lease
        alt Successful Completion
            Worker->>DB: Update Task (status = "Succeeded", result_data) and release Lease
        else Task Runtime Error
            Worker->>DB: Update Task (status = "Failed", error_details) and release Lease
        end
    else Lease was lost
        Worker->>DB: Report rejected, Task unchanged, late report kept in Crash Report
    end
    deactivate Worker
    end

    %% Fault Recovery / Timeout Sweep
    rect rgb(253, 242, 242)
    note over Orch, DB: 3. Resilience & Sweep Phase (Watchdog Loop)
    loop Periodic Health Sweep (e.g., every 10s)
        Orch->>DB: Query Tasks where status = "Running" AND lease_ttl expired
        Orch->>DB: Mark each expired Task (status = "Failed") and save a Crash Report

        Orch->>DB: Query Tasks where status = "Failed"
        Orch->>DB: Check retry_count < retry_limit
        alt Retries Available
            Orch->>DB: Retry Task (status = "Pending", retry_count + 1)
            Orch->>Queue: Re-queue Task ID
        else Retry Limit Reached
            Orch->>DB: Mark Task (status = "Dead Letter")
        end

        Orch->>DB: Query Tasks stuck in status = "Pending" past the time limit
        Orch->>Queue: Re-queue Task ID
    end
    end
```
