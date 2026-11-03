"""
Resolves the two held Will Sheppard (WR) Yahoo ranking rows (review queue, 2026-10-23).

Team verification (2026-10-23): Packers waived him in final cuts 8/30-31/2026; Miami Dolphins
signed him to the PRACTICE SQUAD 9/1/2026 (miamidolphins.com, ProFootballRumors, FantasyNerds,
CBS Sports player news). Razzball (updated 10/23) lists him as Miami WR. Yahoo "Mia" is correct;
Rotowire's GB header was stale. Season start: GB in camp/preseason, Miami PS from 9/1 (before Week 1).
Same player, one identity -> create once, accept both rows.

DRY RUN by default; --apply backs up db/tracker.db first.
    python scripts/resolve_sheppard_review.py            (dry run)
    python scripts/resolve_sheppard_review.py --apply
"""
import datetime, os, shutil, sys
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
from db.database import get_conn
from db import repository as repo
from ingestion import pipeline
DB_PATH = os.path.join(REPO_ROOT, "db", "tracker.db")
apply = "--apply" in sys.argv
conn = get_conn(DB_PATH)
rows = conn.execute("""SELECT po.proposed_id, po.stat_name, po.scope, po.stat_value FROM proposed_observations po
  JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
  WHERE ri.status='pending' AND ri.reason='player_not_found' AND po.extracted_player_name='Will Sheppard'""").fetchall()
print("MODE:", "APPLY" if apply else "DRY RUN"); print("rows:", [tuple(r) for r in rows])
pid, mt = repo.resolve_player(conn, "Will Sheppard", "WR"); print("resolve_player:", pid, mt)
if apply:
    if mt not in ("none", "exact") or len(rows) != 2:
        print("[ABORT] unexpected state"); sys.exit(1)
    if os.environ.get("NO_BACKUP") != "1":
        b = f"{DB_PATH}.bak-{datetime.date.today():%Y%m%d}-pre-sheppard"; shutil.copy2(DB_PATH, b); print("Backup:", b)
    if mt == "none": pid = repo.create_player(conn, "Will Sheppard", "WR")
    conn.commit()
    for r in rows:
        pipeline.accept_proposed_observation(conn, r["proposed_id"], player_id_override=pid)
    conn.commit()
    print("player_id:", pid, "accepted:", len(rows))
    print("pending review items left:", conn.execute("SELECT COUNT(*) c FROM review_items WHERE status='pending'").fetchone()["c"])
conn.close()
