"""ADP-01, ENG-01: mencari level, kapan berhenti, dan tingkat kesulitan soal berikutnya."""
from .params import LEVELS


def evaluate(items: list[dict], start: int, p: dict, stop: dict) -> dict:
    """items: [{score 0..1 atau None bila menunggu penilaian, weight}] menurut urutan dikerjakan.

    Level dinilai tiap satu blok soal: tinggi naik, rendah turun, di antaranya berarti level sudah stabil.
    {level, target, moves, items, scored, done, reason}
    """
    low, high = LEVELS
    level, drift, moves = start, 0, []
    block: list[dict] = []
    total = scored = 0
    done = reason = None
    for item in items:
        total += item["weight"]
        block.append(item)
        if item["score"] is not None:
            scored += item["weight"]
            drift = max(min(drift + (1 if item["score"] >= 0.5 else -1), 1), -1)  # benar lebih sulit, salah lebih mudah
        if sum(i["weight"] for i in block) >= p["block"]:
            known = [i for i in block if i["score"] is not None]
            weight = sum(i["weight"] for i in known)
            score = 100 * sum(i["score"] * i["weight"] for i in known) / weight if weight else None
            step = 0
            if score is not None and len(moves) < p["max_moves"]:
                step = 1 if score >= p["up"] and level < high else -1 if score <= p["down"] and level > low else 0
            if step:
                moves.append({"from": level, "to": level + step, "score": round(score, 2), "items": total})
                level, drift = level + step, 0
            elif total >= stop["min_items"]:
                done, reason = True, "LEVEL_STABLE"
            block = []
        if not done and total >= stop["max_items"]:
            done, reason = True, "MAX_ITEMS"
        if done:
            break
    return {"level": level, "target": max(min(level + drift, high), low), "moves": moves, "items": total, "scored": scored,
            "done": bool(done), "reason": reason or "NOT_FINISHED"}


def pick(pool: list[dict], target: int, used: dict, seen: dict, rng) -> dict | None:
    """Soal berikutnya dari pool [{id, code, difficulty, subcompetency}].

    Subkompetensi yang paling sedikit terwakili dulu, lalu yang paling dekat ke target, lalu yang belum pernah dikerjakan.
    rng dibuat dari attempt dan nomor soal, jadi pilihannya acak tetapi bisa diulang persis.
    """
    ranked = sorted(pool, key=lambda q: q["code"])
    shuffle = {q["id"]: rng.random() for q in ranked}
    return min(ranked, default=None, key=lambda q: (used.get(q["subcompetency"], 0), abs(q["difficulty"] - target),
                                                    seen.get(q["id"], 0), shuffle[q["id"]]))
