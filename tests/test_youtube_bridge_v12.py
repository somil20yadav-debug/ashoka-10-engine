"""v1.2.0 YouTube secure-helper bridge: offline, fake helper, no network."""
import stat
import sys


def _fake_helper(tmp_path):
    """A helper that answers like the YouTube API, no key, no network."""
    script = tmp_path / "fake_youtube.py"
    script.write_text(
        "import json, sys\n"
        "endpoint = sys.argv[1]\n"
        "params = dict(a.split('=', 1) for a in sys.argv[2:] if '=' in a)\n"
        "assert 'key' not in params, 'A10 must never pass a key to the helper'\n"
        "if endpoint == 'search':\n"
        "    print(json.dumps({'items': [{'id': {'videoId': 'abc123'}}]}))\n"
        "elif endpoint == 'videos':\n"
        "    print(json.dumps({'items': [{'id': 'abc123', 'snippet': "
        "{'title': 'Boss Story', 'channelId': 'chan1', 'channelTitle': 'Chan', "
        "'publishedAt': '2026-12-01T00:00:00Z'}, 'statistics': {'viewCount': '5000'}, "
        "'contentDetails': {'duration': 'PT10M0S'}}]}))\n"
        "elif endpoint == 'channels':\n"
        "    print(json.dumps({'items': [{'contentDetails': {'relatedPlaylists': "
        "{'uploads': 'UU1'}}}]}))\n"
        "elif endpoint == 'playlistItems':\n"
        "    print(json.dumps({'items': [{'contentDetails': {'videoId': v}} "
        "for v in ('a', 'b', 'c')]}))\n"
        "else:\n"
        "    print(json.dumps({'items': []}))\n"
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return f"{sys.executable} {script}"


def test_youtube_bridge_without_env_key(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.setenv("A10_YOUTUBE_HELPER_CMD", _fake_helper(tmp_path))
    from core.youtube_recon import YouTubeCompetitorRecon
    recon = YouTubeCompetitorRecon(api_key="")
    assert recon.api_key is None
    assert recon.has_credentials is True
    assert recon.credential_source.startswith("helper:")
    result = recon.collect_competitor_videos("boss story", max_results=1,
                                             save_to_db=False, force_refresh=True)
    assert result["status"] == "LIVE_YOUTUBE_API_VERIFIED", result
    assert result["videos"][0]["title"] == "Boss Story"
    assert result["videos"][0]["views"] == 5000


def test_no_key_no_helper_stays_honest(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.setenv("A10_YOUTUBE_HELPER_CMD", "")
    import core.youtube_recon as yr
    monkeypatch.setattr(yr, "DEFAULT_YOUTUBE_HELPER", tmp_path / "missing.py")
    recon = yr.YouTubeCompetitorRecon(api_key="")
    assert recon.has_credentials is False
    result = recon.collect_competitor_videos("anything", save_to_db=False)
    assert result["status"] in ("INSUFFICIENT_DATA", "DB_CACHED_EVIDENCE")
