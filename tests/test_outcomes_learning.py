"""Outcome learning: Long/Shorts apart, writer applies winning hook shape."""
import json

from core.outcomes import format_of, import_outcomes_json, lessons
from core.storytelling import generate_script


def _seed(tmp_path, monkeypatch):
    import core.db as db
    monkeypatch.setattr(db, "get_db_path", lambda: tmp_path / "t.db")
    rows = [{"id": f"v{i}", "title": t, "views": v, "secs": 45}
            for i, (t, v) in enumerate([
                ("Why Aliens Will Never Reply", 90),
                ("Why Nobody Trusts The Signal", 80),
                ("Never Open The Black Box", 70),
                ("A Quiet Day In The Village", 5),
                ("The Slow River Story", 4),
                ("Walking Through Old Streets", 3),
            ])]
    f = tmp_path / "shorts.json"
    f.write_text(json.dumps(rows))
    return import_outcomes_json([str(f)])


def test_format_split():
    assert format_of(45) == "shorts"
    assert format_of(600) == "long"
    assert format_of(None) is None


def test_import_and_lessons(tmp_path, monkeypatch):
    out = _seed(tmp_path, monkeypatch)
    assert out["by_format"] == {"shorts": 6}
    l = lessons("shorts")
    assert l["ready"] and "never_no" in l["winning_shapes"]
    assert lessons("long")["ready"] is False  # formats never mix


def test_writer_applies_lesson_and_flags_dead_topic(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    l = lessons("shorts")
    s = generate_script("A clerk finds a locked company file", fmt="shorts",
                        seconds=37, lessons=l)
    assert s["scenes"][0]["text"].startswith(
        ("No one was ever supposed", "Why did nobody believe"))
    assert s["lessons_applied"]
    dead = generate_script("The slow river story", fmt="shorts",
                           seconds=37, lessons=l)
    assert any("dead video" in a for a in dead["lessons_applied"])
