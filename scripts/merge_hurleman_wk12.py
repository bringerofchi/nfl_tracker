"""
Merge the duplicate Max Hurleman created 2026-11-25 (id 690, RB) into the
existing record (id 689, WR, created 2026-11-24 during the Week 11 actuals).
Justin approved merging into the WR record (2026-11-25).

Cause: the Week 12 Yahoo dual-position approval loaded him as RB, and the
review-queue near-duplicate check only compared same-position players, so the
existing WR record was missed. ESPN Week 12 rows landed on 689; Yahoo Week 12
rows (3 projections, 2 rankings) landed on 690.

What it does: re-points every column named player_id / *_player_id that holds
690 to 689 (rankings.position set to WR for the moved rows), then deletes
players row 690. Raw stats only, no value is changed.

DRY RUN by default. --apply backs up db/tracker.db first.
    python scripts/merge_hurleman_wk12.py > out_merge_hurleman_dry.txt 2>&1
    python scripts/merge_hurleman_wk12.py --apply > out_merge_hurleman_apply.txt 2>&1
"""
import datetime
import os
import shutil
import sqlite3
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(REPO_ROOT, "db", "tracker.db")
KEEP, DROP = 689, 690


def main(db_path=DB_PATH):
    apply = "--apply" in sys.argv
    print(f"MODE: {'APPLY' if apply else 'DRY RUN (nothing will be written)'}\n")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    keep = conn.execute("SELECT * FROM players WHERE player_id=?", (KEEP,)).fetchone()
    drop = conn.execute("SELECT * FROM players WHERE player_id=?", (DROP,)).fetchone()
    print("KEEP:", dict(keep) if keep else None)
    print("DROP:", dict(drop) if drop else None)
    if not keep or not drop or keep["display_name"] != "Max Hurleman" or drop["display_name"] != "Max Hurleman":
        print("[FAIL] ids do not both belong to Max Hurleman, aborting, nothing written.")
        return

    refs = []
    for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        if t == "players":
            continue
        for col in conn.execute(f"PRAGMA table_info({t})").fetchall():
            name = col["name"]
            if name == "player_id" or name.endswith("_player_id"):
                n = conn.execute(f"SELECT COUNT(*) c FROM {t} WHERE {name}=?", (DROP,)).fetchone()["c"]
                if n:
                    refs.append((t, name, n))
    print("\nRows pointing at id 690:")
    for t, c, n in refs:
        print(f"  {t}.{c}: {n}")

    if not apply:
        print("\nDry run complete. Re-run with --apply to write.")
        conn.close()
        return

    backup = f"{db_path}.bak-{datetime.date.today():%Y%m%d}-pre-hurleman-merge"
    shutil.copy2(db_path, backup)
    print(f"\nBackup written: {backup}")
    for t, c, _ in refs:
        if t == "rankings":
            cur = conn.execute(f"UPDATE rankings SET {c}=?, position='WR' WHERE {c}=?", (KEEP, DROP))
        else:
            cur = conn.execute(f"UPDATE {t} SET {c}=? WHERE {c}=?", (KEEP, DROP))
        print(f"  moved {cur.rowcount} rows in {t}.{c}")
    conn.execute("DELETE FROM players WHERE player_id=?", (DROP,))
    conn.commit()

    left = [(t, c) for t, c, _ in refs
            if conn.execute(f"SELECT COUNT(*) c FROM {t} WHERE {c}=?", (DROP,)).fetchone()["c"]]
    n_players = conn.execute("SELECT COUNT(*) c FROM players WHERE display_name='Max Hurleman'").fetchone()["c"]
    proj = conn.execute(
        "SELECT source_name, COUNT(*) c FROM projections WHERE player_id=? AND week_id=12 GROUP BY source_name", (KEEP,)
    ).fetchall()
    print(f"\nMax Hurleman player rows now: {n_players} (expect 1)")
    print("Week 12 projections on id 689:", {r['source_name']: r['c'] for r in proj})
    print("Leftover references to 690:", left or "none")
    conn.close()


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--db") + 1] if "--db" in sys.argv else DB_PATH)
