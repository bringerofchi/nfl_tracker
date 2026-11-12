"""
Resolves the pending review items left by the 2026-11-10 Week 9 actuals pull
(re-run of run_espn_week9_pull.py after MNF finished).

ESPN player_not_found (34 rows, 9 distinct names). Identities confirmed
2026-11-10 via web search (team sites / Rotowire / Ourlads / ESPN bios). Each
is a real player whose position matches ESPN's row:
  - Carlos Washington Jr. (RB) -- 2 ACTUAL rows. Signed by MIA 5/21/2026, later
                                  waived; search did not pin a current team.
  - Eric Gray (RB)             -- 6 PROJECTION rows. Giants depth chart listing.
  - Evan Hull (RB)             -- 6 PROJECTION rows. Former HOU, landed with
                                  Arizona Cardinals (preseason 2026 coverage).
  - Greg Desrosiers Jr. (RB)   -- 2 ACTUAL + 6 PROJECTION rows. Chargers UDFA
                                  signed 5/8/2026 (fanverdicts, SI).
  - Jaden Bradley (WR)         -- 2 ACTUAL rows. Real rostered WR; search did
                                  not pin a current team.
  - Keleki Latu (TE)           -- 3 ACTUAL rows. Buffalo Bills UDFA.
  - Max Brosmer (QB)           -- 3 ACTUAL rows. Minnesota Vikings.
  - Salvon Ahmed (RB)          -- 2 ACTUAL rows. Chicago Bears practice squad.
  - Zamir White (RB)           -- 2 ACTUAL rows. Real RB with 2026 workouts/
                                  signings; search did not pin a current team.
Projection rows land as late-after-lock (2026-10-07 rule; excluded from
accuracy comparisons). Team is not stored by the tracker; only name + position.

ESPN invalid_value: Zay Flowers receiving_tds = -0.0528 projection. Outside the
-0.02 rounding tolerance used by earlier weeks, so it is LEFT PENDING for a
human decision (not rejected, not clamped).

Players are created only if resolve_player returns 'none'; any non-exact,
non-none match is skipped for a human look. Does not touch weeks.status.
DRY RUN by default; --apply backs up db/tracker.db first.

Run from anywhere:
    python scripts/resolve_espn_week9_actuals_review_queue.py > out_wk9_actuals_resolve_dry.txt 2>&1
    python scripts/resolve_espn_week9_actuals_review_queue.py --apply > out_wk9_actuals_resolve_apply.txt 2>&1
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
WEEK_NUMBER = 9

# raw ESPN name -> (position, canonical_display_name)
RESOLUTIONS = {
    "Carlos Washington Jr.": ("RB", "Carlos Washington Jr."),
    "Eric Gray":             ("RB", "Eric Gray"),
    "Evan Hull":             ("RB", "Evan Hull"),
    "Greg Desrosiers Jr.":   ("RB", "Greg Desrosiers Jr."),
    "Jaden Bradley":         ("WR", "Jaden Bradley"),
    "Keleki Latu":           ("TE", "Keleki Latu"),
    "Max Brosmer":           ("QB", "Max Brosmer"),
    "Salvon Ahmed":          ("RB", "Salvon Ahmed"),
    "Zamir White":           ("RB", "Zamir White"),
}


def main():
    apply = "--apply" in sys.argv
    print(f"MODE: {'APPLY' if apply else 'DRY RUN (nothing will be written)'}")
    print()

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
        print("[FAIL] These pending names have no resolution mapped -- aborting, nothing written:")
        for n in unmapped:
            print("  ", n)
        conn.close()
        return

    plan = {}
    for raw_name, (position, canonical) in RESOLUTIONS.items():
        existing_id, match_type = repo.resolve_player(conn, canonical, position)
        plan[raw_name] = (existing_id, match_type, position, canonical)
        print(f"  {canonical} ({position}): resolve_player -> match_type={match_type}, id={existing_id}")
    print()

    for r in pending:
        print(f"  would accept proposed_id={r['proposed_id']}: {r['extracted_player_name']} "
              f"{r['stat_name']} [{r['data_type']}]")

    print()
    print("Left pending for human look (not touched):")
    flagged = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.stat_name, po.stat_value
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND po.source_name='ESPN' AND ri.reason='invalid_value'"""
    ).fetchall()
    for r in flagged:
        print(f"  proposed_id={r['proposed_id']} {r['extracted_player_name']} {r['stat_name']}={r['stat_value']}")

    if not apply:
        print()
        print("Dry run complete. Re-run with --apply to write.")
        conn.close()
        return

    backup = f"{DB_PATH}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}-pre-wk9-actuals"
    shutil.copy2(DB_PATH, backup)
    print()
    print(f"Backup written: {backup}")

    resolved_ids = {}
    created, reused = 0, 0
    for raw_name, (existing_id, match_type, position, canonical) in plan.items():
        if match_type == "exact":
            resolved_ids[raw_name] = existing_id
            reused += 1
        elif match_type == "none":
            resolved_ids[raw_name] = repo.create_player(conn, canonical, position)
            created += 1
        else:
            print(f"[SKIP] '{canonical}' ({position}) matched as '{match_type}' -- needs a human look, not touching.")
    conn.commit()
    print(f"Players: {created} created, {reused} matched to an existing player.")

    accepted, failed = 0, 0
    for row in pending:
        player_id = resolved_ids.get(row["extracted_player_name"])
        if player_id is None:
            continue
        try:
            pipeline.accept_proposed_observation(conn, row["proposed_id"], player_id_override=player_id)
            accepted += 1
        except ValueError as e:
            failed += 1
            print(f"[FAIL] proposed_id={row['proposed_id']} ({row['extracted_player_name']} "
                  f"{row['stat_name']} {row['data_type']}): {e}")
    print(f"Accepted {accepted} observations, {failed} failed.")

    remaining = conn.execute("SELECT COUNT(*) c FROM review_items WHERE status='pending'").fetchone()["c"]
    print(f"Remaining pending review items (all sources): {remaining}")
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
