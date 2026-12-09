import argparse
import json
from pathlib import Path

import pdfplumber

from etl.extract_form12 import extract_form12_page
from etl.extract_gastos_jurisdiccion import extract_gastos_jurisdiccion_page
from etl.normalize import fold
import re

from etl.extract_common import clean_text
from etl.normalize import fold


def compact_fold(text: str) -> str:
    """
    Normaliza texto para búsqueda dura:
    - colapsa espacios
    - quita acentos/mojibake vía fold
    - elimina todos los espacios
    """
    return re.sub(r"\s+", "", fold(clean_text(text)))


def text_is_form12(text: str) -> bool:
    c = compact_fold(text)
    return (
        "resumendelpresupuestodegastosporinciso" in c
        or "form.12" in c
    )


def text_is_gastos_jurisdiccion(text: str) -> bool:
    c = compact_fold(text)
    return (
        "presupuestodegastosporjurisdiccion" in c
        or (
            "presupuestodegastos" in c
            and "jurisdiccion" in c
            and "estructuraprogramatica" in c
        )
    )

def dump_form12_debug(page, debug_dir: Path, page_number: int):
    debug_dir.mkdir(parents=True, exist_ok=True)

    lines = []

    try:
        tables = page.extract_tables()
        for ti, table in enumerate(tables):
            lines.append(f"TABLE {ti}")
            for row in table:
                lines.append(str(row))
            lines.append("")
    except Exception as e:
        lines.append(f"TABLE ERROR: {e}")

    try:
        text = page.extract_text(layout=True) or page.extract_text() or ""
    except Exception:
        text = ""

    lines.append("TEXT:")
    lines.append(text)

    out = debug_dir / f"form12_page_{page_number:04d}.txt"
    out.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--classification", default="data/pages_classification.jsonl")
    ap.add_argument("--out-dir", default="data/extracted")
    ap.add_argument("--types", default="form12,gastos")
    ap.add_argument("--scan-all", action="store_true")
    ap.add_argument("--debug-dir", default="data/debug_extractors")
    ap.add_argument("--max-pages", type=int, default=None)
    args = ap.parse_args()

    types = set(args.types.split(","))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    form12_out = out_dir / "form12_records.jsonl"
    gastos_out = out_dir / "gastos_jurisdiccion_records.jsonl"

    classification = {}

    if not args.scan_all:
        with open(args.classification, encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                classification[row["page"]] = row

    form12_records = []
    gastos_records = []

    with pdfplumber.open(args.pdf) as pdf:
        total_pages = len(pdf.pages)
        limit = total_pages if not args.max_pages else min(args.max_pages, total_pages)

        print(f"Páginas totales: {total_pages}, procesando: {limit}")

        for page_number in range(1, limit + 1):
            page = pdf.pages[page_number - 1]

            try:
                text = page.extract_text(layout=True) or page.extract_text() or ""
            except Exception:
                text = ""

            if not text.strip():
                continue

            # ---------------- Form.12 ----------------
            if "form12" in types:
                should = False

                if args.scan_all:
                    should = text_is_form12(text)
                else:
                    row = classification.get(page_number, {})
                    should = (
                        row.get("primary") == "form12_resumen_inciso"
                        or "form12_resumen_inciso" in row.get("types", [])
                    )

                if should:
                    recs = extract_form12_page(page, page_number, text)

                    if not recs:
                        dump_form12_debug(page, Path(args.debug_dir), page_number)

                    form12_records.extend(recs)

            # ---------------- gastos_jurisdiccion ----------------
            if "gastos" in types:
                should = False

                if args.scan_all:
                    should = text_is_gastos_jurisdiccion(text)
                else:
                    row = classification.get(page_number, {})
                    should = (
                        row.get("primary") == "gastos_jurisdiccion"
                        or "gastos_jurisdiccion" in row.get("types", [])
                    )

                if should:
                    recs = extract_gastos_jurisdiccion_page(page, page_number, text)
                    gastos_records.extend(recs)

            if page_number % 100 == 0:
                print(
                    f"  ...{page_number}/{limit} | "
                    f"form12={len(form12_records)} | "
                    f"gastos={len(gastos_records)}"
                )

    with form12_out.open("w", encoding="utf-8") as f:
        for r in form12_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with gastos_out.open("w", encoding="utf-8") as f:
        for r in gastos_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\nForm.12 records: {len(form12_records)}")
    print(f"Salida: {form12_out}")

    print(f"\nGastos jurisdicción records: {len(gastos_records)}")
    print(f"Salida: {gastos_out}")

    if form12_records:
        print("\nMuestra Form.12:")
        for r in form12_records[:3]:
            print(
                f"  p{r['page']:>4} "
                f"{(r['entidad'] or 'N/A')[:18]:18} "
                f"{(r['inciso'] or ''):>4} "
                f"{r['denominacion'][:45]:45} "
                f"prog2027={(r['programado_2027_c'] or 0)/100:,.2f}"
            )

    if gastos_records:
        print("\nMuestra gastos_jurisdiccion:")
        for r in gastos_records[:5]:
            print(
                f"  p{r['page']:>4} "
                f"{(r['entidad'] or 'N/A')[:18]:18} "
                f"{(r['codigo'] or 'TOTAL'):10} "
                f"{r['denominacion'][:45]:45} "
                f"{r['credito_original_c']/100:,.2f}"
            )


if __name__ == "__main__":
    main()