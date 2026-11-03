"""
Resolves the pending review items left by the 2026-11-03 Week 8 actuals pull
(re-run of run_espn_week8_pull.py after MNF finished).

Part 1 -- ESPN player_not_found (19 rows, 5 distinct names). Identities
confirmed 2026-11-03 via web search (team sites / Ourlads / Rotowire):
  - Joe Fagnano (QB)     -- Baltimore Ravens #12, rookie UDFA out of UConn
                            (signed 4/28/2026; on the initial 53). 6 ACTUAL rows.
  - Brandon Johnson (WR) -- Las Vegas Raiders #82, UCF (signed 6/10/2026;
                            raiders.com, Ourlads). 2 ACTUAL rows.
  - Irv Charles (WR)     -- Seattle Seahawks #85 (traded from NYJ 5/27/2026;
                            seahawks.com, Ourlads; listed "Irvin Charles" on
                            some sites). 3 PROJECTION rows.
  - Cody Schrader (RB)   -- Denver Broncos #25 (denverbroncos.com roster).
                            6 PROJECTION rows.
  Projection rows land as late-after-lock (2026-10-07 rule; excluded from
  accuracy comparisons).

Part 2 -- ESPN invalid_value: tiny negative projected receiving_tds (Jeudy,
KC Concepcion, Tre' Harris). Same decision as resolve_week8_review_queue.py:
REJECT, no value invented or clamped. Tolerance is -0.02 (the Week 7 script's
-0.01 bound would skip Jerry Jeudy's -0.01066), anything outside it is skipped
for a human look.

Part 3 -- Damien Alford (Yahoo preseason ranking, 2 rows). HELD by default,
same as resolve_week8_review_queue.py (sources conflict: Yahoo prints NO, he was
waived 6/22/2026 and is back with Calgary in the CFL). Override only with an
explicit decision:  --alford create   (create WR + accept)
                    --alford reject   (reject the 2 ranking rows)

Players are created only if resolve_player returns 'none'; any non-exact,
non-none match is skipped for a human look. Does not touch weeks.status.
DRY RUN by default; --apply backs up db/tracker.db first.

Run from anywhere:
    python scripts/resolve_espn_week8_actuals_review_queue.py > out_wk8_actuals_resolve_dry.txt 2>&1
    python scripts/resolve_espn_week8_actuals_review_queue.py --apply > out_wk8_actuals_resolve_apply.txt 2>&1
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
WEEK_NUMBER = 8

# raw name -> (position, canonical_display_name)
RESOLUTIONS = {
    "Joe Fagnano":      ("QB", "Joe Fagnano"),
    "Brandon Johnson":  ("WR", "Brandon Johnson"),
    "Irv Charles":      ("WR", "Irv Charles"),
    "Cody Schrader":    ("RB", "Cody Schrader"),
}
ALFORD = ("WR", "Damien Alford")

NEGLIGIBLE_NEGATIVE = -0.02  # only treat values between this and 0 as rounding noise


def main():
    apply = "--apply" in sys.argv
    alford_action = "hold"
    if "--alford" in sys.argv:
        i = sys.argv.index("--alford")
        alford_action = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    if alford_action not in ("hold", "create", "reject"):
        print(f"[FAIL] --alford must be hold, create or reject (got '{alford_action}'). Nothing written.")
        return

    print(f"MODE: {'APPLY' if apply else 'DRY RUN (nothing will be written)'}")
    print(f"Damien Alford: {alford_action.upper()}")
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

    alford_rows = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.data_type, po.stat_name
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND po.source_name='Yahoo' AND ri.reason='player_not_found'
             AND po.extracted_player_name='Damien Alford'"""
    ).fetchall()
    print(f"Pending Yahoo Damien Alford rows: {len(alford_rows)} (action: {alford_action})")
    print()

    plan = {}
    for raw_name, (position, canonical) in RESOLUTIONS.items():
        existing_id, match_type = repo.resolve_player(conn, canonical, position)
        plan[raw_name] = (existing_id, match_type, position, canonical)
        print(f"  {canonical} ({position}): resolve_player -> match_type={match_type}, id={existing_id}")
    if alford_action == "create" and alford_rows:
        existing_id, match_type = repo.resolve_player(conn, ALFORD[1], ALFORD[0])
        plan["Damien Alford"] = (existing_id, match_type, ALFORD[0], ALFORD[1])
        print(f"  {ALFORD[1]} ({ALFORD[0]}): resolve_player -> match_type={match_type}, id={existing_id}")
    print()

    to_accept = list(pending)
    if alford_action == "create":
        to_accept += list(alford_rows)
    for r in to_accept:
        print(f"  would accept proposed_id={r['proposed_id']}: {r['extracted_player_name']} "
              f"{r['stat_name']} [{r['data_type']}]")
    if alford_action == "reject":
        for r in alford_rows:
            print(f"  would REJECT proposed_id={r['proposed_id']}: {r['extracted_player_name']} "
                  f"{r['stat_name']} [{r['data_type']}]")

    invalid = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.stat_name, po.stat_value, po.resolved_player_id
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND po.source_name='ESPN' AND ri.reason='invalid_value'"""
    ).fetchall()
    print()
    print(f"Pending ESPN invalid_value rows: {len(invalid)}")
    inv_plan = []
    for r in invalid:
        v = r["stat_value"]
        if v is None or not (NEGLIGIBLE_NEGATIVE < v < 0) or r["resolved_player_id"] is None:
            print(f"  [SKIP] proposed_id={r['proposed_id']} {r['extracted_player_name']} {r['stat_name']}={v} "
                  f"-- not a negligible negative on a resolved player, needs a human look.")
            continue
        print(f"  proposed_id={r['proposed_id']} {r['extracted_player_name']} {r['stat_name']}={v} -> would REJECT")
        inv_plan.append(r["proposed_id"])

    if not apply:
        print()
        print("Dry run complete. Re-run with --apply to write.")
        conn.close()
        return

    backup = f"{DB_PATH}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}-pre-wk8-actuals"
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
    for row in to_accept:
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

    for pid in inv_plan:
        try:
            pipeline.reject_proposed_observation(
                conn, pid, reason="negligible negative projected receiving_tds (ESPN model output); rejected, not clamped")
            print(f"  rejected proposed_id={pid}")
        except ValueError as e:
            print(f"[FAIL] proposed_id={pid}: {e}")

    if alford_action == "reject":
        for r in alford_rows:
            try:
                pipeline.reject_proposed_observation(
                    conn, r["proposed_id"], reason="Damien Alford not on an NFL roster (waived 6/22/2026, CFL); rank not stored")
                print(f"  rejected Alford proposed_id={r['proposed_id']}")
            except ValueError as e:
                print(f"[FAIL] proposed_id={r['proposed_id']}: {e}")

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
