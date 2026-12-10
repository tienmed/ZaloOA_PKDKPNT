"""Silent 24/7 runner for Zalo OA Gateway (safe under pythonw.exe on Windows)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
os.chdir(PROJECT_ROOT)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "gateway_24x7.log"

# Redirect stdout/stderr so uvicorn logging never fails under pythonw.exe (where sys.stdout is None)
_log_stream = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
if sys.stdout is None:
    sys.stdout = _log_stream
if sys.stderr is None:
    sys.stderr = _log_stream


def main() -> None:
    import uvicorn

    host = os.environ.get("GATEWAY_HOST", "127.0.0.1")
    port = int(os.environ.get("GATEWAY_PORT", "8088"))
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        log_level="info",
        access_log=True,
        use_colors=False,
    )


if __name__ == "__main__":
    main()
