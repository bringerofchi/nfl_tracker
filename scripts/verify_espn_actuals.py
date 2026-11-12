"""
Read-only check of ESPN actuals landed for one NFL week.

Run from the repo root:
    python scripts/verify_espn_actuals.py 9

Writes nothing. Prints how many ESPN statistics rows exist for the week,
the value_state breakdown, and how many review items are still pending.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from db.database import get_conn  # noqa: E402

SEASON_YEAR = 2026


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("Usage: python scripts/verify_espn_actuals.py <week_number>")
        sys.exit(1)
    week = int(sys.argv[1])

    conn = get_conn(os.path.join(ROOT, "db", "tracker.db"))
    season = conn.execute("SELECT season_id FROM seasons WHERE year=?", (SEASON_YEAR,)).fetchone()
    if not season:
        print(f"[FAIL] No season row for year={SEASON_YEAR}")
        conn.close()
        sys.exit(1)
    week_row = conn.execute(
        "SELECT week_id FROM weeks WHERE season_id=? AND week_number=?",
        (season["season_id"], week),
    ).fetchone()
    if not week_row:
        print(f"[FAIL] No week row for week={week}")
        conn.close()
        sys.exit(1)
    week_id = week_row["week_id"]

    totals = conn.execute(
        """SELECT COUNT(DISTINCT s.player_id) p, COUNT(*) n
           FROM statistics s JOIN sources src ON src.source_id = s.source_id
           WHERE src.name='ESPN' AND s.week_id=?""",
        (week_id,),
    ).fetchone()
    print(f"ESPN Week {week} statistics: {totals['p']} distinct players, {totals['n']} rows")

    states = conn.execute(
        """SELECT s.value_state, COUNT(*) n
           FROM statistics s JOIN sources src ON src.source_id = s.source_id
           WHERE src.name='ESPN' AND s.week_id=?
           GROUP BY s.value_state""",
        (week_id,),
    ).fetchall()
    for st in states:
        print(f"  value_state={st['value_state']}: {st['n']}")
    if totals["n"] == 0:
        print("WARNING: no ESPN actuals landed for this week. Games may not be final, or the pull did not write statistics.")

    pending = conn.execute("SELECT COUNT(*) c FROM review_items WHERE status='pending'").fetchone()["c"]
    print(f"Pending review items (all sources): {pending}")

    conn.close()


if __name__ == "__main__":
    main()
