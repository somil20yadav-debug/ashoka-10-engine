import json
from pathlib import Path

from core import cli
from core.youtube_recon import YouTubeCompetitorRecon


def test_youtube_recon_never_fabricates_without_key(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    recon = YouTubeCompetitorRecon(api_key="")
    res = recon.analyze_topic_saturation("Dyatlov Pass")
    assert res["status"] == "INSUFFICIENT_DATA"
    assert res["sample_size"] == 0
    assert res["average_views"] is None
    assert res["saturation_level"] == "insufficient data"
    assert res["top_competitors"] == []


def test_cli_demo_runs_offline_and_writes_dossier(isolated_paths, capsys):
    exit_code = cli.main(["demo", "--proposal", "The Bronze Age Collapse"])
    assert exit_code == 0

    out = capsys.readouterr().out
    assert "[DEMO] VERDICT:" in out
    assert "Rubric: v1.0.0" in out
    assert "If you say YES, I will proceed." in out

    archive_dirs = [p for p in Path(isolated_paths["archive_dir"]).iterdir() if p.is_dir()]
    assert len(archive_dirs) == 1
    dossier_dir = archive_dirs[0]

    assert (dossier_dir / "DEBATE_TRANSCRIPT.md").exists()
    assert (dossier_dir / "SCORECARD.json").exists()
    assert (dossier_dir / "ASSET_SPEC.txt").exists()
    assert (dossier_dir / "PRODUCTION_DOSSIER.docx").exists() or (dossier_dir / "PRODUCTION_DOSSIER.txt").exists()

    sc_json = json.loads((dossier_dir / "SCORECARD.json").read_text(encoding="utf-8"))
    assert sc_json["rubric_version"] == "1.0.0"
    assert sc_json["token_usage"]["mode"] == "deterministic_fallback"
    assert sc_json["recon"]["status"] == "INSUFFICIENT_DATA"


def test_cli_check_runs_real_linters(isolated_paths, capsys):
    exit_code = cli.main(["check", "SCRIPT", "They tried to slaughter the garrison in silence.", "--offline"])
    assert exit_code == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["area"] == "SCRIPT"
    assert data["yellow_dollar"]["violations_found"] == 1
    assert "cadence" in data
    assert len(data["ministry_feedback"]) == 3
