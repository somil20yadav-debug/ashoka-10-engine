import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import clear_config_cache


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch):
    """Isolate SQLite DB, archive directory, and cache directory for every test."""
    db_path = tmp_path / "test_ashoka10.sqlite"
    archive_dir = tmp_path / "records"
    cache_dir = tmp_path / "cache"

    monkeypatch.setenv("A10_DB_PATH", str(db_path))
    monkeypatch.setenv("A10_ARCHIVE_DIR", str(archive_dir))
    monkeypatch.setenv("A10_CACHE_DIR", str(cache_dir))
    # Tests are offline by contract: never reach the live YouTube helper
    # bridge that may exist on the developer's machine.
    monkeypatch.setenv("A10_YOUTUBE_HELPER_CMD", "off")
    clear_config_cache()
    yield {
        "db_path": db_path,
        "archive_dir": archive_dir,
        "cache_dir": cache_dir,
    }
    clear_config_cache()
