"""Progress page for archquiz: score over time, difficulty ratings, per project table and recent quizzes.

Self contained HTML (plotly inlined) so the startup tab works offline; dark only, like the other startup tabs.
"""
import html
import statistics
from datetime import datetime

import plotly.graph_objects as go
from plotly.subplots import make_subplots

SURFACE, TEXT, TEXT_2, GRID = "#191919", "#efefef", "#9c9c9c", "#333333"
SERIES_1, SERIES_2 = "#338ced", "#e76624"  # validated as a pair on the dark surface (dataviz validator)


def when(ts: float) -> datetime:
    return datetime.fromtimestamp(ts)


def project_name(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1]


def figure(done: list[dict], skipped: list[dict], rolling: int, max_level: int) -> go.Figure:
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.62, 0.38],
                        subplot_titles=("Score per quiz (%)", f"Difficulty: ratings 1 to 5, quiz level 1 to {max_level}"))
    x = [when(q["finished"]) for q in done]
    scores = [q["score_pct"] for q in done]
    hover = [f"{project_name(q['project'])}<br>{s:.0f}%" for q, s in zip(done, scores)]
    fig.add_scatter(x=x, y=scores, mode="markers", name="Quiz score", marker=dict(size=9, color=SERIES_1, opacity=0.55),
                    hovertext=hover, hoverinfo="text+x", row=1, col=1)
    mean = [statistics.fmean(scores[max(0, i - rolling + 1):i + 1]) for i in range(len(scores))]
    fig.add_scatter(x=x, y=mean, mode="lines", name=f"Mean of last {rolling}", line=dict(width=2, color=SERIES_1),
                    hovertemplate="%{y:.0f}%<extra>mean</extra>", row=1, col=1)
    if skipped:
        fig.add_scatter(x=[when(q["finished"]) for q in skipped], y=[0] * len(skipped), mode="markers",
                        name="Deferred or abandoned", marker=dict(size=10, symbol="x-thin", line=dict(width=2, color=TEXT_2)),
                        hovertext=[f"{project_name(q['project'])}: {q['status']}" for q in skipped],
                        hoverinfo="text+x", row=1, col=1)
    rated_by_claude = [q for q in done if q.get("claude_difficulty") is not None]  # quizzes before levels
    fig.add_scatter(x=[when(q["finished"]) for q in rated_by_claude], y=[q["claude_difficulty"] for q in rated_by_claude],
                    mode="lines+markers", name="Claude's rating (mean per quiz)", line=dict(width=2, color=SERIES_1),
                    marker_size=8, row=2, col=1)
    leveled = [q for q in done if "level" in q]
    fig.add_scatter(x=[when(q["finished"]) for q in leveled], y=[q["level"] for q in leveled], mode="lines+markers",
                    name="Quiz level", line=dict(width=2, color=TEXT_2, shape="hv"), marker=dict(size=8, symbol="square"),
                    row=2, col=1)
    rated = [q for q in done if q["user_difficulty"] is not None]
    fig.add_scatter(x=[when(q["finished"]) for q in rated], y=[q["user_difficulty"] for q in rated],
                    mode="lines+markers", name="You", line=dict(width=2, color=SERIES_2),
                    marker=dict(size=8, symbol="diamond"), row=2, col=1)
    fig.update_yaxes(range=[-5, 105], row=1, col=1)
    fig.update_yaxes(range=[0.5, max_level + 0.5], dtick=1, row=2, col=1)
    fig.update_layout(template="plotly_dark", paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, height=620,
                      font=dict(color=TEXT, size=14), hovermode="closest", margin=dict(l=50, r=20, t=40, b=40),
                      legend=dict(orientation="h", y=-0.08))
    fig.update_xaxes(gridcolor=GRID)
    fig.update_yaxes(gridcolor=GRID)
    return fig


def project_table(done: list[dict], skipped: list[dict]) -> str:
    rows = []
    for project in sorted({q["project"] for q in done + skipped}):
        mine = [q for q in done if q["project"] == project]
        mean = f"{statistics.fmean(q['score_pct'] for q in mine):.0f}%" if mine else "none"
        last = when(max(q["finished"] for q in mine)).strftime("%d %b") if mine else ""
        cells = [project_name(project), len(mine), mean, sum(q["project"] == project for q in skipped), last]
        rows.append(f"<tr title='{html.escape(project)}'>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in cells) + "</tr>")
    return ("<table><tr><th>Project</th><th>Quizzes</th><th>Mean score</th><th>Deferred</th><th>Last</th></tr>"
            + "".join(rows) + "</table>")


def score_text(item: dict, free_max: int) -> str:
    if item.get("skipped"):
        return "skipped"
    return f"{round(item['score'] * free_max)}/{free_max}" if item["kind"] == "free" else f"{item['score']}/1"


def rated(item: dict) -> str:
    """Claude's rating of a question; quizzes since levels have none."""
    return f"difficulty {item['difficulty']}, " if "difficulty" in item else ""


def recent(done: list[dict], free_max: int, n: int = 5) -> str:
    out = []
    for q in reversed(done[-n:]):
        items = "".join(
            f"<li><b>{html.escape(i['question'])}</b> <span class=dim>({rated(i)}score {score_text(i, free_max)})</span>"
            f"<br>You: {'(skipped)' if i.get('skipped') else html.escape(str(i['user_answer']))}<br>Correct: {html.escape(str(i['correct']))}"
            f"<br><span class=dim>{html.escape(i['explanation'])}</span></li>" for i in q["questions"])
        out.append(f"<details><summary>{when(q['finished']).strftime('%a %d %b %H:%M')}, "
                   f"{html.escape(project_name(q['project']))}: {q['score_pct']:.0f}%</summary><ol>{items}</ol></details>")
    return "".join(out)


def build_page(all_quizzes: list[dict], rolling: int, rubric: dict, free_max: int, max_level: int) -> str:
    done = [q for q in all_quizzes if q["status"] == "done"]
    skipped = [q for q in all_quizzes if q["status"] in ("deferred", "abandoned")]
    # cancelled by choice, or the background worker failed (archquiz fail_quiz): not shown
    opted_out = [q for q in all_quizzes if q["status"] in ("opted_out", "paused", "failed")]
    assert len(done) + len(skipped) + len(opted_out) == len(all_quizzes), "unknown quiz status in quizzes.jsonl"
    built = datetime.now().strftime("%a %d %b %H:%M")
    if done:
        last = statistics.fmean(q["score_pct"] for q in done[-rolling:])
        head = f"Architecture quiz: {last:.0f}% over the last {min(rolling, len(done))} quizzes"
        body = (figure(done, skipped, rolling, max_level).to_html(full_html=False, include_plotlyjs=True)
                + "<h2>Per project</h2>" + project_table(done, skipped)
                + "<h2>Recent quizzes</h2>" + recent(done, free_max))
    else:
        head = "Architecture quiz: no quizzes yet"
        body = f"<p>{len(skipped)} deferred.</p>"
    rubric_html = "".join(f"<li>{html.escape(v)}</li>" for v in rubric.values())
    return f"""<!DOCTYPE html><html><head><meta charset=utf-8><title>Architecture quiz {built}</title><style>
body{{background:{SURFACE};color:{TEXT};font:16px system-ui,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px}}
.dim{{color:{TEXT_2}}} table{{border-collapse:collapse}} td,th{{padding:4px 14px 4px 0;text-align:left}}
th{{color:{TEXT_2};font-weight:normal}} details{{margin:6px 0}} summary{{cursor:pointer}} li{{margin:6px 0}}
</style></head><body><h1>{head}</h1><p class=dim>Built {built}. Refresh after a quiz to update.</p>{body}
<h2>Difficulty rubric</h2><ol class=dim>{rubric_html}</ol></body></html>"""
