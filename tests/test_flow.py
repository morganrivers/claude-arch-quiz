import json, os, random, sys, time
from pathlib import Path
from setup_env import ROOT, DATA  # noqa: E402  (first: test data folder)
import archquiz as aq, concepts as cc
proj = str(ROOT)  # any folder; ask_claude is stubbed
cmap = {"overview": "It quizzes. It grades.", "concepts": [
    {"id": f"c{i}", "name": f"Concept {i}", "area": "operating", "summary": f"S{i}."} for i in range(10)]}
calls = []
def fake(prompt, schema, cwd, tools):
    calls.append(prompt)
    if schema is cc.SCHEMA:
        return cmap if len(calls) > 1 else {**cmap, "concepts": cmap["concepts"][:3]}  # first map fails the check
    core = [c for c in cmap["concepts"] if f'"{c["id"]}":' in prompt]
    focus = "session" if "<conversation>" in prompt else "recent"
    qs = [{"question": f"Context {n}. Q{n}?", "rephrase": "Said again?", "terms": [], "answer": "A.", "focus": "core", "concept": c["id"]} for n, c in enumerate(core)]
    qs += [{"question": "Context. S?", "rephrase": "Said again?", "terms": [], "answer": "A.", "focus": focus} for _ in range(4 - len(qs))]
    for q in qs[:2]: q.update(choices=list("abcd"), correct="A")
    return {"questions": qs}
aq.ask_claude = fake
tr = DATA / "session.jsonl"  # a session long enough for session questions
tr.write_text("\n".join(json.dumps({"type": t, "message": {"content": f"Message {i} about the quiz levels. " * 20}})
                        for i, t in enumerate(["user", "assistant"] * 3)))
with aq.locked_state() as st:
    qid = aq.open_quiz(st, "s1", proj, None, str(tr))
p = dict(json.loads(aq.STATE.read_text())["pending"][qid]) if hasattr(aq, "STATE") else None
with aq.locked_state() as st:
    p = dict(st["pending"][qid])
assert p["transcript"] == str(tr) and p["level"] == aq.START_LEVEL
plan = aq.make_plan(qid, p, random.Random(0))
assert len(calls) == 2 and "failed this check" in calls[1], "map retry"
assert len(plan.core) == 3 and plan.n_session == 1 and len(plan.previews) == 2 and plan.session, plan
assert not {c["id"] for c in plan.core} & {c["id"] for c in plan.previews}
key = aq.write_questions(qid, p, plan)
assert aq.still_open(qid, previewed=[c["id"] for c in plan.previews])
print("plan ok: core", [c["id"] for c in plan.core], "previews", [c["id"] for c in plan.previews])
aq.PAGES.mkdir(parents=True, exist_ok=True)
aq.key_path(qid).write_text(json.dumps({"questions": key, "intro": plan.intro()}))
assert aq.load_key(qid) == key
# record through the real grade(): question 1 wrong, the rest right
def fake_grade(prompt, schema, cwd, tools):
    return {"grades": [{"question": 3, "grade": aq.FREE_GRADE_MAX, "explanation": "ok"},
                       {"question": 4, "grade": aq.FREE_GRADE_MAX, "explanation": "ok"}], "misconceptions": "none"}
aq.ask_claude = fake_grade
result, _ = aq.grade(qid, proj, key, {"q1": "B", "q2": "A", "q3": "x", "q4": "y", "difficulty": "3"})
aq.ask_claude = fake
aq.render = lambda: None
score, note = aq.record_result(qid, result)
done = aq.done_quizzes(proj)
assert score == 75 and done[-1]["level"] == aq.START_LEVEL and done[-1]["claude_difficulty"] is None
assert note == f"Next quiz stays at level {aq.START_LEVEL} of {aq.MAX_LEVEL}.", note  # 75% is within 5 of 80%
assert done[-1]["previewed"] == [c["id"] for c in plan.previews] and done[-1]["questions"][0]["focus"] == "core"
k = cc.Knowledge(done)
missed = key[0]["concept"]
assert k.of(missed).mastery == 0.0 and all(k.of(c["id"]).waiting for c in plan.previews)
# next quiz: previewed concepts come first in core
with aq.locked_state() as st:
    qid2 = aq.open_quiz(st, "s1", proj, None, None)
    p2 = dict(st["pending"][qid2])
plan2 = aq.make_plan(qid2, p2, random.Random(0))
assert plan2.level == aq.START_LEVEL
assert [c["id"] for c in plan2.core][:2] == [c["id"] for c in plan.previews], plan2.core
assert plan2.session == "" and plan2.work_foci == {"recent"}
assert len(calls) == 3  # quiz 2 reused the stored map: calls are map, map fix, questions of quiz 1
print("flow ok; second quiz core", [c["id"] for c in plan2.core], "previews", [c["id"] for c in plan2.previews])
print(open(aq.LOG if hasattr(aq, "LOG") else aq.DATA / "events.log").read()[-600:])
