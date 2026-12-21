# ADR 005: The State Store's clock decides when a Lease expires

**Status:** Accepted  
**Date:** November 30, 2026

Workers, the Watchdog and the API Listener may run on different machines, and their clocks never agree exactly. If each process judged Lease expiry against its own clock, a Worker could believe its Lease is still valid while the Watchdog already treats it as expired. So only the State Store's clock decides. Callers pass a Lease TTL as a duration, never an absolute time, and the store sets and checks expiry against its own time in the same atomic step as the write it guards. The fakeredis adapter uses Redis key expiry on the server. SQLite runs on one machine, so it uses that machine's clock.

Safety doesn't depend on any Worker knowing the time. The Attempt number is the Lease token, so it works as a fencing token. A Worker that freezes and wakes up after its Lease expired is refused, because its Attempt no longer matches. A Lease therefore holds the Task ID, the Worker ID and the Attempt number, and no expiry time. A Worker sends Heartbeats on the interval from config, which must be well below the TTL.

## Considered Options

- **A Clock port that each process supplies:** time could be faked in tests, but every process would judge expiry by a different clock, so it only works while everything runs on one machine.

## Consequences

- No Clock port. ADR 003's list of driven adapters no longer includes a clock.
- The contract suite can't move time forward, so Lease tests use short real TTLs. To keep them reliable on a slow CI runner, leave wide margins: wait at least twice the TTL before expecting a Lease to have expired, and send a Heartbeat well before half the TTL has passed. The exact numbers are #58's to choose.
- Any other time limit the system checks, such as a Task stuck in Pending (#14), follows the same rule.
