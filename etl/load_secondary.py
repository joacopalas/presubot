import argparse
import json
import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS form12_resumen (
    id TEXT PRIMARY KEY,
    page INTEGER,
    entidad TEXT,
    jurisdiccion TEXT,
    subjurisdiccion TEXT,
    hoja TEXT,
    fuente TEXT,
    inciso TEXT,
    denominacion TEXT,
    ejecucion_2025_c INTEGER,
    estimacion_2026_c INTEGER,
    programado_2027_c INTEGER,
    is_total INTEGER,
    raw TEXT
);

CREATE TABLE IF NOT EXISTS gasto_jurisdiccion (
    id TEXT PRIMARY KEY,
    page INTEGER,
    entidad TEXT,
    jurisdiccion TEXT,
    subjurisdiccion TEXT,
    hoja TEXT,
    programa TEXT,
    fuente TEXT,
    codigo TEXT,
    denominacion TEXT,
    nivel TEXT,
    is_total INTEGER,
    credito_original_c INTEGER,
    raw TEXT
);

CREATE INDEX IF NOT EXISTS idx_form12_entidad ON form12_resumen(entidad);
CREATE INDEX IF NOT EXISTS idx_gastos_entidad ON gasto_jurisdiccion(entidad);
CREATE INDEX IF NOT EXISTS idx_gastos_nivel ON gasto_jurisdiccion(nivel);
CREATE INDEX IF NOT EXISTS idx_gastos_programa ON gasto_jurisdiccion(programa);
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/presupuesto2027.db")
    ap.add_argument("--form12", default="data/extracted/form12_records.jsonl")
    ap.add_argument("--gastos", default="data/extracted/gastos_jurisdiccion_records.jsonl")
    args = ap.parse_args()

    db = Path(args.db)
    db.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db)
    conn.executescript(SCHEMA)

    conn.execute("DELETE FROM form12_resumen")
    conn.execute("DELETE FROM gasto_jurisdiccion")

    # ---------------- Form.12 ----------------
    form12_path = Path(args.form12)
    n_form12 = 0

    if form12_path.exists():
        with form12_path.open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)

                conn.execute(
                    """
                    INSERT OR REPLACE INTO form12_resumen VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        r.get("id"),
                        r.get("page"),
                        r.get("entidad"),
                        r.get("jurisdiccion"),
                        r.get("subjurisdiccion"),
                        r.get("hoja"),
                        r.get("fuente"),
                        r.get("inciso"),
                        r.get("denominacion"),
                        r.get("ejecucion_2025_c"),
                        r.get("estimacion_2026_c"),
                        r.get("programado_2027_c"),
                        r.get("is_total", 0),
                        r.get("raw"),
                    ),
                )

                n_form12 += 1

    # ---------------- gastos_jurisdiccion ----------------
    gastos_path = Path(args.gastos)
    n_gastos = 0

    if gastos_path.exists():
        with gastos_path.open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)

                conn.execute(
                    """
                    INSERT OR REPLACE INTO gasto_jurisdiccion VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        r.get("id"),
                        r.get("page"),
                        r.get("entidad"),
                        r.get("jurisdiccion"),
                        r.get("subjurisdiccion"),
                        r.get("hoja"),
                        r.get("programa"),
                        r.get("fuente"),
                        r.get("codigo"),
                        r.get("denominacion"),
                        r.get("nivel"),
                        r.get("is_total", 0),
                        r.get("credito_original_c"),
                        r.get("raw"),
                    ),
                )

                n_gastos += 1

    conn.commit()

    print(f"Form.12 cargados: {n_form12}")
    print(f"Gastos jurisdicción cargados: {n_gastos}")
    print(f"DB: {db}")

    # validación rápida
    total_form12 = conn.execute(
        "SELECT SUM(programado_2027_c) FROM form12_resumen WHERE is_total = 0"
    ).fetchone()[0]

    total_gastos_objeto = conn.execute(
        "SELECT SUM(credito_original_c) FROM gasto_jurisdiccion WHERE nivel = 'objeto'"
    ).fetchone()[0]

    total_gastos_jurisdiccion = conn.execute(
        "SELECT SUM(credito_original_c) FROM gasto_jurisdiccion WHERE nivel = 'total_jurisdiccion'"
    ).fetchone()[0]

    if total_form12:
        print(f"\nForm.12 programado 2027 (no totales): ${total_form12/100:,.2f}")

    if total_gastos_objeto:
        print(f"Gastos por objeto (no totales): ${total_gastos_objeto/100:,.2f}")

    if total_gastos_jurisdiccion:
        print(f"Totales de jurisdicción detectados: ${total_gastos_jurisdiccion/100:,.2f}")

    conn.close()


if __name__ == "__main__":
    main()