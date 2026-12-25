"""ADP-03: tabel status PRD 7.9.2. Perpindahan di luar tabel ditolak."""

TABLE = {
    ("NOT_STARTED", "start"): "INITIAL_ASSESSMENT",
    ("INITIAL_ASSESSMENT", "level_moved"): "INITIAL_ASSESSMENT",
    ("INITIAL_ASSESSMENT", "placed"): "PROFILE_UPDATE",
    ("PROFILE_UPDATE", "evidence_ok"): "LEARNING",
    ("PROFILE_UPDATE", "evidence_weak"): "EVIDENCE_PENDING",
    ("EVIDENCE_PENDING", "ready"): "ASSESSMENT",
    ("LEARNING", "material_done"): "PRACTICE",
    ("PRACTICE", "practice_sent"): "ASSESSMENT",
    ("ASSESSMENT", "graded"): "FEEDBACK",
    ("ASSESSMENT", "invalid"): "EVIDENCE_PENDING",
    ("FEEDBACK", "struggling"): "REINFORCEMENT",
    ("FEEDBACK", "continue"): "LEARNING",
    ("FEEDBACK", "mastered"): "MASTERED",
    ("REINFORCEMENT", "reinforced"): "PRACTICE",
    ("MASTERED", "declined"): "REVIEW",
    ("REVIEW", "retention_low"): "REINFORCEMENT",
    ("REVIEW", "retention_ok"): "MASTERED",
}


class BadMove(ValueError):
    pass


def move(state: str, event: str) -> str:
    try:
        return TABLE[state, event]
    except KeyError:
        raise BadMove(f"{state} + {event}") from None


# Status yang dilihat pengguna di Learning Map (PRD 7.5).
SHOWN = {"NOT_STARTED": "not_assessed", "INITIAL_ASSESSMENT": "in_progress", "PROFILE_UPDATE": "in_progress",
         "EVIDENCE_PENDING": "evidence_pending", "LEARNING": "in_progress", "PRACTICE": "in_progress",
         "ASSESSMENT": "in_progress", "FEEDBACK": "in_progress", "REINFORCEMENT": "in_progress", "MASTERED": "mastered",
         "REVIEW": "review_required"}
ACTIONS = {"NOT_STARTED": "placement", "INITIAL_ASSESSMENT": "placement", "PROFILE_UPDATE": "learn",
           "EVIDENCE_PENDING": "assessment", "LEARNING": "learn", "PRACTICE": "practice", "ASSESSMENT": "assessment",
           "FEEDBACK": "learn", "REINFORCEMENT": "reinforcement", "MASTERED": "none", "REVIEW": "review"}


def shown(state: str, prerequisites_met: bool, evidence: dict) -> str:
    if state not in ("MASTERED", "REVIEW") and not prerequisites_met:
        return "locked"
    if state == "INITIAL_ASSESSMENT" and evidence.get("incomplete"):
        return "evidence_pending"
    return SHOWN[state]
