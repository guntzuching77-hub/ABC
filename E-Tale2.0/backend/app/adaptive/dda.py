"""ENG-03: tingkat kesulitan latihan (PRD 7.9.3). Waktu pengerjaan tidak ikut dihitung."""
from .params import LEVELS


def performance(answers: list[dict], p: dict) -> dict:
    """answers: [{score 0..1, helped}] dari yang paling lama.
    Consistency = 1 dikurangi selisih akurasi separuh awal dan separuh akhir."""
    scores = [a["score"] for a in answers]
    half = len(scores) // 2
    accuracy = sum(scores) / len(scores)
    independence = sum(not a["helped"] for a in answers) / len(answers)
    consistency = 1 - abs(sum(scores[:half]) / half - sum(scores[half:]) / (len(scores) - half)) if half else 1.0
    value = 100 * (p["w_accuracy"] * accuracy + p["w_independence"] * independence + p["w_consistency"] * consistency)
    return {"accuracy": round(accuracy, 4), "independence": round(independence, 4), "consistency": round(consistency, 4),
            "p": round(value, 2), "answers": len(answers)}


def evaluate(answers: list[dict], level: int, p: dict) -> dict:
    """{level, reason, evidence}. answers hanya yang dikerjakan setelah level terakhir berubah."""
    recent = answers[-p["window"]:]
    if len(recent) < p["min_answers"]:
        return {"level": level, "reason": "DDA_NOT_ENOUGH", "evidence": {"answers": len(recent)}}
    evidence = performance(recent, p)
    low, high = LEVELS
    if evidence["p"] >= p["up"] and level < high:
        return {"level": min(level + p["step"], high), "reason": "DDA_UP", "evidence": evidence}
    if evidence["p"] <= p["down"] and level > low:
        return {"level": max(level - p["step"], low), "reason": "DDA_DOWN", "evidence": evidence}
    return {"level": level, "reason": "DDA_STAY", "evidence": evidence}
