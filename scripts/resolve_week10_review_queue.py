"""
Resolves the Week 10 (2026-11-12) review queue.

Part 1 -- player_not_found (12 names: 2 on ESPN+Yahoo, 10 Yahoo-only).
Identities (name + position) checked 2026-11-12 by web search (team sites / CBS /
Rotowire / Ourlads / ESPN) against the team Yahoo prints. create_player stores
name + position only, so team is not written:
  - Harrison Wallace III (WR) -- Arizona Cardinals 2026 UDFA (Ole Miss).  Yahoo "Ari" / ESPN
  - Terrell Jennings (RB)     -- New England Patriots.                    Yahoo "NE" (NA) / ESPN
  - AJ Henning (WR)           -- Miami Dolphins (Northwestern).           Yahoo "Mia" (NA)
  - Courtney Jackson (WR)     -- Tennessee Titans (Arkansas State).       Yahoo "Ten" (NA)
  - Dominic Lovett (WR)       -- Detroit Lions, 2025 7th-rd pick.         Yahoo "Det" (NA)
  - Hal Presley III (WR)      -- Baylor WR; ex-Chiefs/Titans.             Yahoo "KC" (NA)
  - Joaquin Davis (WR)        -- NC Central WR; ex-Vikings/Steelers.      Yahoo "Pit" (NA)
  - Jordan Moore (WR)         -- Cincinnati Bengals (Duke).               Yahoo "Cin" (NA)
  - Joshua Simon (TE)         -- South Carolina TE; Falcons.              Yahoo "Atl" (NA)
  - Montrell Johnson Jr. (RB) -- Florida RB; Panthers.                    Yahoo "Car" (NA)
  - Israel Abanikanda (RB)    -- established NFL RB (2023 draft), not web-searched. Yahoo "Dal" (NA)
  - Jalin Hyatt (WR)          -- established NFL WR (2023 draft), not web-searched. Yahoo "NYG"
  Team discrepancies do not affect identity (name+pos unique in NFL).
  The dry run also prints existing players with the same last name and position,
  to catch an Irv/Irvin Charles style near-duplicate BEFORE anything is created.

Part 2 -- ESPN invalid_value: Jerry Jeudy receiving_tds = -0.000527648 (negative TD
projection; repo integrity check forbids it). Rejected, no value invented/clamped.

Part 3 -- ranking/conflict: standing rule, pre-season overall rank never changes
once set -> reject via repo.resolve_ranking_conflict(action='rejected'), scope='season' only.

DRY RUN by default. --apply backs up db/tracker.db first.
    python scripts/resolve_week10_review_queue.py > out_resolve_wk10_dry.txt 2>&1
    python scripts/resolve_week10_review_queue.py --apply > out_resolve_wk10_apply.txt 2>&1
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
    "Harrison Wallace III":   ("WR", "Harrison Wallace III"),
    "Terrell Jennings":       ("RB", "Terrell Jennings"),
    "AJ Henning":             ("WR", "AJ Henning"),
    "Courtney Jackson":       ("WR", "Courtney Jackson"),
    "Dominic Lovett":         ("WR", "Dominic Lovett"),
    "Hal Presley III":        ("WR", "Hal Presley III"),
    "Joaquin Davis":          ("WR", "Joaquin Davis"),
    "Jordan Moore":           ("WR", "Jordan Moore"),
    "Joshua Simon":           ("TE", "Joshua Simon"),
    "Montrell Johnson Jr.":   ("RB", "Montrell Johnson Jr."),
    "Israel Abanikanda":      ("RB", "Israel Abanikanda"),
    "Jalin Hyatt":            ("WR", "Jalin Hyatt"),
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
        near = conn.execute(
            "SELECT player_id, display_name, position FROM players WHERE position=? AND display_name LIKE ?",
            (pos, f"%{parts[-1]}%"),
        ).fetchall()
        for n in near:
            if n["player_id"] != pid:
                print(f"      same last name + position already in players: id={n['player_id']} {n['display_name']} ({n['position']})")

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

    backup = f"{DB_PATH}.bak-{datetime.date.today():%Y%m%d}-pre-wk10-review"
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
