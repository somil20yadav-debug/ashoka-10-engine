"""One-command backup: database + config, timestamped, restorable by copy.

The database holds the learning loop (recorded outcomes, competitor data,
debates). Losing it means A10 forgets what worked, so `a10 backup` copies
it with SQLite's own backup API (safe while A10 is running) next to the
config files. No keys are copied: `.env` is deliberately left out.
"""

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from core.config import CONFIG_DIR, PROJECT_ROOT, get_db_path
from core.db import init_db


def run_backup(dest: Optional[Path] = None) -> Dict[str, Any]:
    init_db()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = Path(dest) if dest else PROJECT_ROOT / "backups" / stamp
    target.mkdir(parents=True, exist_ok=True)
    db_path = get_db_path()
    with sqlite3.connect(str(db_path)) as src, \
            sqlite3.connect(str(target / db_path.name)) as dst:
        src.backup(dst)
    copied = [db_path.name]
    for cfg in sorted(CONFIG_DIR.glob("*.yaml")):
        shutil.copy2(cfg, target / cfg.name)
        copied.append(cfg.name)
    return {"status": "BACKED_UP", "path": str(target), "files": copied,
            "note": "Restore by copying the .db file back over the live one. "
                    "Keys (.env) are never backed up."}
