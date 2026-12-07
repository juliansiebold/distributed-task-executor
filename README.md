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

The State Store and Task Queue are ports, so their implementations can be replaced (see #10). The parts of the system are listed in the system overview below, and `GLOSSARY.md` defines the terms.

### Architecture
![System overview: the API Listener, Workers and Orchestrator Watchdog only talk to the Task Queue and the State Store, never to each other](docs/architecture/system-overview.svg)

- [System overview](docs/architecture/system-overview.md): what each part does, what's decided and what's still open.
- [Task sequence](docs/architecture/task-sequence.md): one Task step by step, including recovery.

### Acknowledgements
Thank you to [Matt Pocock](https://www.aihero.dev) for the [engineering skills for coding agents](https://github.com/mattpocock/skills). The glossary, the build plan and the workflow in `CLAUDE.md` all came out of working with them, and they made this project better.