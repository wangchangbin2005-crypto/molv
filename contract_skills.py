"""Hot-pluggable Contract Domain Skill registry, router, and prompt injector."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
PREFERRED_ORDER = ("labor_service", "tech_service", "purchase", "software_license", "nda")


def _load_all() -> list[dict[str, Any]]:
    if not SKILLS_DIR.is_dir():
        return []
    loaded: list[dict[str, Any]] = []
    for path in sorted(SKILLS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or not data.get("id") or not data.get("name"):
            continue
        loaded.append(
            {
                "id": str(data["id"]),
                "name": str(data["name"]),
                "short": str(data.get("short") or data["name"][:2]),
                "version": str(data.get("version") or "1.0"),
                "kind": str(data.get("kind") or "generic"),
                "default_role": str(data.get("default_role") or ""),
                "description": str(data.get("description") or ""),
                "keywords": [str(k) for k in data.get("keywords") or [] if str(k).strip()],
                "required_clauses": [str(c) for c in data.get("required_clauses") or [] if str(c).strip()],
                "redlines": [str(r) for r in data.get("redlines") or [] if str(r).strip()],
                "draft_guidance": str(data.get("draft_guidance") or ""),
                "sample_prompt": str(data.get("sample_prompt") or ""),
            }
        )
    order_index = {sid: idx for idx, sid in enumerate(PREFERRED_ORDER)}
    loaded.sort(key=lambda item: (order_index.get(item["id"], 999), item["id"]))
    return loaded


def list_skills() -> list[dict[str, Any]]:
    return _load_all()


def get_skill(skill_id: str) -> dict[str, Any] | None:
    sid = (skill_id or "").strip()
    if not sid:
        return None
    for item in _load_all():
        if item["id"] == sid:
            return item
    return None


def resolve_skill(skill_id: str = "", text: str = "", fallback_kind: str = "") -> dict[str, Any] | None:
    """Resolve an explicit skill_id or auto-route from user brief/source text."""
    explicit = get_skill(skill_id)
    if explicit:
        return {**explicit, "route_mode": "manual", "matched_keywords": []}

    haystack = (text or "").lower()
    if haystack.strip():
        best: dict[str, Any] | None = None
        best_score = 0
        best_hits: list[str] = []
        for skill in _load_all():
            hits = [kw for kw in skill["keywords"] if kw.lower() in haystack]
            # Longer keywords carry stronger domain signal (e.g. "劳务合同" > "合同")
            score = sum(max(1, len(kw)) for kw in hits)
            if score > best_score:
                best_score = score
                best = skill
                best_hits = hits[:4]
        if best and best_score > 0:
            return {**best, "route_mode": "auto", "matched_keywords": best_hits}

    if fallback_kind:
        for skill in _load_all():
            if skill["kind"] == fallback_kind:
                return {**skill, "route_mode": "kind", "matched_keywords": []}
    return None


def summarize_skill(skill: dict[str, Any] | None) -> dict[str, Any] | None:
    if not skill:
        return None
    return {
        "id": skill["id"],
        "name": skill["name"],
        "short": skill["short"],
        "version": skill["version"],
        "kind": skill["kind"],
        "route_mode": skill.get("route_mode", "auto"),
        "matched_keywords": list(skill.get("matched_keywords") or []),
        "required_clauses": list(skill.get("required_clauses") or []),
        "redlines": list(skill.get("redlines") or []),
    }


def draft_prompt_section(skill: dict[str, Any] | None) -> str:
    if not skill:
        return ""
    clauses = "；".join(skill.get("required_clauses") or [])
    redlines = "；".join(skill.get("redlines") or [])
    guidance = skill.get("draft_guidance") or ""
    return (
        f"【已激活领域技能：{skill['name']} Skill v{skill['version']}】\n"
        f"- 必备条款骨架：{clauses}\n"
        f"- 领域风控红线：{redlines}\n"
        f"- 专业起草指引：{guidance}\n"
        f"请优先遵循以上技能包的条款骨架与风控红线，如用户未提供关键商业事实，写入【待确认】并列入 missing。"
    )


def review_checks(skill: dict[str, Any] | None) -> list[str]:
    if not skill:
        return []
    return [f"[{skill['name']} Skill] {r}" for r in skill.get("redlines") or []]
