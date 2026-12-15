"""Essential concepts of a project, and what the user knows of each: the adaptive part of the architecture quiz.

Once per project (rebuilt after MAX_AGE_DAYS), Claude writes a concept map: a short overview and CONCEPT_MIN to
CONCEPT_MAX essential concepts, most fundamental first. Each quiz page shows the overview and PREVIEW_N concept
summaries to read; later quizzes test those concepts, so the test comes after a gap (spaced retrieval). A concept's
mastery is its mean score over its last MASTERY_WINDOW answers; weak concepts are asked more often.
Stdlib only, like archquiz.py.
"""
import hashlib
import json
import random
import re
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

CONCEPT_MIN, CONCEPT_MAX = 10, 20
MAX_AGE_DAYS = 30            # then the map is rebuilt, keeping the ids of concepts that still hold
OVERVIEW_SENTENCES = 7
SUMMARY_SENTENCES = 4
SENTENCE_WORDS = 25          # in the overview and summaries: long sentences made them dense
PREVIEW_N = 2                # concept summaries on each quiz page, tested in later quizzes
MAX_WAITING = 4              # previewed concepts not yet asked; at this many, pages show fewer new ones
MASTERY_WINDOW = 3
WEIGHT_FLOOR = 0.2           # pick weight 1 - mastery + floor: a mastered concept still comes, rarely
UNSEEN_WEIGHT = 0.7          # pick weight of a concept never asked and not waiting
SESSION_CHARS = 12000        # tail of the session conversation the question writer sees
SESSION_MIN_CHARS = 1500     # a shorter conversation holds too little: session questions ask about recent git work
STYLE = 3                    # maps written before the plain words rule are rebuilt
OVERVIEW_NAMES = 2           # code names or file paths in the overview
SUMMARY_NAMES = 1            # code names or file paths in a summary
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
FILE_PATH = re.compile(r"\b[\w.-]+/[\w./-]*\.\w+\b|\b(?![A-Z][a-z]+\.js\b)\w+\.(?:py|ts|tsx|js|json|ya?ml|toml|sql|md|sh)\b")  # not Next.js
CODE_SPAN = re.compile(r"`[^`]+`")
PLAIN_WORDS = """Everyday words: name a part by what it does ("the job that writes the summaries"), not by its file, function, table or setting. No acronyms or abbreviations that a new developer would not know (API, SQL, JSON, PDF and LLM are fine); spell out any other. No version numbers, no lists of libraries."""
SENTENCE_END = re.compile(r"[.!?](?=\s|$)")

SCHEMA = {"type": "object", "required": ["overview", "concepts"], "properties": {
    "overview": {"type": "string"},
    "concepts": {"type": "array", "items": {
        "type": "object", "required": ["id", "name", "area", "summary"], "additionalProperties": False, "properties": {
            "id": {"type": "string"}, "name": {"type": "string"}, "area": {"enum": ["big picture", "operating"]},
            "summary": {"type": "string"}}}}}}


def code_names(text: str) -> int:
    """Code spans and file paths in a text: the quiz's one count of code names."""
    return len(CODE_SPAN.findall(text)) + len(FILE_PATH.findall(CODE_SPAN.sub("", text)))


def sentences(text: str) -> int:
    """The one sentence count of the quiz: questions, answers, overviews and summaries."""
    return len(SENTENCE_END.findall(text.strip()))


def split_sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part]


def text_errors(where: str, text: str, max_sentences: int, max_names: int) -> list[str]:
    """The checks of one overview or summary, all at once, so one fix can address them all."""
    errors = []
    if sentences(text) > max_sentences:
        errors.append(f"{where} has {sentences(text)} sentences, at most {max_sentences}")
    long = [s.strip() for s in SENTENCE_END.split(text) if len(s.split()) > SENTENCE_WORDS]
    if long:
        errors.append(f"{where} has sentences over {SENTENCE_WORDS} words: " + " | ".join(long))
    if code_names(text) > max_names:
        errors.append(f"{where} names {code_names(text)} files, commands or tables, at most {max_names}")
    return errors


def prompt(project: str, old: dict | None) -> str:
    rewrite = " Rewrite every summary in the plain words of step 4." if old and old.get("style") != STYLE else ""
    keep = "" if old is None else f"""
5. An earlier map exists. Keep the id of each concept that still holds (update its summary if the code changed), drop
   concepts that no longer hold, and add missing ones.{rewrite}
{json.dumps(old["concepts"], indent=1)}"""
    return f"""You write the essential concept map of project {project}: what a developer who works on it every day must understand.
A quiz tool runs you in the background. Only read: change nothing.
1. Learn how the project works: CLAUDE.md, README, the top-level layout and the main code paths, at most 25 quick reads.
2. "overview": what the project does and how it is built, in at most {OVERVIEW_SENTENCES} sentences, for the developer to skim before a quiz.
   Name at most {OVERVIEW_NAMES} files, commands or tables in it.
3. "concepts": the {CONCEPT_MIN} to {CONCEPT_MAX} things the developer must understand, ordered from most fundamental to most specific. Two areas:
   - "big picture": the main components, how a request or a record flows through them, which part owns which job, the data model.
   - "operating": how to look into the running system (logs, database, traces), how to test, deploy and roll back.
   Leave out details that change often or matter in only one corner of the code. Each "summary" says how it works in at most {SUMMARY_SENTENCES} sentences, naming at most {SUMMARY_NAMES} file, command or table, where that helps to find the code. "name" is a short title in everyday words; "id" is short kebab case.
4. The developer reads the overview and the summaries right before a quiz, so write them to be understood at first sight. Sentences of at most {SENTENCE_WORDS} words, one idea each. {PLAIN_WORDS}{keep}
A sentence ends at ".", "!" or "?" before a space, so write no abbreviations such as "e.g." or "i.e.".
Plain text only; `backticks` become code."""


def check(spec: dict) -> dict:
    """Loud errors, so Claude can fix the map."""
    cs = spec.get("concepts") or []
    errors = []
    if not CONCEPT_MIN <= len(cs) <= CONCEPT_MAX:
        errors.append(f"need {CONCEPT_MIN} to {CONCEPT_MAX} concepts, got {len(cs)}")
    ids = [c["id"] for c in cs]
    if len(set(ids)) != len(ids) or not all(SLUG.fullmatch(i) for i in ids):
        errors.append(f"ids must be unique and kebab case: {ids}")
    errors += text_errors("the overview", spec["overview"], OVERVIEW_SENTENCES, OVERVIEW_NAMES)
    for c in cs:
        errors += text_errors(f'summary "{c["id"]}"', c["summary"], SUMMARY_SENTENCES, SUMMARY_NAMES)
    if errors:
        raise SystemExit("concepts: " + "; ".join(errors))
    return spec


class MapFile:
    """The stored concept map of one project."""

    def __init__(self, folder: Path, project: str):
        self.project = project
        self.path = folder / f"{Path(project).name}-{hashlib.sha1(project.encode()).hexdigest()[:8]}.json"

    def load(self) -> dict | None:
        return json.loads(self.path.read_text()) if self.path.exists() else None

    @staticmethod
    def fresh(stored: dict | None) -> bool:
        return (stored is not None and stored.get("style") == STYLE
                and time.time() - stored["built"] < MAX_AGE_DAYS * 86400)

    def save(self, spec: dict) -> dict:
        stored = {"project": self.project, "built": time.time(), "style": STYLE, **spec}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(stored, indent=1))
        tmp.replace(self.path)
        return stored


@dataclass
class Record:
    scores: list[float] = field(default_factory=list)
    asked_at: float | None = None
    previewed_at: float | None = None

    @property
    def mastery(self) -> float | None:
        return statistics.fmean(self.scores[-MASTERY_WINDOW:]) if self.scores else None

    @property
    def waiting(self) -> bool:
        """Shown to read, and not asked since: the next quizzes owe it a question."""
        return self.previewed_at is not None and (self.asked_at is None or self.asked_at < self.previewed_at)

    @property
    def unseen(self) -> bool:
        return self.previewed_at is None and not self.scores

    @property
    def weight(self) -> float:
        m = self.mastery
        return UNSEEN_WEIGHT if m is None else 1 - m + WEIGHT_FLOOR


class Knowledge:
    """What the user knows of each concept, from the done quizzes on one project (oldest first)."""

    def __init__(self, done: list[dict]):
        self.records: dict[str, Record] = {}
        for q in done:
            for cid in q.get("previewed", []):
                self.of(cid).previewed_at = q["finished"]
            for item in q["questions"]:
                if item.get("concept") and not item.get("skipped"):
                    r = self.of(item["concept"])
                    r.scores.append(item["score"])
                    r.asked_at = q["finished"]

    def of(self, cid: str) -> Record:
        return self.records.setdefault(cid, Record())

    def pick_core(self, concepts: list[dict], n: int, exclude: set[str], rng: random.Random) -> list[dict]:
        """Concepts shown earlier to read come first (oldest first); the rest by weighted chance, weak ones likelier."""
        pool = [c for c in concepts if c["id"] not in exclude]
        waiting = sorted((c for c in pool if self.of(c["id"]).waiting), key=lambda c: self.of(c["id"]).previewed_at)
        picks = waiting[:n]
        rest = [c for c in pool if c not in picks]
        while len(picks) < n and rest:
            c = rng.choices(rest, weights=[self.of(r["id"]).weight for r in rest])[0]
            picks.append(c)
            rest.remove(c)
        return picks

    def pick_previews(self, concepts: list[dict], asked_now: set[str], missed_below: float) -> list[dict]:
        """New concepts in map order (fundamental first) while few wait to be asked; else weak ones to read again.
        Fewer than PREVIEW_N when MAX_WAITING concepts already wait: quizzes with repeats ask fewer of them."""
        pool = [c for c in concepts if c["id"] not in asked_now and not self.of(c["id"]).waiting]
        unseen = [c for c in pool if self.of(c["id"]).unseen]
        weak = sorted((c for c in pool if self.of(c["id"]).mastery is not None and self.of(c["id"]).mastery < missed_below),
                      key=lambda c: self.of(c["id"]).mastery)
        n_waiting = sum(self.of(c["id"]).waiting for c in concepts if c["id"] not in asked_now)
        order = (unseen + weak if n_waiting < PREVIEW_N else weak + unseen) + pool
        picks = []
        for c in order:
            if c not in picks:
                picks.append(c)
        return picks[:max(0, min(PREVIEW_N, MAX_WAITING - n_waiting))]


def session_text(transcript: str | None) -> str:
    """The tail of a Claude Code session: the user's prompts and Claude's replies, without tool calls."""
    if not transcript:
        return ""
    parts = []
    with open(transcript) as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") not in ("user", "assistant") or e.get("isMeta") or e.get("isSidechain"):
                continue
            content = e["message"]["content"]
            text = content if isinstance(content, str) else "\n".join(
                b["text"] for b in content if b.get("type") == "text")
            if text.strip() and not text.lstrip().startswith("<"):  # task notifications, command echoes
                who = "Summary of the earlier conversation" if e.get("isCompactSummary") else (
                    "User" if e["type"] == "user" else "Claude")
                parts.append(f"{who}: {text.strip()}")
    return "\n\n".join(parts)[-SESSION_CHARS:]
