"""Mesin adaptif tanpa database (ADP-03, ENG-01..04): setiap baris tabel PRD bab 7."""
import random

import pytest

from app.adaptive import dda, fsm, params, placement, rules, zpd

P = params.DEFAULTS["engine"]


def items(*scores, weight=1):
    return [{"score": s, "weight": weight} for s in scores]


def test_every_move_outside_the_table_is_rejected():
    events = {e for _, e in fsm.TABLE}
    states = {s for s, _ in fsm.TABLE} | set(fsm.TABLE.values())
    assert states == set(fsm.SHOWN) == set(fsm.ACTIONS)
    for state in states:
        for event in events:
            if (state, event) in fsm.TABLE:
                assert fsm.move(state, event) == fsm.TABLE[state, event]
            else:
                with pytest.raises(fsm.BadMove):
                    fsm.move(state, event)


def test_highest_priority_rule_wins_and_all_matches_are_recorded():
    facts = {"valid": True, "prerequisites_met": True, "was_mastered": False, "failures": 0, "score": 100, "items": 10}
    m = P["mastery"]
    assert rules.decide(facts, m)["rule"] == "R5_MASTERY"
    assert rules.decide({**facts, "items": 9}, m)["rule"] == "R6_NEXT"
    assert rules.decide({**facts, "score": 99}, m)["rule"] == "R6_NEXT"
    both = rules.decide({**facts, "prerequisites_met": False}, m)  # AC-16
    assert both["rule"] == "R2_PREREQUISITE" and both["matched"] == ["R2_PREREQUISITE", "R5_MASTERY", "R6_NEXT"]
    assert rules.decide({**facts, "valid": False, "prerequisites_met": False}, m)["rule"] == "R1_EVIDENCE"
    assert rules.decide({**facts, "was_mastered": True, "score": 79}, m)["rule"] == "R3_REVIEW"
    assert rules.decide({**facts, "failures": 2, "score": 10}, m)["rule"] == "R4_STRUGGLE"
    assert all(rules.decide(facts, m) == rules.decide(facts, m) for _ in range(5))


def answers(*scores, helped=False):
    return [{"score": s, "helped": helped} for s in scores]


def test_dda():
    p = P["dda"]
    assert dda.evaluate(answers(*[1] * 7), 5, p)["reason"] == "DDA_NOT_ENOUGH"
    assert dda.evaluate(answers(*[1] * 8), 5, p)["level"] == 6
    assert dda.evaluate(answers(*[1] * 10), 10, p)["level"] == 10
    assert dda.evaluate(answers(*[0] * 10, helped=True), 5, p)["level"] == 4
    assert dda.evaluate(answers(*[0] * 10, helped=True), 1, p)["level"] == 1
    for place in range(8):  # AC-07: satu kesalahan tidak menurunkan tingkat
        one = [1] * 8
        one[place] = 0
        assert dda.evaluate(answers(*one), 5, p)["level"] >= 5
    # bantuan mengurangi kemandirian: hasil sempurna dengan petunjuk belum tentu naik
    assert dda.performance(answers(*[1] * 10, helped=True), p)["p"] == 80
    # P = 100 x (0,6 x 0,5 + 0,2 x 1 + 0,2 x (1 - 1)): paruh awal benar semua, paruh akhir salah semua
    assert dda.performance(answers(1, 1, 1, 1, 1, 0, 0, 0, 0, 0), p)["p"] == 50


def place(*scores, **stop):
    return placement.evaluate(items(*scores), 5, P["placement"], {**P["stopping"], **stop})


def test_placement_moves_and_stops():
    assert place(*[1] * 14)["done"] is False and place(*[1] * 14)["reason"] == "NOT_FINISHED"
    top = place(*[1] * 30)
    assert top["level"] == 8 and len(top["moves"]) == 3 and top["done"]  # paling banyak tiga kali pindah
    assert place(*[0] * 30)["level"] == 2
    middle = place(*[1, 0, 1, 0, 1] * 3)
    assert middle["level"] == 5 and middle["reason"] == "LEVEL_STABLE" and middle["items"] == 15
    assert place(1)["target"] == 6 and place(0)["target"] == 4 and place()["target"] == 5
    waiting = placement.evaluate(items(None, None, None, weight=5), 5, P["placement"], P["stopping"])
    assert waiting["done"] and waiting["scored"] == 0 and waiting["level"] == 5


def test_pick_is_repeatable_and_balanced():
    pool = [{"id": n, "code": f"S{n:03}", "difficulty": n % 10 + 1, "subcompetency": n % 2} for n in range(40)]
    chosen = [placement.pick(pool, 7, {}, {}, random.Random("a")) for _ in range(3)]
    assert chosen[0] == chosen[1] == chosen[2] and chosen[0]["difficulty"] == 7
    assert placement.pick(pool, 7, {0: 3}, {}, random.Random("a"))["subcompetency"] == 1
    assert placement.pick([], 7, {}, {}, random.Random("a")) is None


def test_zpd_filters_before_it_ranks():
    base = {"skill": "reading", "blocks": 3, "licensed": True, "prerequisites_met": True}
    pool = [{**base, "id": 1, "code": "A", "difficulty": 5}, {**base, "id": 2, "code": "B", "difficulty": 6},
            {**base, "id": 3, "code": "C", "difficulty": 5, "licensed": False}, {**base, "id": 4, "code": "D", "difficulty": 5, "prerequisites_met": False}]
    ranked = zpd.rank(pool, {"level": 5, "focus": []}, P["zpd"])
    assert {m["id"] for m in ranked} == {1, 2}  # AC-17
    assert ranked == zpd.rank(list(reversed(pool)), {"level": 5, "focus": []}, P["zpd"])


@pytest.mark.parametrize("bad", [{"dda": {"up": 40}}, {"dda": {"w_accuracy": 0.9}}, {"stopping": {"min_items": 50}},
                                 {"placement": {"start": 11}}, {"lain": 1}, {"mastery": {"score": 101}}])
def test_bad_parameters(bad):
    with pytest.raises(ValueError):
        params.checked("engine", bad)


def test_rubric_weights_add_up():
    for kind in ("speaking", "writing"):
        rubric = params.DEFAULTS[kind]
        assert params.checked(kind, rubric) == rubric
        assert params.total(rubric, {d["key"]: {"score": 100} for d in rubric["dimensions"]}) == 100
        with pytest.raises(ValueError):
            params.checked(kind, {**rubric, "dimensions": rubric["dimensions"][:2]})
