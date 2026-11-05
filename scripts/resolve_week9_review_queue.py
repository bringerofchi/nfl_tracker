"""
Resolves the Week 9 (2026-11-05) review queue.

Part 1 -- player_not_found (11 Yahoo-only names + Van Jefferson on ESPN and Yahoo).
Identities (name + position) confirmed 2026-11-05 via web search (Rotowire / CBS /
team sites / ESPN), cross-checked against the team Yahoo prints. create_player
stores name + position only, so team is not written:
  - Amar Johnson (RB)        -- LA Chargers practice squad.            Yahoo "LAC"
  - Carter Runyon (TE)       -- Las Vegas Raiders (ex-Towson).         Yahoo "LV"
  - Curtis Samuel (WR)       -- veteran WR; Yahoo "Buf" (NA tag).      NOTE: search shows a Bills release report
  - Gregory Desrosiers (RB)  -- Memphis UDFA, NY Giants (Giants.com).  Yahoo "NYG"
  - Irvin Charles (WR)       -- Seahawks (acquired from Jets).         Yahoo "Sea"
  - James Mitchell (TE)      -- Cowboys practice squad (9/4/2026).     Yahoo "Dal" (NA)
  - Jaren Kanak (TE)         -- Tennessee Titans, 2026 7th-rd pick.    Yahoo "Ten" (IR)
  - John FitzPatrick (TE)    -- veteran TE (ex-Packers); Yahoo "Cle" (NA).
  - Kendall Milton (RB)      -- Cincinnati Bengals.                    Yahoo "Cin" (NA)
  - Robert Henry Jr. (RB)    -- 2026 UDFA; Commanders -> Seahawks 10/6. Yahoo "Was"
  - Van Jefferson (WR)       -- Washington Commanders.                 Yahoo "Was" / ESPN
  - Zay Jones (WR)           -- veteran WR; Yahoo "Ari" (NA).
  Team discrepancies noted above do not affect identity (name+pos unique in NFL).

Part 2 -- ESPN invalid_value: Zay Flowers receiving_tds = -0.0530 (negative TD
projection; repo integrity check forbids it). Rejected, no value invented/clamped.

Part 3 -- ranking/conflict: standing rule, pre-season overall rank never changes
once set -> reject via repo.resolve_ranking_conflict(action='rejected'), scope='season' only.

DRY RUN by default. --apply backs up db/tracker.db first.
    python scripts/resolve_week9_review_queue.py > out_resolve_wk9_dry.txt 2>&1
    python scripts/resolve_week9_review_queue.py --apply > out_resolve_wk9_apply.txt 2>&1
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
    "Amar Johnson":       ("RB", "Amar Johnson"),
    "Carter Runyon":      ("TE", "Carter Runyon"),
    "Curtis Samuel":      ("WR", "Curtis Samuel"),
    "Gregory Desrosiers": ("RB", "Gregory Desrosiers"),
    "Irvin Charles":      ("WR", "Irvin Charles"),
    "James Mitchell":     ("TE", "James Mitchell"),
    "Jaren Kanak":        ("TE", "Jaren Kanak"),
    "John FitzPatrick":   ("TE", "John FitzPatrick"),
    "Kendall Milton":     ("RB", "Kendall Milton"),
    "Robert Henry Jr.":   ("RB", "Robert Henry Jr."),
    "Van Jefferson":      ("WR", "Van Jefferson"),
    "Zay Jones":          ("WR", "Zay Jones"),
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

    backup = f"{DB_PATH}.bak-{datetime.date.today():%Y%m%d}-pre-wk9-review"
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
