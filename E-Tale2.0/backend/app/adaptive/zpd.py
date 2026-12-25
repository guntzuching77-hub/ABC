"""ENG-04: materi mana yang direkomendasikan (PRD 7.9.5). Kelas sekolah tidak ikut menentukan (AC-02)."""


def score(material: dict, learner: dict, p: dict) -> dict:
    """material: {difficulty, skill, blocks}; learner: {level, focus}."""
    gap = material["difficulty"] - learner["level"]
    parts = {"ability_fit": round(1 - abs(gap) / 9, 4), "prerequisite_readiness": 1.0,
             "objective_relevance": 1.0 if not learner["focus"] or material["skill"] in learner["focus"] else 0.5,
             "challenge_range": 1.0 if -p["below"] <= gap <= p["above"] else 0.0,
             "content_availability": 1.0 if material["blocks"] else 0.0}
    weights = dict(zip(parts, ("w_ability", "w_prerequisite", "w_objective", "w_challenge", "w_content")))
    return {**parts, "total": round(sum(parts[k] * p[w] for k, w in weights.items()), 4)}


def rank(materials: list[dict], learner: dict, p: dict) -> list[dict]:
    """Syarat mutlak: prasyarat terpenuhi dan materi berlisensi (AC-17). Sisanya diurutkan menurut CandidateScore."""
    ready = [m for m in materials if m["licensed"] and m["prerequisites_met"]]
    scored = [{**m, "score": score(m, learner, p)} for m in ready]
    return sorted(scored, key=lambda m: (-m["score"]["total"], m["code"]))
