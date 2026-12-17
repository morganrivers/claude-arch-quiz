"""Later keeps the quiz: the next quiz due in its project is the same quiz, with no new questions written."""
import json, os, time
from setup_env import ROOT, DATA  # noqa: E402  (first: test data folder)
import archquiz as aq

proj, other = str(ROOT), str(DATA)
aq.render = lambda: None
aq.close_window = lambda: None
def no_claude(*a, **k): raise AssertionError("a kept quiz must not ask Claude for questions")
aq.ask_claude = no_claude
key = [{"question": "Context. Q?", "answer": "A.", "focus": "recent"}]

def open_in(project, start_dir="/start"):
    with aq.locked_state() as st:
        return aq.open_quiz(st, "s1", project, start_dir, "/old/transcript.jsonl")

def written(qid, age_days=0.0):
    aq.PAGES.mkdir(parents=True, exist_ok=True)
    aq.key_path(qid).write_text(json.dumps({"questions": key, "intro": {"overview": "", "previews": [], "names": {}}}))
    t = time.time() - age_days * 86400
    os.utime(aq.key_path(qid), (t, t))

def state():
    with aq.locked_state() as st:
        return json.loads(json.dumps(st))

assert aq.LATER_MIN == aq.EVERY_MIN, "the user: Later puts the quiz off by one normal gap"
# a deferred quiz with written questions is kept; the clock waits a normal gap
q1 = open_in(proj)
with aq.locked_state() as st:
    st["pending"][q1].update(previewed=["c1"], repeats=[])
written(q1)
assert "it comes back after" in aq.defer_quiz(q1)
st = state()
assert list(st["kept"]) == [q1] and st["gap_min"] == aq.EVERY_MIN and not st["pending"]
# another project gets its own quiz; the kept one stays
q_other = open_in(other)
assert q_other not in st["kept"] and q1 in state()["kept"] and "kept_from" not in state()["pending"][q_other]
with aq.locked_state() as st:
    del st["pending"][q_other]
# the next quiz in the project is the kept quiz: a new id, the same questions, the new session's start folder
q2 = open_in(proj, "/new/start")
p2 = state()["pending"][q2]
assert q2 != q1 and p2["kept_from"] == q1 and not state()["kept"], p2
assert p2["start_dir"] == "/new/start" and p2["transcript"] == "/old/transcript.jsonl" and p2["previewed"] == ["c1"]
assert aq.load_key(q2) == key and abs(aq.key_path(q2).stat().st_mtime - aq.key_path(q1).stat().st_mtime) < 1
# the worker shows the stored questions without Claude; Later keeps it again
pages = []
aq.show_window = lambda fragment, title, wait: pages.append(fragment.read_text()) or {"input": {"values": {"later": "yes"}}}
aq.run_quiz(q2)
assert "Context. Q?" in pages[0] and list(state()["kept"]) == [q2] and not state()["pending"]
# the worker stamps the window times on the record; the kept quiz drops them, so its next showing gets its own
rec = next(q for q in aq.quizzes() if q["quiz_id"] == q2)
assert rec["window_opened"] <= rec["window_closed"] and not set(aq.SHOWING_FIELDS) & set(state()["kept"][q2]), rec
# a quiz deferred before its questions were written, or after its answers were sent, is not kept
q3 = open_in(proj)
assert state()["pending"][q3]["kept_from"] == q2
aq.answers_path(q3).write_text("{}")
assert "a new quiz comes" in aq.defer_quiz(q3) and not state()["kept"]
q4 = open_in(proj)
assert "kept_from" not in state()["pending"][q4] and "a new quiz comes" in aq.defer_quiz(q4)
# a pause keeps the open quiz
q5 = open_in(proj)
written(q5)
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    aq.pause(1)
assert list(state()["kept"]) == [q5]
with aq.locked_state() as st:
    del st["paused_until"]
# questions over KEEP_DAYS old are dropped, loudly; the project gets a new quiz
written(q5, age_days=aq.KEEP_DAYS + 1)
q6 = open_in(proj)
assert "kept_from" not in state()["pending"][q6] and not state()["kept"]
assert f"{q5}: dropped from the kept quizzes: its questions are over {aq.KEEP_DAYS} days old" in (aq.DATA / "events.log").read_text()
# 1 kept quiz per project: a newer deferral replaces the older
with aq.locked_state() as st:
    st["pending"][q6]["repeats"] = []
written(q6)
q7 = open_in(proj)  # opened by hand while q6 is open, so it is new
written(q7)
aq.defer_quiz(q6)
aq.defer_quiz(q7)
assert list(state()["kept"]) == [q7]
print("keep ok")
