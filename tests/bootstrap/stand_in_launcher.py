"""Start ResearchScribe for browser tests with the stand-in Codex under a real Landlock policy.

Run it as `python tests/bootstrap/stand_in_launcher.py --no-browser`. It only
swaps in the test policy from landlock_support; everything else is the shipped
launcher.
"""

from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]

from app import launcher  # noqa: E402
from app.adapters.agents.codex import CodexProvider  # noqa: E402
from landlock_support import stand_in_policy  # noqa: E402


CodexProvider.restriction_policy = stand_in_policy

if __name__ == "__main__":
    sys.exit(launcher.main())
