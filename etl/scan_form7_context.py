import argparse
import json
import re
from pathlib import Path

import pymupdf

from etl.normalize import fold
from etl.amounts import parse_amount, to_hundredths

# Monto bien formado: siempre termina en ",XX"
AMOUNT = r"\d{1,3}(?:\.\d{3})*,\d{2}"

# Límite de ítem: partida + fuente
ITEM_BOUNDARY_RE = re.compile(r"(?<![\d.])(?=\d\.\d\.\d\.\d{5}\s+\d{3}\s)")

# Ítem: partida fuente <texto> precio cantidad costo  (los 3 últimos montos)
ITEM_RE = re.compile(
    r"^\s*(?P<partida>\d\.\d\.\d\.\d{5})\s+(?P<fuente>\d{3})\s+"
    r"(?P<mid>.*)"
    r"(?P<precio>" + AMOUNT + r")\s+"
    r"(?P<cantidad>" + AMOUNT + r")\s+"
    r"(?P<costo>" + AMOUNT + r")",
    re.S,
)

STOP_RE = re.compile(r"(Total|Firma y Sello|Hoja:|FORM\.|R\.A\.F\.A\.M\.)", re.I)
FORM_LABEL_RE = re.compile(r"\bform\.?\s*(\d{1,2})\b", re.I)

# contexto
HOJA_RE = re.compile(r"Hoja:\s*(\d+)\s*de\s*(\d+)", re.I)
FECHA_RE = re.compile(r"Fecha de Registro:\s*(\d{2}/\d{2}/\d{4}\s*\d{2}:\d{2})", re.I)
JUR_CODES_RE = re.compile(r"(11\d{8})-\s*([^\d\n][^\n]*?)(?=\s*11\d{8}-|\s*$)")
CAT_PROG_RE = re.compile(r"(\d{2}\.\d{2}\.\d{2})-\s*([^\n]+)")
PROGRAMA_RE = re.compile(r"(?m)^\s*(\d{1,2})-\s+(.+?)\s+(\d{4})\s*$")
UNIT_RE = re.compile(
    r"\s+(PROV ANU|ALQMEN S|C/U|Hs\.|ABMEN|SERV|UN|L|m2|Kg|MES|Copia|PAQ|RL|TAM|BD|caja|m|PROV|ANU)$",
    re.I,
)


def detect_entity(text: str):
    f = fold(text)
    if "emvial" in f or "vialidad y alumbrado" in f: return "EMVIAL"
    if "emsur" in f or "e.m.s.ur" in f or "servicios urbanos" in f or "enosur" in f: return "EMSUr"
    if "emder" in f or "deportes y recreacion" in f: return "EMDER"
    if "emtury" in f or "emturyc" in f or "turismo" in f: return "EMTURYC"
    if "honorable concejo" in f or "h.c.d" in f: return "HCD"
    if "departamento ejecutivo" in f or "municipalidad de gral" in f: return "Departamento Ejecutivo"
    return None


def extract_context(text: str) -> dict:
    ctx = {
        "entidad": detect_entity(text),
        "hoja": None, "fecha_registro": None,
        "jurisdiccion": None, "subjurisdiccion": None,
        "programa": None, "cat_programatica": None,
    }
    m = HOJA_RE.search(text)
    if m: ctx["hoja"] = f"{m.group(1)} de {m.group(2)}"
    m = FECHA_RE.search(text)
    if m: ctx["fecha_registro"] = m.group(1).strip()
    codes = JUR_CODES_RE.findall(text)
    if len(codes) >= 1: ctx["jurisdiccion"] = f"{codes[0][0]}- {codes[0][1].strip()}"
    if len(codes) >= 2: ctx["subjurisdiccion"] = f"{codes[1][0]}- {codes[1][1].strip()}"
    m = CAT_PROG_RE.search(text)
    if m: ctx["cat_programatica"] = f"{m.group(1)}- {m.group(2).strip()}"
    m = PROGRAMA_RE.search(text)
    if m: ctx["programa"] = f"{m.group(1)}- {m.group(2).strip()}"
    return ctx


def split_unit(mid: str):
    mid = re.sub(r"\s+", " ", mid).strip()
    m = UNIT_RE.search(mid)
    if m:
        return mid[: m.start()].strip(), m.group(1).strip()
    return mid, None


def extract_items(page_text: str):
    for chunk in ITEM_BOUNDARY_RE.split(page_text):
        chunk = chunk.strip()
        if not chunk:
            continue
        # cortar en Total/Firma/Hoja para no comerse el pie de página
        chunk = STOP_RE.split(chunk)[0]
        m = ITEM_RE.match(chunk)
        if not m:
            continue
        desc, unidad = split_unit(m.group("mid"))
        try:
            precio_c = to_hundredths(parse_amount(m.group("precio")))
            cantidad_c = to_hundredths(parse_amount(m.group("cantidad")))
            costo_c = to_hundredths(parse_amount(m.group("costo")))
        except Exception:
            continue
        yield {
            "partida": m.group("partida"),
            "fuente": m.group("fuente"),
            "descripcion": desc,
            "unidad_medida": unidad,
            "precio_c": precio_c,
            "cantidad_c": cantidad_c,
            "costo_c": costo_c,
        }


def is_form7(text: str) -> bool:
    # etiqueta literal Form. 7 o la frase del formulario
    for m in FORM_LABEL_RE.finditer(text):
        if m.group(1) == "7":
            return True
    f = fold(text)
    return "anual de compras" in f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-pages", type=int, default=None)
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(args.pdf)
    total = len(doc)
    limit = total if not args.max_pages else min(args.max_pages, total)
    print(f"Páginas: {total}, procesando: {limit}")

    records = []
    form7_pages = 0
    pages_with_items = 0

    for i in range(limit):
        page = doc.load_page(i)
        text = page.get_text("text")
        if not text or not is_form7(text):
            continue

        form7_pages += 1
        ctx = extract_context(text)
        page_items = list(extract_items(text))
        if page_items:
            pages_with_items += 1

        for it in page_items:
            records.append({"page": i + 1, "record_type": "form7_item", **ctx, **it})

        if (i + 1) % 100 == 0:
            print(f"  ...{i+1}/{limit}  form7={form7_pages} items={len(records)}")

    with out.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\nPáginas detectadas como Form.7: {form7_pages}")
    print(f"Páginas Form.7 con ítems: {pages_with_items}")
    print(f"Items con contexto: {len(records)}")
    print(f"Salida: {out}")


if __name__ == "__main__":
    main()