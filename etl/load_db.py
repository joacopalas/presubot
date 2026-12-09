import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS form7_items (
    id              TEXT PRIMARY KEY,
    page            INTEGER,
    entidad         TEXT,
    jurisdiccion    TEXT,
    subjurisdiccion TEXT,
    programa        TEXT,
    cat_programatica TEXT,
    hoja            TEXT,
    fecha_registro  TEXT,
    partida         TEXT,
    fuente          TEXT,
    descripcion     TEXT,
    unidad_medida   TEXT,
    precio_c        INTEGER,
    cantidad_c      INTEGER,
    costo_c         INTEGER
);

CREATE INDEX IF NOT EXISTS idx_entidad ON form7_items(entidad);
CREATE INDEX IF NOT EXISTS idx_programa ON form7_items(programa);
CREATE INDEX IF NOT EXISTS idx_partida ON form7_items(partida);
"""


def make_id(item: dict) -> str:
    key = "|".join(str(item.get(k, "") or "") for k in [
        "partida", "fuente", "descripcion", "costo_c",
        "cat_programatica", "entidad",
    ])
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--db", default="data/presupuesto2027.db")
    args = ap.parse_args()

    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    conn.execute("DELETE FROM form7_items")  # recarga limpia

    items = []
    with open(args.inp, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                items.append(json.loads(line))

    rows = []
    for it in items:
        item_id = make_id(it)
        rows.append((
            item_id,
            it.get("page"),
            it.get("entidad"),
            it.get("jurisdiccion"),
            it.get("subjurisdiccion"),
            it.get("programa"),
            it.get("cat_programatica"),
            it.get("hoja"),
            it.get("fecha_registro"),
            it.get("partida"),
            it.get("fuente"),
            it.get("descripcion"),
            it.get("unidad_medida"),
            it.get("precio_c", 0),
            it.get("cantidad_c", 0),
            it.get("costo_c", 0),
        ))

    conn.executemany(
        "INSERT OR REPLACE INTO form7_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.commit()

    # verificación rápida
    total = conn.execute("SELECT SUM(costo_c) FROM form7_items").fetchone()[0]
    count = conn.execute("SELECT COUNT(*) FROM form7_items").fetchone()[0]
    entidades = conn.execute(
        "SELECT entidad, SUM(costo_c) FROM form7_items GROUP BY entidad ORDER BY SUM(costo_c) DESC"
    ).fetchall()

    print(f"Items cargados: {count}")
    print(f"Costo total: ${total/100:,.2f}")
    print(f"\nPor entidad:")
    for ent, cost in entidades:
        print(f"  {ent or 'N/A':30} ${cost/100:>18,.2f}")

    conn.close()
    print(f"\nDB: {db_path}")


if __name__ == "__main__":
    main()