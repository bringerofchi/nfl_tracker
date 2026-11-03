"""
Resolves the Week 8 (2026-10-29) review queue.

Part 1 -- player_not_found (all Yahoo). Identities confirmed 2026-10-29 via web
search (Rotowire/team sites/CBS), cross-checked with the team Yahoo prints:
  - Brandon Allen (QB)          -- NY Giants (signed 4/13/2026; giants.com, PFR).      Yahoo "NYG"
  - Jeff Driskel (QB)           -- Washington Commanders (signed 12/2025; WTOP, PFT).  Yahoo "Was"
  - Cam Grandy (TE)             -- Cincinnati Bengals (extension; CBS/Rotowire).       Yahoo "Cin"
  - Carson Towt (TE)            -- Indianapolis Colts (signed 3/17/2026; colts.com).   Yahoo "Ind"
  - David Martin-Robinson (TE)  -- Tennessee Titans (tennesseetitans.com roster).      Yahoo "Ten"
  - Jaydn Ott (RB)              -- Kansas City Chiefs (signed 5/1/2026; Rotowire).     Yahoo "KC"
  - Nick Kallerup (TE)          -- Seattle Seahawks (Rotowire profile).                Yahoo "Sea"
  HELD, NOT CREATED: Damien Alford (WR) -- Yahoo prints "NO" but Rotowire lists him
  as a free agent (waived off Saints IR 6/22/2026). Conflicting sources -> needs a
  human decision (never guess). 2 ranking rows stay pending.

Part 2 -- ESPN invalid_value: 3 tiny negative projected receiving_tds
(Jerry Jeudy -0.0107, KC Concepcion -0.0072, Tre' Harris -0.0009). Repo integrity
check forbids negative TDs. Rejected (no value invented/clamped); raw rows preserved.

Part 3 -- ranking/conflict (Yahoo pre-season overall re-assertions). Standing rule:
pre-season overall rank is never changed once set -> reject via
repo.resolve_ranking_conflict(action='rejected'). Only scope='season' touched.

DRY RUN by default. --apply backs up db/tracker.db first.
    python scripts/resolve_week8_review_queue.py > out_resolve_wk8_dry.txt 2>&1
    python scripts/resolve_week8_review_queue.py --apply > out_resolve_wk8_apply.txt 2>&1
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
    "Brandon Allen":         ("QB", "Brandon Allen"),
    "Jeff Driskel":          ("QB", "Jeff Driskel"),
    "Cam Grandy":            ("TE", "Cam Grandy"),
    "Carson Towt":           ("TE", "Carson Towt"),
    "David Martin-Robinson": ("TE", "David Martin-Robinson"),
    "Jaydn Ott":             ("RB", "Jaydn Ott"),
    "Nick Kallerup":         ("TE", "Nick Kallerup"),
}
HELD = {"Damien Alford"}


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

    backup = f"{DB_PATH}.bak-{datetime.date.today():%Y%m%d}-pre-wk8-review"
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
