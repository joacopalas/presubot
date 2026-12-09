import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pdfplumber

from etl.normalize import fold, detect_entity

FORM_LABEL_RE = re.compile(r"\bform\.?\s*(\d{1,2})\b", re.I)

FORM_MAP = {
    "1": "form1_politica",
    "2": "form2_recursos",
    "3": "form3_estructura",
    "4": "form4_descripcion",
    "5": "form5_metas",
    "6": "form6_rrhh",
    "7": "form7_compras",
    "8": "form8_prog_fisica",
    "9": "form9_prog_financiera",
    "10": "form10_deuda",
    "11": "form11_transferencias",
    "12": "form12_resumen_inciso",
}

# listados que NO tienen etiqueta "Form. N"
LISTADO_PATTERNS = {
    "gastos_jurisdiccion":  ["por jurisdiccion, estructura programatica", "presupuesto de gastos por jurisdiccion"],
    "gastos_objeto":        ["presupuesto de gastos por objeto", "gastos por objeto"],
    "gastos_finalidad":     ["finalidad y funcion"],
    "gastos_caracter":      ["presupuesto de gastos por caracter economico"],
    "recursos_caracter":    ["calculo de recursos por caracter economico"],
    "recursos_rubro":       ["calculo de recursos por rubro"],
    "recursos_procedencia": ["calculo de recursos por procedencia"],
    "cuenta_ahorro":        ["cuenta ahorro inversion"],
    "gastos_genero":        ["perspectiva de genero"],
}


def classify(text: str):
    folded = fold(text)
    labels = []

    # 1) etiqueta literal Form. N (primario)
    form_nums = {m.group(1) for m in FORM_LABEL_RE.finditer(text)}
    for num in sorted(form_nums, key=lambda x: int(x)):
        if num in FORM_MAP:
            labels.append(FORM_MAP[num])

    # 2) listados (secundario)
    for ptype, markers in LISTADO_PATTERNS.items():
        if any(mk in folded for mk in markers):
            labels.append(ptype)

    # de-dup preservando orden
    seen = set()
    ordered = []
    for l in labels:
        if l not in seen:
            seen.add(l)
            ordered.append(l)

    return ordered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default="data/pages_classification.jsonl")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--verify", type=int, default=0,
                    help="imprimir detalle de las N primeras desconocidas")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    type_counter = Counter()
    entity_counter = Counter()
    rows = []

    with pdfplumber.open(args.pdf) as pdf:
        total = len(pdf.pages)
        limit = total if not args.max_pages else min(args.max_pages, total)
        print(f"Páginas: {total}, procesando: {limit}")

        for i, page in enumerate(pdf.pages[:limit], start=1):
            try:
                text = page.extract_text(layout=True) or page.extract_text() or ""
            except Exception:
                text = ""
            try:
                n_tables = len(page.find_tables())
            except Exception:
                n_tables = 0

            types = classify(text)
            primary = types[0] if types else "desconocida"
            entidad = detect_entity(fold(text))

            type_counter[primary] += 1
            if entidad:
                entity_counter[entidad] += 1

            rows.append({
                "page": i,
                "primary": primary,
                "types": types,
                "has_table": n_tables > 0,
                "n_tables": n_tables,
                "entidad": entidad,
                "chars": len(text),
            })

            if i % 100 == 0:
                print(f"  ...{i}/{limit}")

    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print("\n=== Distribución por tipo primario ===")
    for ptype, cnt in type_counter.most_common():
        print(f"  {ptype:28} {cnt:5}")

    print("\n=== Por entidad ===")
    for ent, cnt in entity_counter.most_common():
        print(f"  {ent:24} {cnt:5}")

    desconocidas = [r["page"] for r in rows if r["primary"] == "desconocida"]
    print(f"\nDesconocidas: {len(desconocidas)}")

    if args.verify and desconocidas:
        print(f"\n=== Verificación: primeras {args.verify} desconocidas ===")
        with pdfplumber.open(args.pdf) as pdf:
            for p in desconocidas[: args.verify]:
                text = pdf.pages[p - 1].extract_text(layout=True) or ""
                snippet = " ".join(text.split())[:160]
                print(f"  pág {p}: {snippet}")

    print(f"\nSalida: {out}")


if __name__ == "__main__":
    main()