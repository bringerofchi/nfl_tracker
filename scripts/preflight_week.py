"""
Read-only pre-flight check before a week's projection pulls. Week-agnostic.
Writes nothing. Exits 1 (STOP) if the week row is missing or weekly projections
for that week already exist, so a pull is never run into a surprise lock.

    python scripts/preflight_week.py 10 > out_preflight_wk10.txt 2>&1
"""
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from db.database import get_conn  # noqa: E402

DB_PATH = os.path.join(REPO_ROOT, "db", "tracker.db")
SEASON_YEAR = 2026
LOOKUP_NAMES = [a for a in sys.argv[2:]]


def cols(conn, table):
    return [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def main():
    week = int(sys.argv[1])
    stop = False
    conn = get_conn(DB_PATH)
    season = conn.execute("SELECT season_id FROM seasons WHERE year=?", (SEASON_YEAR,)).fetchone()
    season_id = season["season_id"]
    wk = conn.execute("SELECT * FROM weeks WHERE season_id=? AND week_number=?", (season_id, week)).fetchone()
    print(f"=== Week {week} row ===")
    if not wk:
        print("  [STOP] no weeks row")
        conn.close()
        sys.exit(1)
    print(" ", dict(wk))
    week_id = wk["week_id"]

    print(f"\n=== weekly_projection_locks (columns: {cols(conn, 'weekly_projection_locks')}) ===")
    locks = [dict(r) for r in conn.execute("SELECT * FROM weekly_projection_locks").fetchall()]
    mine = [l for l in locks if l.get("week_id") == week_id or l.get("week_number") == week]
    print(f"  total lock rows: {len(locks)}; rows for week {week}: {len(mine)}")
    for l in mine:
        print("   ", l)
    print("  last 3 lock rows overall:")
    for l in locks[-3:]:
        print("   ", l)
    if mine:
        stop = True

    print(f"\n=== Weekly projections already stored for week {week} ===")
    rows = conn.execute(
        """SELECT source_name, COUNT(DISTINCT player_id) AS players, COUNT(*) AS n
           FROM projections WHERE scope='weekly' AND week_id=? GROUP BY source_name""",
        (week_id,),
    ).fetchall()
    if not rows:
        print("  none (expected)")
    for r in rows:
        print(f"  {r['source_name']}: {r['players']} players, {r['n']} rows")
        stop = True

    print("\n=== Pending review items (all sources) ===")
    pend = conn.execute(
        "SELECT entity_type, reason, COUNT(*) c FROM review_items WHERE status='pending' GROUP BY 1,2 ORDER BY 3 DESC"
    ).fetchall()
    if not pend:
        print("  0 pending")
    for r in pend:
        print(f"  {r['entity_type']:22s} {r['reason']:22s} {r['c']}")

    pcols = cols(conn, "players")
    print(f"\n=== Player lookups (players columns: {pcols}) ===")
    name_cols = [c for c in pcols if "name" in c.lower()]
    for nm in LOOKUP_NAMES:
        where = " OR ".join(f"{c} LIKE ?" for c in name_cols)
        hits = conn.execute(f"SELECT * FROM players WHERE {where}", tuple(f"%{nm}%" for _ in name_cols)).fetchall()
        print(f"  '{nm}': {len(hits)} match(es)")
        for h in hits:
            print("     ", dict(h))
    print(f"  total players: {conn.execute('SELECT COUNT(*) c FROM players').fetchone()['c']}")

    conn.close()
    print("\nRESULT:", "STOP -- do not run the pulls, show this to Claude" if stop else "CLEAR to run the pulls")
    sys.exit(1 if stop else 0)


if __name__ == "__main__":
    main()
