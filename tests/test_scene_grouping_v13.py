"""v1.3.0 scene grouping: ~199 script sentences become ~47 main scenes,
configurable, with no sentence lost — and the pack still imports directly
into Matchsticks (cross-repo test, read-only use of Matchsticks code)."""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from core.production import (
    build_production_pack,
    build_scenes,
    default_target_scenes,
    group_lines_into_scenes,
)

TOPIC = "POV: Your Boss Mocks Your Old Car — You Own the Building His Office Rents"


def _script(sentences=199):
    # ~9-10 words per sentence, like a real 13-minute narration script.
    return " ".join(
        f"The hero faces problem number {i} and stays calm today."
        for i in range(1, sentences + 1))


def test_default_grouping_199_sentences_to_about_47_scenes():
    pack = build_production_pack(TOPIC, script_text=_script(199), niche="stickman")
    assert pack["sentence_count"] == 199
    assert 40 <= pack["scene_count"] <= 55, pack["scene_count"]
    assert pack["scene_count"] == len(pack["scenes"]) < 199
    # No sentence lost, duplicated, or reordered.
    grouped = [s for scene in pack["scenes"] for s in scene["sentences"]]
    assert grouped == [f"The hero faces problem number {i} and stays calm today."
                       for i in range(1, 200)]
    for scene in pack["scenes"]:
        assert scene["text"] == scene["caption"] == " ".join(scene["sentences"])
        assert scene["duration"] == scene["seconds"] > 0
        assert scene["camera"] and scene["mood"] and scene["image_prompt"]


def test_target_scenes_is_configurable():
    scenes = build_scenes(TOPIC, _script(199), target_scenes=47)
    assert len(scenes) == 47
    assert len(build_scenes(TOPIC, _script(199), target_scenes=10)) == 10
    # Asking for more scenes than sentences just keeps one per sentence.
    assert len(build_scenes(TOPIC, "One line here. Another line follows.",
                            target_scenes=99)) == 2
    pack = build_production_pack(TOPIC, script_text=_script(199),
                                 niche="stickman", target_scenes=47)
    assert pack["scene_count"] == 47 and pack["target_scenes"] == 47


def test_short_script_keeps_one_scene_per_line():
    scenes = build_scenes(TOPIC, "Your boss laughs at your car. "
                                  "His company pays rent to you.")
    assert len(scenes) == 2
    assert scenes[0]["sentence_count"] == 1
    assert default_target_scenes(["a b c"] * 4, "long") == 4


def test_grouping_is_word_balanced_and_exact():
    lines = [" ".join(["word"] * n) + "." for n in (30, 2, 2, 2, 30, 2, 2, 2)]
    groups = group_lines_into_scenes(lines, 4)
    assert len(groups) == 4
    assert [ln for g in groups for ln in g] == lines
    # A huge final line must not collapse the earlier groups.
    lines = ["Short one.", "Short two.", "Short three.",
             " ".join(["word"] * 100) + "."]
    assert len(group_lines_into_scenes(lines, 3)) == 3


def _matchsticks_project_tools():
    """Load Matchsticks' own import_pack read-only, if the repo is present."""
    candidates = []
    if os.environ.get("MATCHSTICKS_PATH"):
        candidates.append(Path(os.environ["MATCHSTICKS_PATH"]))
    candidates.append(Path(__file__).resolve().parents[2] / "matchsticks")
    for root in candidates:
        module_path = root / "scripts" / "project_tools.py"
        if module_path.exists():
            sys.dont_write_bytecode = True  # never write into that repo
            spec = importlib.util.spec_from_file_location(
                "matchsticks_project_tools", module_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    return None


def test_pack_imports_directly_into_matchsticks(tmp_path):
    project_tools = _matchsticks_project_tools()
    if project_tools is None:
        pytest.skip("Matchsticks repo not found beside A10 (set MATCHSTICKS_PATH)")
    pack = build_production_pack(TOPIC, script_text=_script(199),
                                 niche="stickman", target_scenes=47)
    pack_path = tmp_path / "pack.json"
    pack_path.write_text(json.dumps(pack), encoding="utf-8")
    project_dir = tmp_path / "project"
    result = project_tools.import_pack(str(pack_path), str(project_dir))
    assert result["scenes"] == 47
    assert result["title"] == pack["title"]
    scenes_tsv = (project_dir / "SCENES.tsv").read_text(encoding="utf-8").splitlines()
    assert len(scenes_tsv) == 48  # header + 47 main scenes, not 199
    script_lines = [ln for ln in (project_dir / "SCRIPT.md")
                    .read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(script_lines) == 48  # title + 47 scene texts
    meta = json.loads((project_dir / "pack_meta.json").read_text(encoding="utf-8"))
    assert meta["tags"] == pack["tags"]
    assert meta["thumbnail_ideas"] == pack["thumbnail_ideas"]
