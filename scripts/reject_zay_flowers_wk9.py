"""
Rejects the one pending Week 9 ESPN review item: Zay Flowers projected
receiving_tds = -0.05282361 (proposed_id=81201), a negative projection that
is outside the rounding tolerance, rejected by Justin's decision 2026-11-10.

Guards: only acts if proposed_id=81201 is still pending and still matches the
expected player, stat and value. Otherwise prints why and writes nothing.

Run from anywhere:
    python scripts/reject_zay_flowers_wk9.py > out_reject_zay_wk9.txt 2>&1
"""
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from db.database import get_conn  # noqa: E402
from ingestion import pipeline  # noqa: E402

DB_PATH = os.path.join(REPO_ROOT, "db", "tracker.db")
PROPOSED_ID = 81201
EXPECTED_NAME = "Zay Flowers"
EXPECTED_STAT = "receiving_tds"
EXPECTED_VALUE = -0.05282361


def main():
    conn = get_conn(DB_PATH)
    row = conn.execute(
        """SELECT po.proposed_id, po.extracted_player_name, po.stat_name, po.stat_value, ri.status
           FROM proposed_observations po
           JOIN review_items ri ON ri.entity_type='proposed_observation' AND ri.entity_id=po.proposed_id
           WHERE po.proposed_id=?""",
        (PROPOSED_ID,),
    ).fetchone()
    if not row:
        print(f"[FAIL] proposed_id={PROPOSED_ID} not found. Nothing written.")
        conn.close()
        return
    if row["status"] != "pending":
        print(f"[SKIP] proposed_id={PROPOSED_ID} is already '{row['status']}'. Nothing written.")
        conn.close()
        return
    if (row["extracted_player_name"] != EXPECTED_NAME or row["stat_name"] != EXPECTED_STAT
            or row["stat_value"] is None or abs(row["stat_value"] - EXPECTED_VALUE) > 1e-9):
        print(f"[FAIL] proposed_id={PROPOSED_ID} does not match expected row "
              f"({row['extracted_player_name']} {row['stat_name']}={row['stat_value']}). Nothing written.")
        conn.close()
        return

    try:
        pipeline.reject_proposed_observation(
            conn, PROPOSED_ID,
            reason="Zay Flowers receiving_tds projection negative (-0.0528), outside rounding tolerance; rejected by Justin's decision, not clamped")
        conn.commit()
        print(f"Rejected proposed_id={PROPOSED_ID} ({EXPECTED_NAME} {EXPECTED_STAT}={EXPECTED_VALUE}).")
    except ValueError as e:
        print(f"[FAIL] proposed_id={PROPOSED_ID}: {e}")

    remaining = conn.execute("SELECT COUNT(*) c FROM review_items WHERE status='pending'").fetchone()["c"]
    print(f"Remaining pending review items (all sources): {remaining}")
    conn.close()


if __name__ == "__main__":
    main()
