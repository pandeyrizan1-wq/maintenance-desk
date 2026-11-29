"""All the numbers and paths in one place."""
import os
from pathlib import Path

ROOT = Path(__file__).parent
SOUL_FILE = ROOT / "SOUL.md"
DOCS_DIR = ROOT / "docs"
DATA_DIR = ROOT / "data"
STATE_DIR = Path(os.environ.get("DESK_STATE", ROOT / "state"))  # work orders live here

CHAT_MODEL = "qwen2.5:7b"
EMBED_MODEL = "nomic-embed-text"
TEMPERATURE = 0
SEED = 7
NUM_CTX = 8192          # context window we ask Ollama for
MAX_REPLY_TOKENS = 350  # longest reply of one model call

MAX_TURNS = 6           # model calls per request
TOKEN_BUDGET = 12000    # input + output tokens per request
MAX_TOOL_CHARS = 1500   # a longer tool result is cut

TOP_K = 3               # rule chunks returned by the search
MIN_SCORE = 0.45        # chunks less similar than this are ignored
