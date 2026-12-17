import json, os, random, sys, time
from pathlib import Path
from setup_env import ROOT, DATA  # noqa: E402  (first: test data folder)
import archquiz as aq, concepts as cc, quiz_page as qp

def C(i): return {"id": f"c{i}", "name": f"Concept {i}", "area": "big picture", "summary": f"Summary {i}. Two."}
cmap = [C(i) for i in range(12)]

# Knowledge: preview then asked
def quiz(t, previewed=(), items=()):
    return {"finished": t, "previewed": list(previewed), "questions": [
        {"concept": c, "score": s, "skipped": False} for c, s in items]}
k = cc.Knowledge([quiz(1, ["c0", "c1"]), quiz(2, ["c2", "c3"], [("c0", 0.0), ("c5", 1.0)])])
assert k.of("c0").mastery == 0.0 and not k.of("c0").waiting
assert k.of("c1").waiting and k.of("c2").waiting and k.of("c3").waiting
core = k.pick_core(cmap, 2, set(), random.Random(1))
assert [c["id"] for c in core] == ["c1", "c2"], core  # oldest preview first
# mastery 0 concept is weighted most among the rest
counts = {}
for seed in range(2000):
    c = k.pick_core(cmap, 1, {"c1", "c2", "c3"}, random.Random(seed))[0]["id"]
    counts[c] = counts.get(c, 0) + 1
assert counts["c0"] > counts["c4"] > counts["c5"], counts  # weak 1.2 > unseen 0.7 > mastered 0.2
# previews: 3 waiting (c1,c2,c3) minus asked now c1,c2 -> c3 waiting: 1 < PREVIEW_N -> unseen first, map order
pv = k.pick_previews(cmap, {"c1", "c2"}, aq.MISSED_BELOW)
assert [c["id"] for c in pv] == ["c4", "c6"], pv  # c5 asked (not unseen), c3 waiting
# with 2+ waiting: weak first
pv = k.pick_previews(cmap, set(), aq.MISSED_BELOW)
assert [c["id"] for c in pv] == ["c0"], pv  # 3 waiting: cap allows 1, weak first
# cap: 4 waiting -> no previews
k2 = cc.Knowledge([quiz(1, ["c0", "c1"]), quiz(2, ["c2", "c3"])])
assert k2.pick_previews(cmap, set(), 0.5) == []
k3 = cc.Knowledge([quiz(1, ["c0", "c1"]), quiz(2, ["c2"])])
assert len(k3.pick_previews(cmap, set(), 0.5)) == 1
# skipped items do not count
k4 = cc.Knowledge([{"finished": 1, "questions": [{"concept": "c0", "score": 0, "skipped": True}]}])
assert k4.of("c0").unseen
print("knowledge ok")

# concept map check
good = {"overview": "One. Two.", "concepts": cmap}
named = {"overview": "It runs `a.py` and `b.py` and `c.sql`.", "concepts": cmap}
try: cc.check(named); raise AssertionError("overview names")
except SystemExit as e: assert "overview names 3" in str(e), e
try: cc.check({"overview": "x.", "concepts": cmap[:11] + [{**C(11), "summary": "See `a.py` and lib/b.ts."}]}); raise AssertionError("summary names")
except SystemExit as e: assert "c11" in str(e), e
assert cc.check({"overview": "x.", "concepts": cmap[:11] + [{**C(11), "summary": "See `a.py`."}]})
assert "Rewrite every summary" in cc.prompt("/p", {"concepts": cmap}) and "Rewrite every summary" not in cc.prompt("/p", {"concepts": cmap, "style": cc.STYLE})
assert "API, SQL" in cc.prompt("/p", None)
assert cc.code_names("Built with Next.js and Node.js, it reads state.json, README.md and lib/db.ts.") == 3
# all errors in one message, so one fix can address them all
try: cc.check({"overview": "A. B. C. D. E. F. G. H. See `a` and `b` and `c`.", "concepts": cmap[:5]}); raise AssertionError("all")
except SystemExit as e: assert "need 10" in str(e) and "9 sentences" in str(e) and "names 3" in str(e), e
assert cc.check(good) is good
for bad, why in [({"overview": "x.", "concepts": cmap[:5]}, "need 10"),
                 ({"overview": "x.", "concepts": cmap + [C(0)]}, "unique"),
                 ({"overview": "A. B. C. D. E. F. G. H.", "concepts": cmap}, "overview has 8 sentences"),
                 ({"overview": "x.", "concepts": cmap[:11] + [{**C(11), "summary": "A. B. C. D. E."}]}, 'summary "c11" has 5 sentences'),
                 ({"overview": " ".join(["w"] * 26) + ". Short.", "concepts": cmap}, "over 25 words")]:
    try: cc.check(bad); raise AssertionError(why)
    except SystemExit as e: assert why in str(e), (why, e)
mf = cc.MapFile(Path(os.environ["ARCH_QUIZ_DIR"]) / "concepts", "/home/x/proj")
assert mf.load() is None and not mf.fresh(None)
st = mf.save(good); assert mf.fresh(mf.load()) and mf.load()["concepts"] == cmap
assert not mf.fresh({**st, "built": time.time() - 31 * 86400})
assert st["style"] == cc.STYLE and not mf.fresh({k: v for k, v in st.items() if k != "style"})  # old style maps are rebuilt
print("map ok")

# session text
tr = Path(os.environ["ARCH_QUIZ_DIR"]) / "t.jsonl"
tr.write_text("\n".join(json.dumps(e) for e in [
    {"type": "user", "message": {"content": "fix the cache bug"}},
    {"type": "user", "isMeta": True, "message": {"content": "meta"}},
    {"type": "user", "message": {"content": "<task-notification>x</task-notification>"}},
    {"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "t"}, {"type": "text", "text": "Fixed it in cache.py."},
                                                    {"type": "tool_use", "name": "Bash", "input": {}}]}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "content": "out"}]}},
    {"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "side"}]}},
]) + "\nnot json\n")
assert cc.session_text(str(tr)) == "User: fix the cache bug\n\nClaude: Fixed it in cache.py.", cc.session_text(str(tr))
assert cc.session_text(None) == ""
print("session ok")

# plan + validate
plan = aq.Plan(aq.quiz_kinds(0), [], cmap[:3], 1, "convo " * 400, "Overview.", cmap[2:4], {c["id"]: c["name"] for c in cmap}, 2)
def Q(focus, mc, **kw):
    q = {"question": "Context. Q?", "rephrase": "Put another way, what?", "terms": [{"term": "Context", "meaning": "The part of the system the question is about."}], "answer": "A.", "focus": focus, **kw}
    if mc: q.update(choices=["a", "b", "c", "d"], correct="B")
    return q
ok = {"questions": [Q("core", True, concept="c0"), Q("session", True), Q("core", False, concept="c1"), Q("core", False, concept="c2")]}
assert aq.validate_key(ok, plan) == ok["questions"]
off_project = {"questions": [Q("core", True, concept="c0"), Q("recent", True), Q("core", False, concept="c1"), Q("core", False, concept="c2")]}
assert aq.validate_key(off_project, plan)  # a conversation not about the project falls back to recent work
def fails(spec, plan, why):
    try: aq.validate_key(spec, plan); raise AssertionError(why)
    except SystemExit as e: assert why in str(e), (why, str(e))
fails({"questions": [Q("core", True, concept="c0"), Q("recent", True), Q("core", False, concept="c1"), Q("session", False)]}, plan, "focus")
fails({"questions": [Q("core", True, concept="c0"), Q("session", True), Q("core", False, concept="c1"), Q("core", False, concept="c9")]}, plan, "must test")
fails({"questions": [Q("core", True, concept="c0"), Q("session", True), Q("core", False, concept="c1", answer="Links. Not skipped."), Q("core", False, concept="c2")]}, plan, "asks for 1 thing")
fails({"questions": [Q("core", True, concept="c0"), Q("session", True, concept="c3"), Q("core", False, concept="c1"), Q("core", False, concept="c2")]}, plan, "core\" questions only")
rplan = aq.Plan(aq.quiz_kinds(2), [{"id": f"q/{i}", "concept": c, "question": "Old?", "correct": "x", "explanation": "e", "user_answer": "y", "choices": None} for i, c in ((1, "c7"), (2, None))], cmap[:2], 1, "", "O.", [], {}, 7)
assert rplan.work_foci == {"recent"} and len(rplan.kinds) == 5
rok = {"questions": [Q("repeat", True, repeat_of="q/1"), Q("core", True, concept="c0"), Q("core", False, concept="c1"), Q("recent", False), Q("repeat", False, repeat_of="q/2")]}
assert aq.validate_key(rok, rplan)
fails({"questions": [Q("repeat", True, repeat_of="q/1"), Q("core", True, concept="c0"), Q("core", False, concept="c1"), Q("session", False), Q("repeat", False, repeat_of="q/2")]}, rplan, "focus")
fails({"questions": [Q("repeat", True), Q("core", True, concept="c0"), Q("core", False, concept="c1"), Q("recent", False), Q("repeat", False, repeat_of="q/2")]}, rplan, "repeat_of")
print("validate ok")

# prompt renders, includes concepts, conversation and overview
pr = aq.question_prompt("id", "/home/x/proj", plan)
assert "c0" in pr and "Summary 1" in pr and "<conversation>" in pr and "Overview." in pr and '"session"' in pr
pr2 = aq.question_prompt("id", "/home/x/proj", rplan)
assert "<conversation>" not in pr2 and "git log --since=14.days" in pr2 and "repeat_of" in pr2
assert "Never ask for a name" in pr and "API, SQL" in pr
assert f"level 2 of {aq.MAX_LEVEL}" in pr and "> 2. " in pr and f"level 7 of {aq.MAX_LEVEL}" in pr2 and "> 7. " in pr2 and "Then 1 short sentence that asks about 1 thing" in pr
print("prompt ok")

# page
html = qp.build("id", "proj", ok["questions"], aq.RUBRIC, aq.EVERY, aq.LATER, start_dir="/x", intro=plan.intro(), level_line=f"Quiz level 2 of {aq.MAX_LEVEL}. {aq.level_rule()}")
assert f"Quiz level 2 of {aq.MAX_LEVEL}" in html and "Claude rates it" not in html
assert "proj in brief." in html and "Concept 2" in html and "Fundamentals: Concept 0" in html and "From this session" in html
old = qp.build("id", "proj", [{**Q(None, True, repeat_of="a/1")} | {"focus": None, "difficulty": 3}], aq.RUBRIC, aq.EVERY, aq.LATER)
assert "Asked again" in old and "in brief" not in old and "Claude rates it 3" in old and "Claude's ratings" in old
Path(os.environ["ARCH_QUIZ_DIR"], "page.html").write_text(html)
print("page ok")

# level rule: mean of the last 2 leveled quizzes; within 75 to 85 stays, else 1 step, clamped 1 to 10
L = lambda *scores: [{"score_pct": x, "level": 1} for x in scores]
assert aq.next_level(2, L(23)) == 1 and aq.next_level(2, L(90, 100)) == 3
assert aq.next_level(4, L(60, 80)) == 4 and aq.next_level(4, L(65)) == 4 and aq.next_level(4, L(75.0)) == 4
assert aq.next_level(4, L(64.9)) == 3 and aq.next_level(4, L(75.1)) == 4 + 1
assert aq.next_level(4, L(0, 0, 100, 100)) == 5  # only the last 2 count
assert aq.next_level(1, L(0)) == 1 and aq.next_level(aq.MAX_LEVEL, L(100)) == aq.MAX_LEVEL
assert aq.next_level(3, [{"score_pct": 10}]) == 3  # quizzes before levels do not count
assert aq.next_level(3, [{"score_pct": 10}, {"score_pct": 100, "level": 3}]) == 4
print("level ok")

# plain style checks
def style(q):
    try: aq.check_style([q]); return ""
    except SystemExit as e: return str(e)
plain = {"question": "Each upload gets a short summary. Which part writes the report summaries?", "answer": "The summary job, after each upload.",
         "choices": ["The summary job", "The upload page", "The database", "The chat"]}
assert style(plain) == ""
C = "Each upload gets a short summary. "
assert "16 words" in style({**plain, "question": C + " ".join(["word"] * 16) + "?"})
assert style({**plain, "question": C + " ".join(["word"] * 15) + "?"}) == ""
assert "context sentence has 21 words" in style({**plain, "question": " ".join(["w"] * 21) + ". What runs?"})
assert "code names" in style({**plain, "question": C + "What do `getSession()` and `proxy.ts` check?"})
assert "code names" in style({**plain, "question": "The handler lives in `route.ts`. What does `proxy.ts` check?"})
assert "code names" in style({**plain, "question": C + "What does app/api/export/route.ts send to proxy.ts?"})
assert style({**plain, "question": C + "What does `proxy.ts` check first?"}) == ""
assert "ticket" in style({**plain, "question": C + "What did PR #250 change?"})
assert "ticket" in style({**plain, "question": C + "What did EVA-339 change?"})
assert "ticket" in style({**plain, "question": C + "What did commit 5dcb87f change?"})
assert style({**plain, "question": "Text is stored as UTF-8 since 2024. Why?"}) == ""
assert "1 context sentence" in style({**plain, "question": "What does the job write?"})
assert "1 context sentence" in style({**plain, "question": "What runs? Why?"})
assert "1 context sentence" in style({**plain, "question": "The job runs. It writes files. What are they?"})
assert "1 context sentence" in style({**plain, "question": "The job runs each night. It writes a file."})
assert "second ask" in style({**plain, "question": C + "What does the job write, and why?"})
assert "second ask" in style({**plain, "question": C + "Where do chats go and how are they scored?"})
assert style({**plain, "question": "Search and chat both need reports and how they were tagged. Where do they read reports from?"}) == ""
assert "option B has 11 words" in style({**plain, "choices": ["a", " ".join(["w"] * 11), "c", "d"]})
assert "answer has 31 words" in style({**plain, "answer": " ".join(["w"] * 31)})
assert "asks for a count (How many)" in style({**plain, "question": "The app stores excerpts per report. How many does a report have?"})
assert "asks for a count" not in style(plain)
print("style ok")

# second wording and term meanings
def wording(q):
    try: aq.check_wording([q]); return ""
    except SystemExit as e: return str(e)
clear = {"question": "Each API route checks the session itself. What does a signed-out visitor get from `proxy.ts`?",
         "rephrase": "Someone not logged in opens a data address. What comes back?", "choices": ["a", "b", "c", "d"],
         "terms": [{"term": "API route", "meaning": "A web address that gives data to code, not a page for a person."},
                   {"term": "session", "meaning": "The record that says who is signed in."},
                   {"term": "proxy.ts", "meaning": "The file that sends signed-out page visits to the login page."}]}
assert wording(clear) == "", wording(clear)
assert "needs \"rephrase\"" in wording({**clear, "rephrase": ""})
assert "repeats the question" in wording({**clear, "rephrase": "What does a signed-out visitor get from `proxy.ts`?"})
assert "at most 2 sentences" in wording({**clear, "rephrase": "One. Two. Three?"})
assert "at most 2 sentences" in wording({**clear, "rephrase": "No question here."})
assert "26 words" in wording({**clear, "rephrase": " ".join(["w"] * 25) + " w?"})
assert "second ask" in wording({**clear, "rephrase": "What comes back, and why?"})
assert "needs a term with a meaning for: API" in wording({**clear, "terms": clear["terms"][1:]})
assert "needs a term with a meaning for: proxy.ts" in wording({**clear, "terms": clear["terms"][:2]})
assert "not in the question" in wording({**clear, "terms": clear["terms"] + [{"term": "cookie", "meaning": "A small saved file."}]})
assert "without backticks" in wording({**clear, "terms": clear["terms"] + [{"term": "`proxy.ts`", "meaning": "A file."}]})
assert "must be 1 sentence" in wording({**clear, "terms": clear["terms"][:2] + [{"term": "proxy.ts", "meaning": "A file. It redirects."}]})
assert "needs \"terms\"" in wording({k: v for k, v in clear.items() if k != "terms"})
assert wording({**clear, "choices": ["The APIs", "b", "c", "d"]}) == ""  # a plural acronym needs the singular term
long = {**clear, "choices": ["a b c d e f g h i j"] * 4}  # 15 + 11 + 40 words shown
assert "has 3 terms for 66 words; give at least 6" in wording(long), wording(long)
bug = {**clear, "correct": "B", "choices": ["Nothing at all", "The steps that worked", "c", "d"]}
why = "The pipeline writes a report in one step on purpose, so a report is never half written."
assert wording({**bug, "not_a_bug": why}) == ""
assert "must be a paragraph" in wording({**bug, "not_a_bug": " "})
assert "gives the answer away" in wording({**bug, "not_a_bug": why + " The steps that worked are kept."})
assert "more than 4 sentences" in wording({**bug, "not_a_bug": "One. Two. Three. Four. Five."})
assert "81 words" in wording({**bug, "not_a_bug": " ".join(["w"] * 81)})
free_bug = {k: v for k, v in bug.items() if k not in ("choices", "correct")} | {"answer": "Excerpt tags."}
assert "gives the answer away" in wording({**free_bug, "not_a_bug": "It refuses, so excerpt tags stay."})
assert "it needs \"not_a_bug\"" in wording({**bug, "old_bug": True})
assert wording({**bug, "old_bug": True, "not_a_bug": why}) == ""
assert "must be true" in wording({**bug, "old_bug": "yes", "not_a_bug": why})
print("wording ok")

# page: second wording and tooltips
row = qp.mc_row(1, {**clear, "correct": "A", "answer": "Each API route checks it."}, {}, {}, {})
assert "In other words: Someone not logged in" in row
assert row.count('class="aq-term"') == 4, row  # question 3 (API route, session, proxy.ts in code), answer 1
assert '<code><span class="aq-term" tabindex="0" data-tip="The file that sends' in row
assert 'data-tip="A web address that gives data to code, not a page for a person."' in row
bug_row = qp.mc_row(1, {**clear, "correct": "A", "answer": "A.", "not_a_bug": "On purpose: <never half written>."}, {}, {}, {})
assert '<p class="hc-muted aq-bug"><span class="aq-term" tabindex="0" data-tip="On purpose: &lt;never half written&gt;.">Why is this not a bug?</span></p>' in bug_row, bug_row
assert "aq-bug" not in row
old_row = qp.mc_row(1, {**clear, "correct": "A", "answer": "A.", "old_bug": True, "not_a_bug": "Fixed: one span now."}, {}, {}, {})
assert f'<p><b>1.</b> <b class="aq-old">{qp.OLD_BUG}</b> Each <span' in old_row, old_row
assert "aq-old" not in row and "aq-old" not in bug_row
old_key = qp.mc_row(1, {"question": "Context. Q?", "choices": list("abcd"), "correct": "A", "answer": "A."}, {}, {}, {})
assert "In other words" not in old_key and "aq-term" not in old_key  # keys from before the change still build
assert qp.rich("a <b> & session", [{"term": "session", "meaning": 'says "who" & <when>'}]).endswith(
    '<span class="aq-term" tabindex="0" data-tip="says &quot;who&quot; &amp; &lt;when&gt;">session</span>')
print("page ok")

# ask_checked: 2 fixes, then the error goes up
outs = iter([{"n": 1}, {"n": 2}, {"n": 3}])
seen = []
aq.ask_claude = lambda prompt, schema, cwd, tools: (seen.append(prompt), next(outs))[1]
def need3(spec):
    if spec["n"] < 3: sys.exit(f"n is {spec['n']}")
    return spec
assert aq.ask_checked("t", "P", {}, "/", [], need3) == {"n": 3} and len(seen) == 3 and "n is 2" in seen[2]
outs = iter([{"n": 0}, {"n": 1}, {"n": 2}, {"n": 3}])
try: aq.ask_checked("t", "P", {}, "/", [], need3); raise AssertionError("no error")
except SystemExit as e: assert "n is 2" in str(e)
print("retries ok")
