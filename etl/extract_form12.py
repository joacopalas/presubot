import re

from etl.extract_common import (
    AMOUNT_RE,
    clean_text,
    extract_page_context,
    is_amount_str,
    make_id,
    parse_c,
)
from etl.normalize import fold


LINE_3_AMOUNTS_RE = re.compile(
    r"^(?P<before>.*)\s+"
    r"(?P<a1>" + AMOUNT_RE + r")\s+"
    r"(?P<a2>" + AMOUNT_RE + r")\s+"
    r"(?P<a3>" + AMOUNT_RE + r")\s*$"
)


# --------------------------------------------------------------------
# Parser por tabla (best effort)
# --------------------------------------------------------------------

def find_header(table):
    for i, row in enumerate(table):
        cells = [fold(clean_text(c)) for c in row]
        joined = " | ".join(cells)

        if (
            "inciso" in joined
            and ("denominac" in joined or "denomincac" in joined)
            and ("2027" in joined or "programado" in joined)
        ):
            colmap = {}

            for idx, c in enumerate(cells):
                if "fuente" in c:
                    colmap.setdefault("fuente", idx)

                if "inciso" in c and "denominac" not in c and "denomincac" not in c:
                    colmap.setdefault("inciso", idx)

                if "denominac" in c or "denomincac" in c:
                    colmap.setdefault("denominacion", idx)

                if "2025" in c or "ejecu" in c:
                    colmap.setdefault("ejecucion_2025_c", idx)

                if "2026" in c or "estim" in c:
                    colmap.setdefault("estimacion_2026_c", idx)

                if "2027" in c or "program" in c:
                    colmap.setdefault("programado_2027_c", idx)

            if "denominacion" in colmap:
                return i, colmap

    return None, None


def parse_form12_row(row, colmap, ctx, page_number):
    cells = [clean_text(c) for c in row]

    if not any(cells):
        return None

    def get(key):
        idx = colmap.get(key)
        if idx is not None and idx < len(cells):
            return cells[idx]
        return ""

    denominacion = get("denominacion")
    fuente = get("fuente")
    inciso = get("inciso")

    amounts = {}

    for key in ("ejecucion_2025_c", "estimacion_2026_c", "programado_2027_c"):
        val = get(key)
        if is_amount_str(val):
            amounts[key] = parse_c(val)

    non_amount = [c for c in cells if c and not is_amount_str(c)]
    amount_cells = [c for c in cells if is_amount_str(c)]

    if not denominacion and non_amount:
        denominacion = max(non_amount, key=len)

    if len(amount_cells) >= 3:
        if "ejecucion_2025_c" not in amounts:
            amounts["ejecucion_2025_c"] = parse_c(amount_cells[-3])
        if "estimacion_2026_c" not in amounts:
            amounts["estimacion_2026_c"] = parse_c(amount_cells[-2])
        if "programado_2027_c" not in amounts:
            amounts["programado_2027_c"] = parse_c(amount_cells[-1])

    if not denominacion or denominacion.isdigit():
        return None

    if "programado_2027_c" not in amounts:
        return None

    short_numeric = [c for c in non_amount if re.fullmatch(r"\d{1,4}", c)]

    if not inciso and short_numeric:
        inciso = short_numeric[-1]

    if not fuente and len(short_numeric) >= 2:
        fuente = short_numeric[0]
        inciso = short_numeric[1]

    fden = fold(denominacion)
    is_total = 1 if fden.startswith("total") else 0

    record = {
        "record_type": "form12_total" if is_total else "form12_item",
        "page": page_number,
        "entidad": ctx.get("entidad"),
        "jurisdiccion": ctx.get("jurisdiccion"),
        "subjurisdiccion": ctx.get("subjurisdiccion"),
        "hoja": ctx.get("hoja"),
        "fuente": fuente or None,
        "inciso": inciso or None,
        "denominacion": denominacion,
        "ejecucion_2025_c": amounts.get("ejecucion_2025_c"),
        "estimacion_2026_c": amounts.get("estimacion_2026_c"),
        "programado_2027_c": amounts.get("programado_2027_c"),
        "is_total": is_total,
        "raw": " | ".join(cells[:12]),
    }

    record["id"] = make_id(
        "form12",
        page_number,
        fuente,
        inciso,
        denominacion,
        amounts.get("programado_2027_c"),
    )

    return record


def extract_form12_from_tables(page, page_number, ctx):
    records = []

    try:
        tables = page.extract_tables()
    except Exception:
        tables = []

    for table in tables:
        if not table:
            continue

        header_idx, colmap = find_header(table)
        if header_idx is None:
            continue

        for row in table[header_idx + 1:]:
            rec = parse_form12_row(row, colmap, ctx, page_number)
            if rec:
                records.append(rec)

    return records


# --------------------------------------------------------------------
# Parser por texto (el importante para este PDF)
# --------------------------------------------------------------------

def parse_data_before(before: str, current_fuente: str | None):
    """
    Parsea el texto antes de los 3 montos.

    Casos:
      "110 - Tesoro Municipal 1 Gastos en personal"
      "2 Bienes de consumo"
      "131 - De origen municipal 3 Servicios no personales"
    """
    fuente = current_fuente
    inciso = None
    denom = None

    fm = re.match(r"^(?P<code>\d{3})\s*-\s*(?P<rest>.*)$", before)

    if fm:
        rest = fm.group("rest").strip()

        im = re.search(r"\s+(?P<inciso>\d{1,2})\s+(?P<denom>[^\d]+?)$", rest)

        if im:
            fuente_denom = rest[: im.start()].strip()
            inciso = im.group("inciso")
            denom = im.group("denom").strip()
        else:
            fuente_denom = rest
            denom = rest

        fuente = f"{fm.group('code')}- {fuente_denom}"

    else:
        im = re.match(r"^(?P<inciso>\d{1,2})\s+(?P<denom>[^\d]+?)$", before)

        if im:
            inciso = im.group("inciso")
            denom = im.group("denom").strip()
        else:
            denom = before

    return fuente, inciso, denom


def make_form12_total(before: str, amounts: list[str], ctx: dict, page_number: int, current_fuente: str | None):
    denom = clean_text(re.sub(r"(?i)^total\s*", "", before))
    fden = fold(denom)

    nivel = "total"
    fuente = None

    if fden.startswith("fuente"):
        nivel = "total_fuente"
        denom = clean_text(re.sub(r"(?i)^fuente\s*", "", denom)) or current_fuente
        fuente = current_fuente

    elif "jurisdiccion" in fden:
        nivel = "total_jurisdiccion"
        denom = clean_text(re.sub(r"(?i)^jurisdiccion\s*", "", denom))

    if not denom:
        denom = "Total"

    rec = {
        "record_type": "form12_total",
        "page": page_number,
        "entidad": ctx.get("entidad"),
        "jurisdiccion": ctx.get("jurisdiccion"),
        "subjurisdiccion": ctx.get("subjurisdiccion"),
        "hoja": ctx.get("hoja"),
        "fuente": fuente,
        "inciso": None,
        "denominacion": denom,
        "ejecucion_2025_c": parse_c(amounts[0]),
        "estimacion_2026_c": parse_c(amounts[1]),
        "programado_2027_c": parse_c(amounts[2]),
        "is_total": 1,
        "nivel": nivel,
        "raw": before,
    }

    if nivel == "total_jurisdiccion" and denom:
        rec["jurisdiccion"] = denom

    rec["id"] = make_id(
        "form12_total",
        page_number,
        nivel,
        denom,
        rec["programado_2027_c"],
    )

    return rec


def extract_form12_from_text(page_text: str, ctx: dict, page_number: int):
    records = []
    current_fuente = None

    for raw_line in page_text.splitlines():
        line = clean_text(raw_line)

        if not line:
            continue

        m = LINE_3_AMOUNTS_RE.match(line)
        if not m:
            continue

        before = clean_text(m.group("before"))
        amounts = [m.group("a1"), m.group("a2"), m.group("a3")]

        fbefore = fold(before)

        # encabezados
        if any(
            k in fbefore
            for k in (
                "fuente de financiamiento",
                "denomincacion del inciso",
                "denominacion del inciso",
                "ejecucion",
                "estimacion",
                "programado",
            )
        ):
            continue

        # totales
        if fbefore.startswith("total"):
            rec = make_form12_total(before, amounts, ctx, page_number, current_fuente)
            if rec:
                records.append(rec)
            continue

        # filas normales
        fuente, inciso, denom = parse_data_before(before, current_fuente)

        if fuente and fuente != current_fuente:
            current_fuente = fuente

        if not denom or denom.isdigit():
            continue

        rec = {
            "record_type": "form12_item",
            "page": page_number,
            "entidad": ctx.get("entidad"),
            "jurisdiccion": ctx.get("jurisdiccion"),
            "subjurisdiccion": ctx.get("subjurisdiccion"),
            "hoja": ctx.get("hoja"),
            "fuente": fuente,
            "inciso": inciso,
            "denominacion": denom,
            "ejecucion_2025_c": parse_c(amounts[0]),
            "estimacion_2026_c": parse_c(amounts[1]),
            "programado_2027_c": parse_c(amounts[2]),
            "is_total": 0,
            "raw": line,
        }

        rec["id"] = make_id(
            "form12",
            page_number,
            fuente,
            inciso,
            denom,
            rec["programado_2027_c"],
        )

        records.append(rec)

    return records


# --------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------

def extract_form12_page(page, page_number, page_text=None):
    if page_text is None:
        page_text = page.extract_text(layout=True) or page.extract_text() or ""

    ctx = extract_page_context(page_text)

    # 1) intento tabla
    records = extract_form12_from_tables(page, page_number, ctx)

    # 2) si no encontró nada, parser de texto
    if not records:
        records = extract_form12_from_text(page_text, ctx, page_number)

    return records