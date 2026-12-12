"""Draws docs/architecture/task-sequence.svg from the steps in `draw_task_sequence`.

To change the diagram, edit the steps below and run:

    uv run python scripts/task_sequence_svg.py

`tests/test_task_sequence_svg.py` fails when the committed SVG and this script disagree.
"""

from dataclasses import dataclass, field
from html import escape
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "docs" / "architecture" / "task-sequence.svg"

WIDTH = 1100
LINE_HEIGHT = 15
RECOVERY_PART = "Orchestrator Watchdog"
# Each part's lifeline, by its x position.
PARTS = {
    "Client": 70,
    "API Listener": 210,
    "State Store": 380,
    "Task Queue": 540,
    "Orchestrator Watchdog": 700,
    "Worker": 870,
    "Task Sink": 1020,
}

STYLE = """\
  <style>
    svg { --bg: #f6f8f9; --surface: #ffffff; --fg: #1b2a33; --muted: #53656f; --line: #c3ced4; --shared: #e6edf0; --recover: #b3401f; font-family: system-ui, sans-serif; }
    @media (prefers-color-scheme: dark) {
      svg { --bg: #11191e; --surface: #1a252b; --fg: #e3ebef; --muted: #9db0ba; --line: #40525c; --shared: #202e35; --recover: #ff9470; }
    }
    .box { fill: var(--surface); stroke: var(--fg); stroke-width: 1.5; }
    .box.r { stroke: var(--recover); stroke-width: 2; }
    .life { stroke: var(--line); stroke-width: 1.5; stroke-dasharray: 4 4; }
    .rule { stroke: var(--line); stroke-width: 1; }
    .frame { fill: none; stroke: var(--muted); stroke-width: 1; }
    .tab { fill: var(--shared); stroke: var(--muted); stroke-width: 1; }
    .split { stroke: var(--muted); stroke-width: 1; stroke-dasharray: 5 4; }
    .flow { fill: none; stroke: var(--fg); stroke-width: 1.5; }
    .flow.reply { stroke-dasharray: 6 4; }
    .flow.r { stroke: var(--recover); }
    .head { fill: var(--fg); } .head.r { fill: var(--recover); }
    .name { fill: var(--fg); font-size: 14px; font-weight: 600; }
    .sect { fill: var(--fg); font-size: 14px; font-weight: 600; }
    .sect.r { fill: var(--recover); }
    .label { fill: var(--fg); font-size: 13px; }
    .label.r { fill: var(--recover); }
    .num { font-weight: 700; }
    .kw { fill: var(--fg); font-size: 12px; font-weight: 700; }
    .cond { fill: var(--muted); font-size: 12px; }
  </style>"""

MARKERS = """\
  <defs>
    <marker id="a" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path class="head" d="M0 0 10 5 0 10z"/></marker>
    <marker id="b" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path class="head r" d="M0 0 10 5 0 10z"/></marker>
  </defs>"""

DESCRIPTION = (
    "Sequence of one Task in four phases. 1, Submission: the Client puts a Task to the API Listener under a Task ID it chooses. "
    "The API Listener adds it to the State Store as Pending with the Task Payload's hash. For a new Task ID it pushes the Task ID "
    "to the Task Queue and returns 202 Accepted; a repeat with the same hash also gets 202 Accepted, and a different hash gets 409 Conflict. "
    "2, Claim and execution: a Worker pops the Task ID, claims the Task with a Lease, sends Heartbeats, and its Task Runner does the work "
    "in the Task Sink keyed by Task ID; work the Task Sink already has counts as done. With its Lease still valid, the Worker reports "
    "Succeeded or Failed and releases the Lease; with its Lease lost, the report is refused and kept in the Crash Report. "
    "3, Recovery: on every sweep the Orchestrator Watchdog marks Tasks with expired Leases Failed and saves a Crash Report, retries Failed Tasks "
    "below the Retry limit and re-queues them, marks the rest Dead Letter, and re-queues Tasks stuck in Pending. "
    "4, Reading a Task: the Client asks the API Listener for a Task by its ID; the API Listener gets it from the State Store and "
    "answers 200 OK, or 404 Not Found when the Task was never submitted or was lost with the server."
)


def text(x: float, y: float, content: str, cls: str = "label", anchor: str = "middle") -> str:
    return f'<text class="{cls}" x="{x}" y="{y}" text-anchor="{anchor}">{content}</text>'


@dataclass
class Frame:
    """A loop or alt box, drawn once its last step is known."""

    kind: str
    condition: str
    left: int
    right: int
    top: int
    branches: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class Sequence:
    """Lays steps out top to bottom. Frames and rules go behind the arrows and labels."""

    y: int = 92
    step: int = 0
    behind: list[str] = field(default_factory=list)
    front: list[str] = field(default_factory=list)
    open_frames: list[Frame] = field(default_factory=list)

    def section(self, title: str, recovery: bool = False) -> None:
        self.y += 14
        self.behind.append(f'<path class="rule" d="M16 {self.y}H{WIDTH - 16}"/>')
        self.front.append(text(20, self.y + 20, escape(title), "sect r" if recovery else "sect", "start"))
        self.y += 38

    def call(self, source: str, target: str, *lines: str, reply: bool = False, recovery: bool = False) -> None:
        """An arrow from `source` to `target`, numbered, with its label above it."""
        self.step += 1
        x1, x2 = PARTS[source], PARTS[target]
        middle = (x1 + x2) / 2
        for i, line in enumerate(lines):
            label = escape(line)
            if i == 0:
                label = f'<tspan class="num">{self.step}</tspan>  {label}'
            self.front.append(text(middle, self.y + LINE_HEIGHT * i + 11, label, "label r" if recovery else "label"))
        arrow_y = self.y + LINE_HEIGHT * len(lines) + 5
        direction = 1 if x2 > x1 else -1
        cls = "flow" + (" reply" if reply else "") + (" r" if recovery else "")
        marker = "b" if recovery else "a"
        self.front.append(
            f'<path class="{cls}" d="M{x1 + direction * 2} {arrow_y}H{x2 - direction * 2}" marker-end="url(#{marker})"/>'
        )
        self.y = arrow_y + 16

    def reply(self, source: str, target: str, *lines: str) -> None:
        self.call(source, target, *lines, reply=True)

    def open(self, kind: str, condition: str, left: int, right: int) -> None:
        self.y += 4
        self.open_frames.append(Frame(kind, condition, left, right, self.y))
        self.y += 30

    def otherwise(self, condition: str) -> None:
        self.y += 2
        self.open_frames[-1].branches.append((self.y, condition))
        self.y += 28

    def close(self) -> None:
        self.y += 4
        frame = self.open_frames.pop()
        left, right, top = frame.left, frame.right, frame.top
        self.behind.append(
            f'<rect class="frame" x="{left}" y="{top}" width="{right - left}" height="{self.y - top}" rx="3"/>'
        )
        tab_width = 14 + 8 * len(frame.kind)
        self.behind.append(f'<path class="tab" d="M{left} {top}h{tab_width}v14l-6 6H{left}z"/>')
        self.front.append(text(left + 6, top + 14, frame.kind, "kw", "start"))
        self.front.append(text(left + tab_width + 8, top + 14, escape(f"[{frame.condition}]"), "cond", "start"))
        for branch_y, condition in frame.branches:
            self.behind.append(f'<path class="split" d="M{left} {branch_y}H{right}"/>')
            self.front.append(text(left + 8, branch_y + 16, escape(f"[{condition}]"), "cond", "start"))
        self.y += 8


def draw_task_sequence(s: Sequence) -> None:
    s.section("1. Submission")
    s.call("Client", "API Listener", "PUT /tasks/{id}", "(Task Payload)")
    s.call("API Listener", "State Store", "Add Task (Pending) and the", "Task Payload's hash, if new")
    s.open("alt", "New Task ID", 20, 600)
    s.call("API Listener", "Task Queue", "Push Task ID")
    s.reply("API Listener", "Client", "202 Accepted (Task ID)")
    s.otherwise("Task ID stored, same hash: a repeat")
    s.reply("API Listener", "Client", "202 Accepted (Task ID)")
    s.otherwise("Task ID stored, different hash: a conflict")
    s.reply("API Listener", "Client", "409 Conflict")
    s.close()

    s.section("2. Claim and execution")
    s.call("Worker", "Task Queue", "Pop next Task ID")
    s.reply("Task Queue", "Worker", "Task ID")
    s.call("Worker", "State Store", "Claim Task (Running), get Lease (Task ID, Worker ID, Attempt)")
    s.open("loop", "Every Heartbeat interval", 330, 920)
    s.call("Worker", "State Store", "Heartbeat (renew Lease for its TTL)")
    s.close()
    s.call("Worker", "Task Sink", "Task Runner does the work,", "keyed by Task ID")
    s.open("alt", "Work is new", 790, 1090)
    s.reply("Task Sink", "Worker", "Work applied")
    s.otherwise("Already there, from an earlier Attempt")
    s.reply("Task Sink", "Worker", "Already there,", "so the work is done")
    s.close()
    s.open("alt", "Lease still valid", 320, 930)
    s.open("alt", "Work done", 336, 914)
    s.call("Worker", "State Store", "Report outcome (Succeeded) and release Lease")
    s.otherwise("Task Runner failed")
    s.call("Worker", "State Store", "Report outcome (Failed) and release Lease")
    s.close()
    s.otherwise("Lease lost: expired, or Attempt no longer current")
    s.call("Worker", "State Store", "Report refused, Task unchanged, report kept in Crash Report", recovery=True)
    s.close()

    watchdog = RECOVERY_PART
    s.section("3. Recovery (Orchestrator Watchdog sweep)", recovery=True)
    s.open("loop", "Every sweep interval", 320, 770)
    s.call(watchdog, "State Store", "Find Running Tasks whose Lease expired,", "by the State Store's clock", recovery=True)
    s.call(watchdog, "State Store", "Mark each one Failed", "and save a Crash Report", recovery=True)
    s.call(watchdog, "State Store", "Find Failed Tasks", recovery=True)
    s.open("alt", "Retry count below Retry limit", 336, 754)
    s.call(watchdog, "State Store", "Retry Task (Pending, Retry count + 1)", recovery=True)
    s.call(watchdog, "Task Queue", "Re-queue Task ID", recovery=True)
    s.otherwise("Retry limit reached")
    s.call(watchdog, "State Store", "Mark Task Dead Letter", recovery=True)
    s.close()
    s.call(watchdog, "State Store", "Find Tasks stuck in Pending", "past the time limit", recovery=True)
    s.call(watchdog, "Task Queue", "Re-queue Task ID", recovery=True)
    s.close()

    s.section("4. Reading a Task")
    s.call("Client", "API Listener", "GET /tasks/{id}")
    s.call("API Listener", "State Store", "Get Task")
    s.open("alt", "Task found", 20, 440)
    s.reply("API Listener", "Client", "200 OK", "(Task and its state)")
    s.otherwise("No such Task: never submitted, or lost with the server")
    s.reply("API Listener", "Client", "404 Not Found")
    s.close()


def headers_and_lifelines(height: int) -> tuple[list[str], list[str]]:
    headers, lifelines = [], []
    for name, x in PARTS.items():
        recovery = name == RECOVERY_PART
        headers.append(f'<rect class="{"box r" if recovery else "box"}" x="{x - 62}" y="20" width="124" height="48" rx="4"/>')
        if recovery:
            first, second = name.split(" ")
            headers.append(text(x, 40, first, "name"))
            headers.append(text(x, 58, second, "name"))
        else:
            headers.append(text(x, 49, name, "name"))
        lifelines.insert(0, f'<path class="life" d="M{x} 68V{height - 8}"/>')
    return headers, lifelines


def render() -> str:
    s = Sequence()
    draw_task_sequence(s)
    height = s.y + 16
    headers, lifelines = headers_and_lifelines(height)
    elements = lifelines + s.behind + headers + s.front
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" '
        f'role="img" aria-label="{escape(DESCRIPTION)}">\n'
        f"{STYLE}\n"
        f'  <rect width="{WIDTH}" height="{height}" fill="var(--bg)"/>\n'
        f"{MARKERS}\n"
        + "\n".join("  " + e for e in elements)
        + "\n</svg>\n"
    )


if __name__ == "__main__":
    OUTPUT.write_text(render())
    print(f"Wrote {OUTPUT}")
