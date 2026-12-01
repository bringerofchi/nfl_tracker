"""
Resolves the pending review items left by the 2026-12-01 Week 12 actuals pull
(re-run of run_espn_week12_pull.py after MNF 11/30 finished).

ESPN player_not_found (11 rows, 3 names, all ACTUAL rows). Identity confirmed
2026-12-01 by web search (team sites / CBS / RotoWire / Ourlads / Wikipedia):
  - Behren Morton (QB)  -- New England Patriots #15, 7th-round rookie (234th
                           overall, 2026) out of Texas Tech. 2 ACTUAL rows.
  - Davon Booth (RB)    -- Indianapolis Colts #36 (practice squad), Mississippi
                           State UDFA, ex-Browns camp. 2 ACTUAL rows.
  - Kedon Slovis (QB)   -- BYU/Pitt/USC; Ravens signed him off Green Bay's
                           practice squad. 7 ACTUAL rows.
Team is not stored by the tracker; only name + position.

No invalid_value items this week (REJECT_INVALID is empty; anything that shows
up is left pending for a human look).

Near-duplicate check covers ANY position (Week 12 projections lesson, the
Hurleman WR/RB case). Players are created only if resolve_player returns 'none';
any non-exact, non-none match is skipped for a human look. Does not touch
weeks.status. DRY RUN by default; --apply backs up db/tracker.db first.

    python scripts/resolve_espn_week12_actuals_review_queue.py > out_wk12_actuals_resolve_dry.txt 2>&1
    python scripts/resolve_espn_week12_actuals_review_queue.py --apply > out_wk12_actuals_resolve_apply.txt 2>&1
"""
import datetime
import os
import shutil
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from db.database import get_conn  # noqa: E402
from db import repository as repo  # noqa: E402
from ingestion import pipeline  # noqa: E402

DB_PATH = os.path.join(REPO_ROOT, "db", "tracker.db")
SEASON_YEAR = 2026
WEEK_NUMBER = 12

RESOLUTIONS = {
    "Behren Morton": ("QB", "Behren Morton"),
    "Davon Booth": ("RB", "Davon Booth"),
    "Kedon Slovis": ("QB", "Kedon Slovis"),
}
REJECT_INVALID = set()


def main():
    apply = "--apply" in sys.argv
    print(f"MODE: {'APPLY' if apply else 'DRY RUN (nothing will be written)'}\n")
    conn = get_conn(DB_PATH)
    season_id = conn.execute("SELECT season_id FROM seasons WHERE year=?", (SEASON_YEAR,)).fetchone()["season_id"]
    week_id = conn.execute(
        "SELECT week_id FROM weeks WHERE season_id=? AND week_number=?", (season_id, WEEK_NUMBER)
    ).fetchone()["week_id"]

    pending = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.data_type, po.stat_name
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND po.source_name='ESPN' AND ri.reason='player_not_found'"""
    ).fetchall()
    print(f"Pending ESPN player_not_found rows: {len(pending)}")
    unmapped = sorted({r["extracted_player_name"] for r in pending} - set(RESOLUTIONS))
    if unmapped:
        print("[FAIL] unmapped names, aborting, nothing written:", unmapped)
        conn.close()
        return

    plan = {}
    for raw, (pos, canon) in RESOLUTIONS.items():
        pid, mt = repo.resolve_player(conn, canon, pos)
        plan[raw] = (pid, mt, pos, canon)
        print(f"  {canon} ({pos}): resolve_player -> match_type={mt}, id={pid}")
        last = canon.split()[-1]
        for n in conn.execute(
            "SELECT player_id, display_name, position FROM players WHERE display_name LIKE ?",
            (f"%{last}%",),
        ).fetchall():
            if n["player_id"] != pid:
                print(f"      same last name already in players (any position): id={n['player_id']} {n['display_name']} ({n['position']})")

    inval = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.stat_name, po.stat_value
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND ri.reason='invalid_value'"""
    ).fetchall()
    print(f"\nPending invalid_value rows: {len(inval)}")
    for r in inval:
        act = "reject" if r["extracted_player_name"] in REJECT_INVALID else "LEAVE PENDING"
        print(f"  {r['extracted_player_name']} {r['stat_name']} = {r['stat_value']} -> {act}")

    if not apply:
        print("\nDry run complete. Re-run with --apply to write.")
        conn.close()
        return

    backup = f"{DB_PATH}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}-pre-wk12-actuals"
    shutil.copy2(DB_PATH, backup)
    print(f"\nBackup written: {backup}")

    ids, created, reused = {}, 0, 0
    for raw, (pid, mt, pos, canon) in plan.items():
        if mt == "exact":
            ids[raw] = pid; reused += 1
        elif mt == "none":
            ids[raw] = repo.create_player(conn, canon, pos); created += 1
        else:
            print(f"[SKIP] '{canon}' matched as '{mt}' -- needs a human look.")
    conn.commit()
    print(f"Players: {created} created, {reused} reused.")

    ok = bad = 0
    for r in pending:
        pid = ids.get(r["extracted_player_name"])
        if pid is None:
            continue
        try:
            pipeline.accept_proposed_observation(conn, r["proposed_id"], player_id_override=pid)
            ok += 1
        except ValueError as e:
            bad += 1
            print(f"[FAIL] proposed_id={r['proposed_id']} {r['extracted_player_name']} {r['stat_name']}: {e}")
    print(f"Accepted {ok} observations, {bad} failed.")

    ir = 0
    for r in inval:
        if r["extracted_player_name"] in REJECT_INVALID:
            pipeline.reject_proposed_observation(conn, r["proposed_id"], reason="negative projected TD (integrity check)")
            ir += 1
    conn.commit()
    print(f"Invalid-value rows rejected: {ir}.")

    left = conn.execute("SELECT COUNT(*) c FROM review_items WHERE status='pending'").fetchone()["c"]
    print(f"Remaining pending review items (all sources): {left}")
    r = conn.execute(
        """SELECT COUNT(DISTINCT s.player_id) p, COUNT(*) n
           FROM statistics s JOIN sources src ON src.source_id = s.source_id
           WHERE src.name='ESPN' AND s.week_id=?""",
        (week_id,),
    ).fetchone()
    print(f"ESPN Week {WEEK_NUMBER} statistics: {r['p']} distinct players, {r['n']} rows")
    conn.close()


if __name__ == "__main__":
    main()
