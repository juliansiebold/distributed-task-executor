# Task sequence

One Task from submission to its outcome, including what happens when a Worker stops responding, and how the Client reads it back. For the parts and how they connect, see the [system overview](system-overview.md). Terms are defined in the [glossary](../../GLOSSARY.md).

![One Task in four phases: the Client submits it through the API Listener under a Task ID it chooses, a Worker claims it with a Lease and its Task Runner does the work in the Task Sink, the Orchestrator Watchdog recovers Tasks whose Lease expired, and the Client reads the Task back by its ID.](task-sequence.svg)

Each arrow starts at the part that makes the call. Dashed arrows are answers. Orange marks the recovery path, as in the system overview.

The SVG is drawn by [`scripts/task_sequence_svg.py`](../../scripts/task_sequence_svg.py). To change it, edit the steps there and run `uv run python scripts/task_sequence_svg.py`. A test fails when the two disagree.
