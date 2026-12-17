# claude-arch-quiz

Short quizzes on the architecture of the code you work on with Claude Code.

After every 30 minutes of active work, your next prompt opens a quiz on the repo of that session.
Claude goes on with your request meanwhile. Each quiz has:

- a short overview of the project, and 2 concepts to read; later quizzes test them;
- 4 questions: most test essential concepts of the project, 1 asks what the session's work shows about the code;
- grading by the quiz's own Claude session, so you can chat with the grader, with the correct answers and what you missed.

Missed questions come back until you get them right. The level moves 1 step after every quiz, toward 70% correct: harder when your last 2 quizzes average above 75%, easier below 65%.
You can open each quiz in its own Claude session, to chat about the result.

## Requirements

- Claude Code on a Claude subscription. The quiz runs `claude -p`; it refuses to run on per token API billing.
- [ActivityWatch](https://activitywatch.net) with its AFK watcher, to measure active time.
- Python 3.11 or newer, with plotly for the progress page.
- Linux with the i3 window manager and `notify-send`.
- `htmlcarbon` and `kb` in `~/.local/bin`, for the quiz window. These are not published yet.

## Install

1. Link `archquiz.py` as `~/.local/bin/archquiz`, or write a wrapper there that runs it with your python.
2. Add the hook to `~/.claude/settings.json`:
   ```json
   "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "~/.local/bin/archquiz hook"}]}]}
   ```
3. Optional: to open each quiz in its own Claude session, write `~/.config/arch-quiz/config.json`:
   ```json
   {
     "panel_command": ["your-terminal-launcher", "{name}", "{project}", "--"],
     "close_panels_command": ["your-panel-closer", "{prefix}"],
     "meeting_events_command": ["your-calendar-reader"]
   }
   ```
   `panel_command` must open a new terminal that runs interactive `claude` in `{project}`; the quiz appends the
   arguments for `claude`. `close_panels_command` closes the earlier quiz sessions, whose names start with `{prefix}`.
   Without `panel_command`, the quiz runs without a chat session.
   `meeting_events_command` prints the calendar events running now as a JSON list of Google Calendar event objects.
   While one has a video call (Google Meet, Webex, Zoom or Teams) that you have not declined, a due quiz waits for
   the meeting to end. If the command fails, the quiz waits 10 minutes and the chat shows a warning.

## Use

- `archquiz pause <hours>` pauses quizzes for at most 24 hours. `archquiz resume` ends a pause.
- `archquiz start <folder>` starts a quiz now.
- "Never quiz here" on a quiz stops quizzes in that folder. `archquiz optin <folder>` undoes it.
- `archquiz render` rebuilds the progress page, `~/.local/share/arch-quiz/progress.html`.

All data stays in `~/.local/share/arch-quiz`. Set `ARCH_QUIZ_DIR` to use another folder.

## Tests

```
python tests/test_next.py && python tests/test_flow.py && python tests/test_session.py && python tests/test_keep.py && python tests/test_progress.py
```

The tests use a temporary data folder and never call Claude.
