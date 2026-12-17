"""Progress page: minutes per quiz and per day from the window times; quizzes without times are counted, not timed."""
from datetime import datetime
from setup_env import ROOT  # noqa: F401  (first: test data folder)
import arch_quiz_page as page

def quiz(n, opened=None, minutes=None, at_grade=False):
    t = datetime(2026, 12, 14 + n // 2, 10).timestamp() + n * 3600
    q = {"quiz_id": f"q{n}", "project": "/p", "status": "done", "finished": t + 1200, "score_pct": 50.0,
         "claude_difficulty": None, "user_difficulty": 3, "level": 1, "questions": []}
    if opened:
        q.update(window_opened=t, window_closed=t + minutes * 60)
    if at_grade:
        q["window_closed_at_grade"] = True
    return q

done = [quiz(0), quiz(1, True, 10), quiz(2, True, 20, at_grade=True), quiz(3, True, 6)]
days = page.minutes_per_day(done)
assert [sum(m) for m in days.values()] == [10, 26], days  # q1 on day 1; q2 and q3 on day 2
summary = page.time_summary(done)
assert summary == ("Time on quizzes: 12 min per quiz on average (3 quizzes), 18 min per quiz day on average (2 days), "
                   "2.0 quizzes per quiz day on average. 1 earlier quizzes have no times."), summary
assert list(page.quizzes_per_day(done).values()) == [2, 2]  # by grade day: q0 and q1, then q2 and q3
html = page.build_page(done, rolling=10, rubric={1: "Easy"}, free_max=4, max_level=15)
assert "Quizzes done per day" in html and summary in html
assert page.time_summary([quiz(0)]) == "No quiz has times yet."
print("progress ok")
