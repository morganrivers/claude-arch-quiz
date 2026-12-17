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

# the quiz session grades: run hands it the task, grade records it; a closed session is resumed, then claude -p
import io, contextlib, subprocess
shown, notes = [], []
aq.show_window = lambda fragment, title, wait: shown.append(title)
aq.notify = notes.append
values = {"q1": "A", "q2": "B", "q3": "the user\u0027s id", "q4": "", "difficulty": "2"}
def open_sent():
    with aq.locked_state() as st:
        q = aq.open_quiz(st, "s1", proj, None, None)
        st["pending"][q].update(level=aq.START_LEVEL, repeats=[])  # the 4 question key above, whatever is due
    aq.key_path(q).write_text(json.dumps({"questions": key, "intro": plan.intro()}))
    aq.answers_path(q).write_text(json.dumps(values))
    return q
good = {"grades": [{"question": 3, "grade": 7, "explanation": "Close."}], "misconceptions": "None shown."}
def err(graded):
    try: aq.graded_result(key, values, graded); return ""
    except SystemExit as e: return str(e)
assert err(good) == "", err(good)
assert "questions [3], each once; got [3, 4]" in err({**good, "grades": good["grades"] + [{"question": 4, "grade": 1, "explanation": "x"}]})
assert "got [3, 3]" in err({**good, "grades": good["grades"] * 2})
assert "whole number 0 to 10" in err({**good, "grades": [{"question": 3, "grade": 11, "explanation": "x"}]})
assert "explanation" in err({**good, "grades": [{"question": 3, "grade": 5}]})
assert "misconceptions" in err({"grades": good["grades"]})
result, _ = aq.graded_result(key, values, good)
assert [q["score"] for q in result["questions"]] == [1, 0, 0.7, 0] and result["user_difficulty"] == 2
# run: the worker writes to the ready pipe, run prints the grading task with the session marked as grader
qid3 = open_sent()
fake_claude = subprocess.Popen([sys.executable, "-c", "import sys; print('up', flush=True); sys.stdin.read()", "claude"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
assert fake_claude.stdout.readline() == b"up\n"  # its command line is readable once it runs
os.environ.update({aq.GRADER_PID_ENV: str(fake_claude.pid), aq.GRADER_SESSION_ENV: "sess-1"})
# like the real worker: a process it started (the wrapper's output filter) keeps the pipe open, and the worker
# itself waits on after it wrote, so run must return on the line, not on the pipe's end
WORKER = """import os, subprocess, sys, time
fd = int(sys.argv[1])
subprocess.Popen(["sleep", "60"], pass_fds=(fd,))
os.write(fd, sys.argv[2].encode()); os.close(fd)
time.sleep(60)"""
workers = []
def fake_worker(cmd, q, ready_fd):
    workers.append(subprocess.Popen([sys.executable, "-c", WORKER, str(ready_fd), aq.ANSWERS_IN], pass_fds=(ready_fd,),
                                    start_new_session=True))
    return workers[-1]
aq.spawn = fake_worker
import signal
def hung(*_): raise AssertionError("run waits for the end of the pipe, not for the line")
signal.signal(signal.SIGALRM, hung)
signal.alarm(10)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    aq.run(qid3)
signal.alarm(0)
os.killpg(workers[0].pid, signal.SIGTERM); workers[0].wait()
task = out.getvalue()
assert f"{aq.CLI} grade {qid3} '<json>'" in task and "Developer wrote: the user\u0027s id" in task and "\\u0027" in task, task
with aq.locked_state() as st:
    assert st["pending"][qid3]["grader"] == {"pid": fake_claude.pid, "session": "sess-1"}
fake_claude.stdin.close(); fake_claude.wait()
# grade: a bad grade is refused and changes nothing; a good one records and shows the results
try: aq.grade_command(qid3, "{not json"); raise AssertionError("bad JSON accepted")
except SystemExit as e: assert "not valid JSON" in str(e)
assert aq.ungraded(qid3)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    aq.grade_command(qid3, json.dumps(good))
assert not aq.ungraded(qid3) and f"Quiz {qid3}" in out.getvalue() and shown[-1].endswith("question 3 7/10"), shown
# a session closed before grading: resumed headless to grade, in its own conversation
qid4 = open_sent()
resumed = []
def fake_resume(args, prompt, cwd):
    resumed.append(args)
    with contextlib.redirect_stdout(io.StringIO()):
        aq.grade_command(qid4, json.dumps(good))
    return {"result": "graded"}
aq.run_claude = fake_resume
read_end, write_end = os.pipe()
os.environ[aq.READY_FD_ENV] = str(write_end)
aq.hand_to_session(qid4, proj, {"pid": fake_claude.pid, "session": "sess-1"})  # that pid has ended
assert os.read(read_end, 100) == b"answers in\n" and not aq.ungraded(qid4) and not notes
assert resumed[0][:3] == ["--safe-mode", "--resume", "sess-1"] and f"Bash({aq.CLI} grade {qid4}:*)" in resumed[0][-1], resumed
# the resume fails: a separate claude -p grades, loudly
qid5 = open_sent()
def broken(args, prompt, cwd): raise RuntimeError("no such session")
aq.run_claude = broken
aq.ask_claude = lambda prompt, schema, cwd, tools: good
read_end, write_end = os.pipe()
os.environ[aq.READY_FD_ENV] = str(write_end)
aq.hand_to_session(qid5, proj, {"pid": fake_claude.pid, "session": "sess-1"})
assert not aq.ungraded(qid5) and len(notes) == 1 and "separate Claude run" in notes[0], notes
log_text = (aq.DATA / "events.log").read_text()
assert "resuming the quiz session failed: RuntimeError" not in log_text and "resuming the quiz session failed: no such session" in log_text
# the session closed before the user sent the quiz: run is gone, the pipe is broken, the session is still resumed
qid6 = open_sent()
aq.run_claude = fake_resume
resumed.clear()
read_end, write_end = os.pipe()
os.close(read_end)
os.environ[aq.READY_FD_ENV] = str(write_end)
qid4 = qid6  # fake_resume grades qid4
aq.hand_to_session(qid6, proj, {"pid": fake_claude.pid, "session": "sess-1"})
assert not aq.ungraded(qid6) and resumed and "`run` is gone" in (aq.DATA / "events.log").read_text()
print("session grading ok")
print(open(aq.LOG if hasattr(aq, "LOG") else aq.DATA / "events.log").read()[-600:])
