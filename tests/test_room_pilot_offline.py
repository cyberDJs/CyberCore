"""Run the isolated Room pilot without importing it into CyberCore."""

from pathlib import Path
import subprocess
import sys


def test_room_pilot_offline_suite() -> None:
    subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-v"],
        cwd=Path(__file__).resolve().parents[1] / "pilots" / "room",
        check=True,
        timeout=60,
    )
