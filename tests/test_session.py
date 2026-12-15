import json, os, subprocess, sys, time
from setup_env import ROOT, DATA  # noqa: E402  (first: test data folder)
import archquiz as aq
import concepts

project = str(ROOT)

# report of a done quiz, with the concept and the misconceptions
cmap = {"overview": "O.", "concepts": [{"id": "c1", "name": "Auth", "area": "big picture", "summary": "Sessions sign users in."}]}
concepts.MapFile(aq.CONCEPTS, project).save(cmap)
rec = {"quiz_id": "q1", "status": "done", "started": time.time() - 600, "finished": time.time(), "user_difficulty": None,
       "claude_difficulty": None, "project": project, "score_pct": 50.0, "level": 1, "transcript": None,
       "misconceptions": "Thinks the browser sends the user id.",
       "questions": [{"kind": "mc", "focus": "core", "concept": "c1", "question": "Ctx. Q?", "choices": ["A x", "B y", "C z", "D w"],
                      "correct": "A", "user_answer": "B", "score": 0, "explanation": "Because.", "skipped": False},
                     {"kind": "free", "focus": "session", "question": "Ctx2. Q2?", "correct": "Ans.", "user_answer": "",
                      "score": 0, "explanation": "", "skipped": True}]}
aq.append_quiz(rec)
aq.append_quiz({"quiz_id": "q2", "project": project, "status": "failed", "error": "boom", "started": time.time(), "finished": time.time()})
r = aq.report_text("q1")
for part in ("50% at level 1", "Question 1 (core, score 0)", "Concept: Auth: Sessions sign users in.", "B y",
             "Correct: A", "User answered: B", "Explanation: Because.", "Question 2 (session, skipped)",
             "User answered: (blank)", "Misconceptions: Thinks the browser", "recent git work (no session conversation)"):
    assert part in r, (part, r)
assert aq.report_text("q2") == "Quiz q2: failed: boom"
try:
    aq.report_text("nope"); raise AssertionError("no error")
except SystemExit as e:
    assert "no quiz nope" in str(e)
print("report ok")

# config: none is {}, unknown keys and wrong types are errors
assert aq.config() == {}
for bad in ({"panel_comand": ["x"]}, {"panel_command": "x"}, {"panel_command": []}, ["x"]):
    aq.CONFIG.write_text(json.dumps(bad))
    try:
        aq.config(); raise AssertionError(bad)
    except ValueError as e:
        assert str(aq.CONFIG) in str(e)
aq.CONFIG.unlink()
print("config ok")

# the session command: the panel template, then claude with the session marked and only the quiz commands allowed
p = aq.session_prompt("q9")
assert f"{aq.CLI} run q9" in p and "in the background" in p and "Do not poll" in p and "Do not change any files" in p
cmd = aq.session_command({"panel_command": ["open-panel", "-N", "{name}", "{project}", "--"]}, "q9", "/p")
assert cmd[:5] == ["open-panel", "-N", "quiz-q9", "/p", "--"], cmd
assert cmd[5:7] == ["--model", aq.MODEL] and cmd[7] == "--settings" and json.loads(cmd[8]) == {"env": {aq.SESSION_ENV: "q9"}}
assert cmd[9:12] == ["--allowedTools", f"Bash({aq.CLI} run q9)", f"Bash({aq.CLI} report q9)"] and cmd[12:] == ["--", p], cmd
print("prompt ok")

# open_session runs the close command, then the panel command
fake = DATA / "scripts"
fake.mkdir()
calls = DATA / "calls.jsonl"
fail = DATA / "fail"
script = f"""import json, os, sys
open({str(calls)!r}, "a").write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] == "panel" and os.path.exists({str(fail)!r}):
    print("no display", file=sys.stderr); sys.exit(1)
print(sys.argv[1] + " done")
"""
(fake / "fake.py").write_text(script)
aq.CONFIG.write_text(json.dumps({"panel_command": [sys.executable, str(fake / "fake.py"), "panel", "{name}", "{project}", "--"],
                                 "close_panels_command": [sys.executable, str(fake / "fake.py"), "close", "{prefix}"]}))
notes = []
aq.notify = notes.append
aq.render = lambda: None
with aq.locked_state() as state:
    qid = aq.open_quiz(state, "s", project, None, None)
aq.open_session(qid)
close_args, panel_args = [json.loads(line) for line in calls.read_text().splitlines()]
assert close_args == ["close", aq.QUIZ_PANEL_PREFIX], close_args
assert panel_args[:4] == ["panel", f"quiz-{qid}", project, "--"] and panel_args[-1] == aq.session_prompt(qid), panel_args
with aq.locked_state() as state:
    assert qid in state["pending"]
# a failed panel cancels the quiz loudly, without penalty
fail.write_text("")
try:
    aq.open_session(qid); raise AssertionError("no error")
except RuntimeError as e:
    assert "no display" in str(e)
with aq.locked_state() as state:
    assert qid not in state["pending"]
assert [q["status"] for q in aq.quizzes() if q.get("quiz_id") == qid] == ["failed"] and notes and "failed and was cancelled" in notes[0]
# without a panel_command, the worker runs alone and the log says so
aq.CONFIG.unlink()
spawned = []
aq.spawn = lambda command, quiz_id: spawned.append((command, quiz_id))
with aq.locked_state() as state:
    qid2 = aq.open_quiz(state, "s", project, None, None)
aq.open_session(qid2)
assert spawned == [("worker", qid2)] and "no panel_command" in aq.EVENTS.read_text()
print("session ok")

# the hook stays quiet in a quiz session: it does not even record the session.
# The folder is opted out, so the hook records the session but never fires a quiz.
folder = str(DATA / "work")
with aq.locked_state() as state:
    state["opted_out"].append(folder)
event = json.dumps({"session_id": "quizsess", "cwd": folder, "transcript_path": None, "prompt": "hi"})
env = {**os.environ, "CLAUDE_CODE_ENTRYPOINT": "cli", aq.SESSION_ENV: "q123"}
hook = [sys.executable, str(ROOT / "archquiz.py"), "hook"]
out = subprocess.run(hook, input=event, capture_output=True, text=True, env=env)
assert out.returncode == 0 and out.stdout == "", out
assert "quizsess" not in json.loads(aq.STATE.read_text())["sessions"]
del env[aq.SESSION_ENV]
out = subprocess.run(hook, input=event, capture_output=True, text=True, env=env)
assert out.returncode == 0, out
assert "quizsess" in json.loads(aq.STATE.read_text())["sessions"]
print("hook ok")
