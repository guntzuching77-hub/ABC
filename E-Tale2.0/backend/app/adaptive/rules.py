"""ENG-02: aturan PRD 7.9.1. Diperiksa menurut urutan; yang pertama cocok dipakai."""

# (kode, alasan, syarat(facts, mastery), kejadian FSM)
RULES = (
    ("R1_EVIDENCE", "EVIDENCE_NOT_ENOUGH", lambda f, m: not f["valid"], "invalid"),
    ("R2_PREREQUISITE", "PREREQUISITE_NOT_MET", lambda f, m: not f["prerequisites_met"], "continue"),
    ("R3_REVIEW", "MASTERY_DECLINED", lambda f, m: f["was_mastered"] and f["score"] < m["retention"], "declined"),
    ("R4_STRUGGLE", "REPEATED_DIFFICULTY", lambda f, m: f["failures"] >= m["struggle_times"], "struggling"),
    ("R5_MASTERY", "MASTERY_REACHED", lambda f, m: f["score"] >= m["score"] and f["items"] >= m["min_items"], "mastered"),
    ("R6_NEXT", "KEEP_LEARNING", lambda f, m: True, "continue"),
)


def decide(facts: dict, mastery: dict) -> dict:
    """facts: {valid, prerequisites_met, was_mastered, failures, score, items}. Semua aturan yang cocok ikut dicatat."""
    matched = [(rule, reason, event) for rule, reason, test, event in RULES if test(facts, mastery)]
    rule, reason, event = matched[0]
    return {"rule": rule, "reason": reason, "event": event, "matched": [m[0] for m in matched]}
