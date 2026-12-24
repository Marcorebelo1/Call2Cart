"""Manual integration checks for the backend."""

import sys
from pathlib import Path

# controlled_store/ lives at the repository root, outside backend/.
sys.path.append(str(Path(__file__).resolve().parents[2]))
