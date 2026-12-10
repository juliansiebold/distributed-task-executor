import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "task_sequence_svg.py"
SVG = ROOT / "docs" / "architecture" / "task-sequence.svg"


def test_committed_svg_matches_the_generator():
    render = runpy.run_path(str(SCRIPT))["render"]

    assert render() == SVG.read_text(), (
        "task-sequence.svg is out of date: run `uv run python scripts/task_sequence_svg.py`"
    )
