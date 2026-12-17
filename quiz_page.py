"""htmlcarbon page of one architecture quiz, built from the same JSON as its answer key.

The page shows in its own window (`archquiz worker`). The answers sit in the page, hidden. "Show answers" shows
each answer to the right of its question at once and locks the inputs; "Send for grading" then sends them, and the
window closes. The worker grades them and opens the results page: the same page with `result`.
Stdlib only: archquiz.py imports it on the `page` command.
"""
import html
import json
import re

LETTERS = "ABCD"
CODE = re.compile(r"`([^`]+)`")
OLD_BUG = "This is about an old bug."  # shown in bold before a question about a bug the code has fixed
TAG = re.compile(r"(<[^>]+>)")

STYLE = """<style>
.aq-fires { font-size: 1.15em; }
/* One column until the answers show: hidden answers must not keep half of each row empty. */
.aq-row { display: grid; grid-template-columns: 1fr; gap: 1rem; margin: 1.2em 0; align-items: start; }
.aq-done .aq-row { grid-template-columns: 1fr 1fr; }
.aq-row label, .aq-rubric label { font-weight: normal; margin: 0.25em 0; }
.aq-a { display: none; }
.aq-done .aq-a { display: block; }
.aq-done .aq-show, .aq-send { display: none; }
.aq-done .aq-later { display: none; }  /* Later keeps the quiz to ask again: not once its answers were shown */
.aq-done .aq-send { display: block; }
.aq[data-done] .aq-send { display: none; }
.aq-show, .aq-send { width: 100%; font-size: 1.3em; padding: 10px; font-weight: bold; margin-top: 1em; }
.aq-later { width: 100%; font-size: 1.6em; padding: 14px; font-weight: bold; }
.aq-never { width: 100%; margin-top: 0.5em; }
.aq-rubric { font-size: 0.85em; }
.aq-focus { font-size: 0.85em; }
.aq-again { margin-top: -0.4em; }
/* Term meanings show on mouse over, or on keyboard focus, in 1 box the script keeps inside the window. */
.aq-term { border-bottom: 1px dotted currentColor; cursor: help; }
.aq-tip { position: fixed; z-index: 10; display: none; pointer-events: none; max-width: min(24em, calc(100vw - 16px));
  padding: 6px 9px; border-radius: 4px; background: #262626; color: #f0f0f0;
  font-size: 0.9rem; font-weight: normal; line-height: 1.35; white-space: normal; box-shadow: 0 2px 8px rgba(0,0,0,0.4); }
.aq-tip.aq-wide { max-width: min(32em, calc(100vw - 16px)); }
.aq-bug { font-size: 0.85em; }
.aq-previews { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
</style>"""

# Runs before hc.js loads; it only listens for hc.js's "hc-send" event and reads the DOM.
SCRIPT = """<script>
(() => {
  const root = document.querySelector(".aq");
  const stored = `archquiz:${root.dataset.quiz}`;
  const reveal = () => {
    root.querySelectorAll(".aq-row[data-correct]").forEach((row) => {
      const given = row.querySelector("input:checked")?.value;
      const right = given === row.dataset.correct;
      const verdict = row.querySelector(".aq-verdict");
      // A blank question is skipped, not wrong (archquiz.is_skipped): it gets no warning colour.
      verdict.textContent = right ? "Right." : given ? `Wrong (you: ${given}). Correct: ${row.dataset.correct}.`
                                                     : `Skipped. Correct: ${row.dataset.correct}.`;
      if (right || given) row.querySelector(".aq-a").classList.add(right ? "hc-ok" : "hc-warn");
    });
    // Locks the answers; the difficulty rating stays open, as the user rates after seeing the answers.
    root.querySelectorAll("input:not([name=difficulty]), textarea").forEach((el) => (el.disabled = true));
    root.classList.add("aq-done");
    localStorage.setItem(stored, "1");
  };
  // A tooltip under the term, moved left or above when the window edge would cut it.
  const tip = Object.assign(document.createElement("div"), { className: "aq-tip" });
  tip.setAttribute("role", "tooltip");
  document.body.append(tip);
  const MARGIN = 8;
  const showTip = (term) => {
    tip.textContent = term.dataset.tip;
    tip.classList.toggle("aq-wide", !!term.closest(".aq-bug"));
    Object.assign(tip.style, { left: "0px", top: "0px", display: "block" });  // measured at full width
    const r = term.getBoundingClientRect();
    const below = r.bottom + 4 + tip.offsetHeight + MARGIN <= innerHeight;
    tip.style.left = `${Math.max(MARGIN, Math.min(r.left, innerWidth - tip.offsetWidth - MARGIN))}px`;
    tip.style.top = `${below ? r.bottom + 4 : Math.max(MARGIN, r.top - 4 - tip.offsetHeight)}px`;
  };
  const hideTip = () => (tip.style.display = "none");
  root.querySelectorAll(".aq-term").forEach((term) => {
    term.addEventListener("mouseenter", () => showTip(term));
    term.addEventListener("focus", () => showTip(term));
    term.addEventListener("mouseleave", hideTip);
    term.addEventListener("blur", hideTip);
  });
  addEventListener("scroll", hideTip, true);  // a fixed box would stay put while its term scrolls away
  const skips = new Set(["later", "never here"]);  // sends that leave the quiz unanswered
  document.addEventListener("hc-send", (e) => !skips.has(e.detail.text) && reveal());
  root.querySelector(".aq-show")?.addEventListener("click", reveal);
  if (root.dataset.done || localStorage.getItem(stored)) reveal();
})();
</script>"""


def tooltip(shown: str, tip: str) -> str:
    """`shown` (already escaped) with `tip` on mouse over or keyboard focus."""
    return f'<span class="aq-term" tabindex="0" data-tip="{html.escape(tip)}">{shown}</span>'


def rich(text: str, terms: list[dict] | None = None) -> str:
    """Escaped text with `code` spans, and a mouse over meaning on each of `terms` (archquiz.term_errors)."""
    markup = CODE.sub(r"<code>\1</code>", html.escape(text))
    if not terms:
        return markup
    meaning = {html.escape(t["term"]).lower(): t["meaning"] for t in terms}
    found = re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in sorted(meaning, key=len, reverse=True)) + r")(?!\w)",
                       re.IGNORECASE)
    tip = lambda m: tooltip(m.group(), meaning[m.group().lower()])
    # one pass over the text between tags, so a meaning or a tag name is never matched
    return "".join(part if TAG.fullmatch(part) else found.sub(tip, part) for part in TAG.split(markup))


def asked(n: int, q: dict) -> str:
    """The question, marked if it is about an old bug, its second wording (older keys have none) and, if it looks like a bug, why it is not one."""
    terms = q.get("terms")
    again = (f'<p class="hc-muted aq-again">In other words: {rich(q["rephrase"], terms)}</p>\n'
             if q.get("rephrase") else "")
    bug = (f'<p class="hc-muted aq-bug">{tooltip("Why is this not a bug?", q["not_a_bug"])}</p>\n'
           if q.get("not_a_bug") else "")
    old = f'<b class="aq-old">{OLD_BUG}</b> ' if q.get("old_bug") else ""
    return f'<p><b>{n}.</b> {old}{rich(q["question"], terms)}</p>\n{again}{bug}'


def checked(on: bool) -> str:
    return " checked" if on else ""


def rating(q: dict, rubric: dict) -> str:
    """Claude's rating of one question; quizzes since levels have one level for the whole quiz instead."""
    if "difficulty" not in q:
        return ""
    level = q["difficulty"]
    return f'<p class="hc-muted">Claude rates it {level}, {html.escape(rubric[level].split(":")[0])}.</p>'


FOCUS = {"core": "Fundamentals", "session": "From this session", "recent": "Recent work",
         "repeat": "Asked again: you missed it before"}


def focus_label(q: dict, names: dict) -> str:
    """What the question tests; keys written before focus existed have only "repeat_of"."""
    focus = q.get("focus") or ("repeat" if q.get("repeat_of") else None)
    if not focus:
        return ""
    text = FOCUS[focus] + (f": {names.get(q['concept'], q['concept'])}" if q.get("concept") else "")
    return f'<p class="hc-muted aq-focus">{html.escape(text)}</p>'


def intro_block(intro: dict | None, project: str) -> str:
    """The overview, then the concepts to read now that later quizzes test."""
    if not intro:
        return ""
    cards = "\n".join(f'<div class="hc-card"><b>{html.escape(c["name"])}</b><p>{rich(c["summary"])}</p></div>'
                       for c in intro["previews"])
    previews = (f'<p><b>Read now:</b> later quizzes test these, not this one.</p>\n<div class="aq-previews">\n{cards}\n</div>\n'
                if cards else "")
    return f'<div class="aq-intro">\n<p><b>{html.escape(project)} in brief.</b> {rich(intro["overview"])}</p>\n{previews}</div>'


def mc_row(n: int, q: dict, given: dict, rubric: dict, names: dict) -> str:
    choices = "\n".join(f'<label><input type="radio" name="q{n}" value="{letter}"{checked(given.get(f"q{n}") == letter)}>'
                        f' {letter}. {rich(choice, q.get("terms"))}</label>' for letter, choice in zip(LETTERS, q["choices"]))
    return (f'<div class="aq-row" data-correct="{q["correct"]}">\n<div>{focus_label(q, names)}{asked(n, q)}'
            f'{choices}\n</div>\n<div class="aq-a"><b class="aq-verdict"></b> {rich(q["answer"], q.get("terms"))}{rating(q, rubric)}</div>\n</div>')


def free_row(n: int, q: dict, given: dict, rubric: dict, names: dict, note: str = "") -> str:
    """`note`: the grader's 1 sentence on the user's answer, on the results page."""
    graded = f'<p><b>Grading:</b> {rich(note)}</p>' if note else ""
    return (f'<div class="aq-row">\n<div>{focus_label(q, names)}{asked(n, q)}'
            f'<textarea name="q{n}" rows="2">{html.escape(given.get(f"q{n}") or "")}</textarea>\n</div>\n'
            f'<div class="aq-a hc-card"><b>Model answer.</b> {rich(q["answer"], q.get("terms"))}{graded}{rating(q, rubric)}</div>\n</div>')


def never_here(start_dir: str | None) -> str:
    """The opt out button, for a session whose start folder is known."""
    if not start_dir:
        return ""
    return (f'<button class="aq-never" data-hc-set="never_here=yes" data-hc-send="never here">'
            f'Never quiz sessions started in {html.escape(start_dir)}</button>\n')


SUBMIT = """<button class="aq-show" type="button">Show answers</button>
<button class="aq-send" data-hc-send="quiz submitted">Send for grading</button>
<p class="hc-muted">Show answers locks your answers and shows the correct ones here. Send for grading then closes this window; the results open in a new one in about 1 minute. A question left blank counts as skipped, not wrong.</p>"""


def build(quiz_id: str, project: str, questions: list[dict], rubric: dict, every: str, later: str,
          given: dict | None = None, start_dir: str | None = None,
          result: tuple[str, str, list[str]] | None = None, intro: dict | None = None, level_line: str | None = None) -> str:
    """The quiz page; with `given` (the user's values), a finished quiz with its answers shown; with `result`
    (score line, misconceptions paragraph, the grader's note per question), the graded quiz. `intro` (overview,
    previews, names; archquiz.Plan.intro) opens the page. `level_line` states the quiz's level and how it moves
    (archquiz.level_rule); quizzes from before levels carry Claude's rating per question instead."""
    g = given or {}
    names = (intro or {}).get("names", {})
    notes = result[2] if result else [""] * len(questions)
    rows = [mc_row(n, q, g, rubric, names) if "choices" in q
            else free_row(n, q, g, rubric, names, notes[n - 1] if g.get(f"q{n}") else "")
            for n, q in enumerate(questions, 1)]
    if level_line is None:
        levels_given = [q["difficulty"] for q in questions]
        claude = f"<b>Claude's ratings:</b> {', '.join(map(str, levels_given))} (mean {sum(levels_given) / len(levels_given):.1f})."
    else:
        claude = html.escape(level_line)
    levels = "\n".join(f'<label><input type="radio" name="difficulty" value="{k}"{checked(str(g.get("difficulty")) == str(k))}>'
                       f' {k}: {html.escape(v)}</label>' for k, v in rubric.items())
    graded = (f'<div class="hc-answer"><b>Recorded: {html.escape(result[0])}</b><p>{rich(result[1])}</p>'
              f'<p class="hc-muted">Ctrl+Q closes this window.</p></div>') if result else ""
    head = (f'<div class="hc-ok aq-fires"><b>Finished architecture quiz {html.escape(quiz_id)}</b> on {html.escape(project)}.</div>\n{graded}'
            if given else
            f'<div class="hc-warn aq-fires"><b>Your automatic architecture quiz fired.</b> It comes {every}, in any session.\n'
            f'Claude goes on with your work meanwhile. Quiz on {html.escape(project)}.</div>\n'
            f'<button class="aq-later" data-hc-set="later=yes" data-hc-send="later">Later</button>\n'
            f'<p class="hc-muted">Later, or closing this window without sending, brings the quiz back after {later}. '
            f'Mod+Shift+Space switches this window between floating and tiled; '
            f'later quizzes open the same way.</p>\n'
            + never_here(start_dir))
    return f"""{STYLE}
<div class="aq" data-quiz="{html.escape(quiz_id)}"{' data-done="1"' if given else ""}>
{head}
{intro_block(intro, project)}
{chr(10).join(rows)}
<p><b>How difficult was this quiz?</b></p>
<div class="aq-row"><div class="aq-rubric">
{levels}
</div>
<div class="aq-a hc-card">{claude}</div></div>
{'' if given else SUBMIT}
</div>
{SCRIPT}"""


if __name__ == "__main__":  # quick look: python quiz_page.py < spec.json > page.html
    import sys
    print(build("test", "project", json.load(sys.stdin)["questions"], {1: "Easy"}, "after every 30 minutes of active work", "30 minutes of active work"))
