"""Serve the stand-in Claude API for a manual walkthrough with fictional data.

    uv run python tests/bootstrap/stand_in_claude.py 8765 text

The second argument picks the Messages answer: `text` (a text-only reply) or
`tool_use` (a tool-use reply, which the boundary proof must reject). Point
ResearchScribe at it with ANTHROPIC_BASE_URL=http://127.0.0.1:8765 and any
sample ANTHROPIC_API_KEY. It never contacts Anthropic.
"""

from http.server import ThreadingHTTPServer
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]

from test_agents import StandInClaude  # noqa: E402


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    StandInClaude.message_mode = sys.argv[2] if len(sys.argv) > 2 else "text"
    print(f"Stand-in Claude API on http://127.0.0.1:{port} answering '{StandInClaude.message_mode}'", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), StandInClaude).serve_forever()
