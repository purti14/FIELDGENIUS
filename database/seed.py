"""Seed FIELDGENIUS database (SQLite or PostgreSQL) with starter assets and playbooks."""

from __future__ import annotations

from config import Config
from database.db import connect_db, init_db

SAMPLE_ASSETS = [
    (
        "PUMP-A104",
        "Primary Cooling Water Pump",
        "Centrifugal Pump",
        "Plant Utility Bay A - Level 1",
        "FlowServe",
        "FS-CP400",
        "Continuous duty cooling loop; inspect mechanical seal and casing flange.",
    ),
    (
        "VALVE-B207",
        "High-Pressure Steam Isolation Valve",
        "Gate Valve",
        "Boiler Manifold B - Deck 2",
        "Velan",
        "VL-600G",
        "Check stem packing gland for weeping, surface rust, and bonnet bolt corrosion.",
    ),
    (
        "MTR-C312",
        "Conveyor Drive Induction Motor",
        "Electric Motor",
        "Packaging Line 3 - Drive End",
        "ABB",
        "M3BP-160MLA",
        "Verify cooling fins clear of buildup, junction box seal intact, and mounting feet crack-free.",
    ),
    (
        "HEX-D088",
        "Shell-and-Tube Heat Exchanger",
        "Heat Exchanger",
        "Process Zone D - South Rack",
        "Alfa Laval",
        "AL-ST220",
        "Monitor end-bonnet gasket seam and insulation jacketing for moisture staining.",
    ),
]

SAMPLE_KNOWLEDGE = [
    (
        "Flange Rust & Surface Corrosion Around Pump Casing",
        "Centrifugal Pump",
        "PUMP-A104",
        "rust, corrosion, orange stain, flange, weeping, oxidation, discoloration",
        "Slow mechanical seal weeping or condensation pooling along lower casing bolts.",
        "Verify seal flush line pressure, wipe and monitor weep hole over 24h, schedule gasket/seal inspection during next planned outage.",
        "Confirm lock-out/tag-out (LOTO) and depressurization before loosening flange hardware.",
        "maintenance_playbook",
    ),
    (
        "Valve Stem Packing Leak & Mineral Buildup",
        "Gate Valve",
        "VALVE-B207",
        "steam, crust, scale, packing leak, corrosion, bonnet, weeping",
        "Degraded graphite packing rings caused by thermal cycling on steam isolation service.",
        "Log leak severity with current photo; schedule controlled gland follower adjustment or repacking during shutdown.",
        "High-temperature steam hazard — do NOT tighten gland bolts under live unverified pressure without thermal PPE.",
        "maintenance_playbook",
    ),
    (
        "Hairline Crack Indicator on Motor Mounting Foot",
        "Electric Motor",
        "MTR-C312",
        "crack, fracture, vibration, mounting foot, baseplate, misalignment, linear edge",
        "Soft-foot condition or excessive drive vibration fatiguing cast housing.",
        "Perform visual close-up comparison against prior photo, verify anchor bolt torque, and request ultrasonic/dye-penetrant NDT confirmation.",
        "Isolate electrical supply before physical contact with coupling guard or motor base.",
        "reliability_engineering",
    ),
    (
        "Insulation Jacketing Moisture Staining & Under-Insulation Corrosion Risk",
        "Heat Exchanger",
        "HEX-D088",
        "stain, discoloration, damp, rust streak, jacket seam, CUI, moisture",
        "Failed weatherproofing caulk along upper cladding seam allowing water ingress.",
        "Document stain boundary with photo comparison, schedule cladding reseal, and flag for Corrosion Under Insulation (CUI) thickness check.",
        "Verify surface temperature before touching exposed piping or shell nozzles.",
        "inspection_standard",
    ),
]


def seed_workspace_defaults(conn, workspace_id: int | None = None) -> dict[str, int]:
    """Seed starter assets and maintenance playbooks into a workspace (or global NULL workspace)."""
    inserted_assets = 0
    inserted_knowledge = 0

    for asset in SAMPLE_ASSETS:
        tag = asset[0]
        if workspace_id is None:
            exists = conn.execute(
                "SELECT id FROM assets WHERE workspace_id IS NULL AND UPPER(asset_tag) = ?",
                (tag,),
            ).fetchone()
        else:
            exists = conn.execute(
                "SELECT id FROM assets WHERE workspace_id = ? AND UPPER(asset_tag) = ?",
                (workspace_id, tag),
            ).fetchone()
        if exists:
            continue
        conn.execute(
            """
            INSERT INTO assets
                (workspace_id, asset_tag, name, category, location, manufacturer, model_number, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (workspace_id, *asset),
        )
        inserted_assets += 1

    if workspace_id is None:
        existing_knowledge = conn.execute(
            "SELECT COUNT(*) AS cnt FROM knowledge_entries WHERE workspace_id IS NULL"
        ).fetchone()["cnt"]
    else:
        existing_knowledge = conn.execute(
            "SELECT COUNT(*) AS cnt FROM knowledge_entries WHERE workspace_id = ?",
            (workspace_id,),
        ).fetchone()["cnt"]

    if existing_knowledge == 0:
        for entry in SAMPLE_KNOWLEDGE:
            conn.execute(
                """
                INSERT INTO knowledge_entries
                    (workspace_id, title, asset_category, asset_tag, symptom_keywords,
                     probable_cause, recommended_action, safety_precautions, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (workspace_id, *entry),
            )
            inserted_knowledge += 1

    return {"inserted_assets": inserted_assets, "inserted_knowledge": inserted_knowledge}


def seed_database() -> dict[str, int]:
    """Initialize database and idempotently insert starter assets and knowledge entries."""
    Config.ensure_directories()
    init_db()

    conn = connect_db()
    try:
        added = seed_workspace_defaults(conn, workspace_id=None)
        conn.commit()
        totals = {
            "inserted_assets": added["inserted_assets"],
            "inserted_knowledge": added["inserted_knowledge"],
            "total_assets": conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0],
            "total_knowledge": conn.execute("SELECT COUNT(*) FROM knowledge_entries").fetchone()[0],
        }
        return totals
    finally:
        conn.close()


if __name__ == "__main__":
    summary = seed_database()
    target = "PostgreSQL (DATABASE_URL)" if Config.is_postgres() else str(Config.DATABASE_PATH)
    print(f"FIELDGENIUS database ready at: {target}")
    print(
        f"Assets: {summary['total_assets']} (added {summary['inserted_assets']}) | "
        f"Knowledge entries: {summary['total_knowledge']} (added {summary['inserted_knowledge']})"
    )
