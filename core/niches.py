"""Niche profiles: generic ministry roles, niche-specific questions.

The 11 ministries keep generic jobs (hook, evidence, audience, money, risk).
A niche profile only changes the lens: audience, evidence standard, hook
style, risks, and per-ministry focus overrides. History is the default and
preserves the original council behaviour.
"""

from functools import lru_cache
from typing import Any, Dict, List

from core.config import CONFIG_DIR, _read_yaml


@lru_cache(maxsize=1)
def load_niches() -> Dict[str, Any]:
    path = CONFIG_DIR / "niches.yaml"
    if not path.exists():
        return {"default_niche": "general", "profiles": {"general": {"label": "General Creator"}}}
    return _read_yaml(path)


def list_niches() -> List[Dict[str, str]]:
    data = load_niches()
    return [
        {"id": nid, "label": p.get("label", nid)}
        for nid, p in data.get("profiles", {}).items()
    ]


def get_niche_profile(niche: str = None) -> Dict[str, Any]:
    data = load_niches()
    profiles = data.get("profiles", {})
    chosen = (niche or data.get("default_niche") or "general").strip().lower()
    if chosen not in profiles:
        raise ValueError(
            f"Unknown niche '{niche}'. Available: {sorted(profiles)} "
            "(add yours in config/niches.yaml)"
        )
    profile = dict(profiles[chosen])
    profile["id"] = chosen
    return profile


def ministry_mandate(ministry: Dict[str, Any], profile: Dict[str, Any]) -> str:
    """Generic mandate + niche lens, so the same minister asks niche questions."""
    focus = (profile.get("ministry_focus") or {}).get(str(ministry.get("id")))
    base = focus or ministry.get("mandate", "")
    return (
        f"{base}. Niche: {profile.get('label', profile.get('id'))}. "
        f"Audience: {profile.get('audience', 'general viewers')}. "
        f"Evidence standard: {profile.get('evidence_standard', 'verifiable claims')}. "
        f"Hook style that works here: {profile.get('hook_style', 'one clear promise')}. "
        f"Watch these risks: {', '.join(profile.get('risks', [])) or 'weak packaging'}."
    )
