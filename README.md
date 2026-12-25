# Python Habit Tracker

A command-line habit tracker written in Python. Add habits, check them off each day, and watch your streaks grow. Data is stored in a local SQLite database. It uses only the standard library.

## Features
- Add, delete, and list habits
- Check in for today or for a past date
- Current and longest streak for each habit
- Weekly overview of the last 7 days
- Statistics, including the completion rate over the last 30 days
- Data saved automatically in SQLite

## Requirements
- Python 3.9 or newer
- No external packages

## Usage
```bash
python habit.py add "Read 20 pages"
python habit.py done "Read 20 pages"
python habit.py list
python habit.py week
python habit.py stats
```

## Commands
| Command | Description |
|---------|-------------|
| `add <name>` | Create a new habit |
| `done <name> [--date YYYY-MM-DD]` | Check in a habit (today by default) |
| `undo <name> [--date YYYY-MM-DD]` | Remove a check-in |
| `delete <name> [-y]` | Delete a habit and its history |
| `list` | Show habits, today's status, and streaks |
| `week` | Show the last 7 days |
| `stats` | Show totals, streaks, and completion rate |

## Example Output
```
 ID  Habit          Today  Streak
------------------------------------
  1  Drink water    [x]    5 days
  2  Read 20 pages  [ ]    3 days

1 of 2 done today.
```
(Your numbers will differ.)

## Database Location
By default the database is saved to `~/.habit_tracker.db`. Use another file by setting an environment variable:
```bash
HABIT_DB=./my_habits.db python habit.py list
```

## Project Structure
```
python-habit-tracker/
├── habit.py
├── README.md
├── LICENSE
└── .gitignore
```

## Possible Improvements
- Weekly goals (for example, 3 times a week)
- Reminders for habits not done yet today
- Export history to CSV
- Unit tests with `pytest`

## License
MIT
