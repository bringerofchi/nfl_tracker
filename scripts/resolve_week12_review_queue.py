"""
Resolves the Week 12 (2026-11-25) review queue.

Part 1 -- player_not_found (5 names, 16 rows, all Yahoo).
Identities (name + position) checked 2026-11-25 by web search (team sites / ESPN /
Wikipedia / CBS / transaction logs) against the team Yahoo prints. create_player stores
name + position only, so team is not written:
  - Max Hurleman (RB)          -- Pittsburgh Steelers (Notre Dame); ESPN lists RB. Yahoo "Pit" WR,RB,
                                  loaded RB per Justin's 2026-11-25 dual-position approval.
  - Zaire Mitchell-Paden (TE)  -- Cleveland Browns practice squad, signed 11/10/26 (FAU).  Yahoo "Cle" (NA)
  - Phillip Dorsett (WR)       -- Arizona Cardinals practice squad, signed 11/10/26.        Yahoo "Ari" (NA)
  - Bryson Nesbit (TE)         -- Minnesota Vikings (North Carolina).                        Yahoo "Min" (NA)
  - Tre Stewart (RB)           -- Arizona Cardinals, signed 8/16/26 (Jacksonville State).    Yahoo "Ari" (NA)
  The dry run also prints existing players with the same last name and position,
  to catch an Irv/Irvin Charles style near-duplicate BEFORE anything is created.
  NOTE (after apply): the check was same-position only and missed the existing
  Max Hurleman WR (id 689); fixed to any position, duplicate merged by
  scripts/merge_hurleman_wk12.py.

Part 2 -- invalid_value: none pending this week (script still rejects any it finds,
no value invented/clamped).

Part 3 -- ranking/conflict: standing rule, pre-season overall rank never changes
once set -> reject via repo.resolve_ranking_conflict(action='rejected'), scope='season' only.

DRY RUN by default. --apply backs up db/tracker.db first.
    python scripts/resolve_week12_review_queue.py > out_resolve_wk12_dry.txt 2>&1
    python scripts/resolve_week12_review_queue.py --apply > out_resolve_wk12_apply.txt 2>&1
"""
import datetime
import json
import os
import shutil
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from db.database import get_conn  # noqa: E402
from db import repository as repo  # noqa: E402
from ingestion import pipeline  # noqa: E402

DB_PATH = os.path.join(REPO_ROOT, "db", "tracker.db")

RESOLUTIONS = {
    "Max Hurleman":          ("RB", "Max Hurleman"),
    "Zaire Mitchell-Paden":  ("TE", "Zaire Mitchell-Paden"),
    "Phillip Dorsett":       ("WR", "Phillip Dorsett"),
    "Bryson Nesbit":         ("TE", "Bryson Nesbit"),
    "Tre Stewart":           ("RB", "Tre Stewart"),
}
HELD = set()


def main():
    apply = "--apply" in sys.argv
    print(f"MODE: {'APPLY' if apply else 'DRY RUN (nothing will be written)'}\n")
    conn = get_conn(DB_PATH)

    pending = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.data_type, po.stat_name, po.source_name
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND ri.reason='player_not_found'"""
    ).fetchall()
    print(f"Pending player_not_found rows: {len(pending)}")
    unmapped = sorted({r["extracted_player_name"] for r in pending} - set(RESOLUTIONS) - HELD)
    if unmapped:
        print("[FAIL] unmapped names, aborting, nothing written:", unmapped)
        conn.close()
        return
    held = [r for r in pending if r["extracted_player_name"] in HELD]
    print(f"Held (left pending): {len(held)} rows for {sorted(HELD)}")

    plan = {}
    for raw, (pos, canon) in RESOLUTIONS.items():
        pid, mt = repo.resolve_player(conn, canon, pos)
        plan[raw] = (pid, mt, pos, canon)
        print(f"  {canon} ({pos}): resolve_player -> match_type={mt}, id={pid}")
        parts = [w for w in canon.replace(".", "").split() if w not in ("Jr", "Sr", "II", "III", "IV")]
        # Any position (2026-11-25: a same-position-only check missed Max Hurleman WR vs RB).
        near = conn.execute(
            "SELECT player_id, display_name, position FROM players WHERE display_name LIKE ?",
            (f"%{parts[-1]}%",),
        ).fetchall()
        for n in near:
            if n["player_id"] != pid:
                print(f"      same last name already in players (any position): id={n['player_id']} {n['display_name']} ({n['position']})")

    inval = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.stat_name, po.stat_value
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE ri.status='pending' AND ri.reason='invalid_value'"""
    ).fetchall()
    print(f"\nPending invalid_value rows: {len(inval)} -> to reject")
    for r in inval:
        print(f"  {r['extracted_player_name']} {r['stat_name']} = {r['stat_value']}")

    conflicts = conn.execute(
        "SELECT review_id, details_json FROM review_items WHERE status='pending' AND entity_type='ranking' AND reason='conflict'"
    ).fetchall()
    season_conf, other = [], 0
    for c in conflicts:
        d = json.loads(c["details_json"])
        row = conn.execute("SELECT scope FROM rankings WHERE ranking_id=?", (d["new_ranking_id"],)).fetchone()
        if row and row["scope"] == "season":
            season_conf.append(c["review_id"])
        else:
            other += 1
    print(f"\nPending ranking conflicts: {len(conflicts)} -> season-scope to reject: {len(season_conf)}, other (skipped): {other}")

    if not apply:
        print("\nDry run complete. Re-run with --apply to write.")
        conn.close()
        return

    backup = f"{DB_PATH}.bak-{datetime.date.today():%Y%m%d}-pre-wk12-review"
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
        pipeline.reject_proposed_observation(conn, r["proposed_id"], reason="negative projected TD (integrity check)")
        ir += 1
    print(f"Invalid-value rows rejected: {ir}.")

    rej = rbad = 0
    for rid in season_conf:
        try:
            repo.resolve_ranking_conflict(conn, rid, "rejected")
            rej += 1
        except ValueError as e:
            rbad += 1
            print(f"[FAIL] review_id={rid}: {e}")
    conn.commit()
    print(f"Ranking conflicts rejected: {rej}, failed {rbad}.")
    left = conn.execute("SELECT COUNT(*) c FROM review_items WHERE status='pending'").fetchone()["c"]
    print(f"Remaining pending review items: {left}")
    conn.close()


if __name__ == "__main__":
    main()
