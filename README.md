# distributed-task-executor

A project to showcase a distributed task executor.

### Components
Task Queue
State Store
Heartbeat & Membership
Dead Letter handling
Scheduler / Clock trigger 

### Operationals
Failure Recovery / Retry system
Concurrency & Rate limiting
Observability / Health checks

#state management #ode dynamics #communication, and #system failures

### Objects / Participants
- API Listener
- State Store
- Task Queue
- Orchestrator Watchdog
- Worker

The State Store and Task Queue are designed as ports, so their implementations can be replaced (in progress, see #10). See `GLOSSARY.md` for the meaning of these terms.

### Architecture
![System overview: the API Listener, Workers and Watchdog only talk to the Task Queue and the State Store, never to each other](docs/architecture/system-overview.svg)

- [System overview](docs/architecture/system-overview.html): what each part does, what's decided and what's still open. GitHub shows this page as source, so open it in a browser from a clone.
- [Task sequence](docs/architecture/task-sequence.md): one Task step by step, including recovery.

### Acknowledgements
Thank you to [Matt Pocock](https://www.aihero.dev) for the [engineering skills for coding agents](https://github.com/mattpocock/skills). The glossary, the build plan and the workflow in `CLAUDE.md` all came out of working with them, and they made this project better.