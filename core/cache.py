"""
Ashoka-10 Engine (A10) - Thread-Safe Disk Response Cache
Caches LLM and YouTube API responses with TTL under the configured cache directory.
"""

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, Optional

from core.config import get_cache_dir


class ResponseCache:
    """Thread-safe TTL file cache keyed by SHA-256 of canonical request parameters."""

    def __init__(self, namespace: str, cache_dir: Optional[Path] = None, ttl_seconds: int = 86400):
        base = Path(cache_dir) if cache_dir else get_cache_dir()
        self.dir = base / namespace
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()

    @staticmethod
    def make_key(payload: Any) -> str:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        path = self.dir / f"{key}.json"
        with self._lock:
            if not path.exists():
                return None
            try:
                with open(path, "r", encoding="utf-8") as f:
                    entry = json.load(f)
                created_at = float(entry.get("created_at", 0))
                if self.ttl_seconds > 0 and (time.time() - created_at) > self.ttl_seconds:
                    path.unlink(missing_ok=True)
                    return None
                return entry.get("value")
            except (OSError, ValueError, TypeError):
                return None

    def set(self, key: str, value: Any) -> None:
        path = self.dir / f"{key}.json"
        tmp_path = self.dir / f"{key}.json.tmp"
        entry = {"created_at": time.time(), "value": value}
        with self._lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(entry, f, ensure_ascii=False)
            tmp_path.replace(path)
