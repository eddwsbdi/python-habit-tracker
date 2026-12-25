#!/usr/bin/env python3
"""Habit Tracker - a command-line habit tracker with streaks, backed by SQLite.

Usage:
    python habit.py add "Read 20 pages"
    python habit.py done "Read 20 pages"
    python habit.py list
    python habit.py week
    python habit.py stats
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(os.environ.get("HABIT_DB", Path.home() / ".habit_tracker.db"))


class HabitError(Exception):
    """A problem the user can fix (shown without a traceback)."""


# ---------------------------------------------------------------- database

def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS habits (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            name    TEXT NOT NULL UNIQUE COLLATE NOCASE,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS checkins (
            habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
            day      TEXT NOT NULL,
            PRIMARY KEY (habit_id, day)
        );
        """
    )
    return conn


def find_habit(conn: sqlite3.Connection, name: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM habits WHERE name = ?", (name.strip(),)).fetchone()
    if row is None:
        raise HabitError(f'No habit named "{name}". Use "list" to see your habits.')
    return row


def checkin_days(conn: sqlite3.Connection, habit_id: int) -> set[date]:
    rows = conn.execute("SELECT day FROM checkins WHERE habit_id = ?", (habit_id,))
    return {date.fromisoformat(r["day"]) for r in rows}


# ------------------------------------------------------------------ streaks

def streaks(days: set[date], today: date) -> tuple[int, int]:
    """Return (current_streak, longest_streak) for a set of completed days."""
    if not days:
        return 0, 0

    # Current streak: it is still alive if you haven't checked in *yet* today
    cursor = today if today in days else today - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)

    longest = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return current, longest


def plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


# ----------------------------------------------------------------- commands

def parse_day(text: str | None) -> date:
    if not text:
        return date.today()
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise HabitError("Dates must look like YYYY-MM-DD, for example 2026-12-25.")
    if day > date.today():
        raise HabitError("You can't check in on a future date.")
    return day


def cmd_add(conn, args) -> None:
    name = args.name.strip()
    if not name:
        raise HabitError("The habit name can't be empty.")
    try:
        with conn:
            conn.execute(
                "INSERT INTO habits (name, created) VALUES (?, ?)",
                (name, date.today().isoformat()),
            )
    except sqlite3.IntegrityError:
        raise HabitError(f'You already have a habit called "{name}".')
    print(f'Added "{name}". Run: python habit.py done "{name}"')


def cmd_done(conn, args) -> None:
    habit = find_habit(conn, args.name)
    day = parse_day(args.date)
    with conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO checkins (habit_id, day) VALUES (?, ?)",
            (habit["id"], day.isoformat()),
        )
    if cur.rowcount == 0:
        print(f'"{habit["name"]}" was already done on {day}.')
        return
    current, _ = streaks(checkin_days(conn, habit["id"]), date.today())
    print(f'Done: "{habit["name"]}" on {day}. Current streak: {plural(current, "day")}.')


def cmd_undo(conn, args) -> None:
    habit = find_habit(conn, args.name)
    day = parse_day(args.date)
    with conn:
        cur = conn.execute(
            "DELETE FROM checkins WHERE habit_id = ? AND day = ?",
            (habit["id"], day.isoformat()),
        )
    print("Check-in removed." if cur.rowcount else f"No check-in on {day} to remove.")


def cmd_delete(conn, args) -> None:
    habit = find_habit(conn, args.name)
    if not args.yes:
        answer = input(f'Delete "{habit["name"]}" and all its history? [y/N] ')
        if answer.strip().lower() != "y":
            print("Cancelled.")
            return
    with conn:
        conn.execute("DELETE FROM habits WHERE id = ?", (habit["id"],))
    print(f'Deleted "{habit["name"]}".')


def all_habits(conn) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM habits ORDER BY name").fetchall()


def cmd_list(conn, args) -> None:
    habits = all_habits(conn)
    if not habits:
        print('No habits yet. Add one with: python habit.py add "Drink water"')
        return

    today = date.today()
    width = max(len(h["name"]) for h in habits)
    print(f'\n{"ID":>3}  {"Habit":<{width}}  Today  Streak')
    print("-" * (width + 24))
    for h in habits:
        days = checkin_days(conn, h["id"])
        current, _ = streaks(days, today)
        mark = "[x]" if today in days else "[ ]"
        print(f'{h["id"]:>3}  {h["name"]:<{width}}  {mark}    {plural(current, "day")}')

    finished = sum(1 for h in habits if today in checkin_days(conn, h["id"]))
    print(f"\n{finished} of {len(habits)} done today.")


def cmd_week(conn, args) -> None:
    habits = all_habits(conn)
    if not habits:
        print("No habits yet.")
        return

    today = date.today()
    week = [today - timedelta(days=i) for i in range(6, -1, -1)]
    width = max(len(h["name"]) for h in habits)
    print("\n" + " " * (width + 2) + " ".join(d.strftime("%a")[:2] for d in week))
    for h in habits:
        days = checkin_days(conn, h["id"])
        cells = " ".join(" X" if d in days else " -" for d in week)
        print(f'{h["name"]:<{width}}  {cells.strip():>20}')
    print("\nX = done, - = missed (oldest day on the left, today on the right)")


def cmd_stats(conn, args) -> None:
    habits = all_habits(conn)
    if not habits:
        print("No habits yet.")
        return

    today = date.today()
    for h in habits:
        days = checkin_days(conn, h["id"])
        current, longest = streaks(days, today)

        # Completion rate over the last 30 days (or since the habit was created)
        start = max(date.fromisoformat(h["created"]), today - timedelta(days=29))
        window = (today - start).days + 1
        hits = sum(1 for d in days if start <= d <= today)
        rate = hits / window * 100

        print(f'\n{h["name"]}')
        print(f"  Total check-ins : {len(days)}")
        print(f"  Current streak  : {plural(current, 'day')}")
        print(f"  Longest streak  : {plural(longest, 'day')}")
        print(f"  Last {window:>2} days    : {hits}/{window} ({rate:.0f}%)")


# --------------------------------------------------------------------- main

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Track daily habits and streaks.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="create a new habit")
    p.add_argument("name")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("done", help="check in a habit (today by default)")
    p.add_argument("name")
    p.add_argument("--date", help="check in on another day: YYYY-MM-DD")
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("undo", help="remove a check-in")
    p.add_argument("name")
    p.add_argument("--date", help="day to remove: YYYY-MM-DD (default today)")
    p.set_defaults(func=cmd_undo)

    p = sub.add_parser("delete", help="delete a habit and its history")
    p.add_argument("name")
    p.add_argument("-y", "--yes", action="store_true", help="skip the confirmation")
    p.set_defaults(func=cmd_delete)

    sub.add_parser("list", help="show habits, today's status, and streaks").set_defaults(func=cmd_list)
    sub.add_parser("week", help="show the last 7 days").set_defaults(func=cmd_week)
    sub.add_parser("stats", help="show detailed statistics").set_defaults(func=cmd_stats)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        with closing(connect()) as conn:
            args.func(conn, args)
    except HabitError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    except sqlite3.Error as err:
        print(f"Database error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
