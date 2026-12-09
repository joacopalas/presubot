import re

from etl.extract_common import (
    AMOUNT_FIND_RE,
    clean_text,
    extract_page_context,
    make_id,
    parse_c,
)
from etl.normalize import fold


# --------------------------------------------------------------------
# Regex corregidos
# --------------------------------------------------------------------

# Códigos de objeto: 3.0.0.0- Servicios no personales
OBJECT_START_RE = re.compile(
    r"(?<![\d.])(?P<code>\d\.\d\.\d\.\d)-\s+"
)

# Boundary para cortar en el próximo código o Total
NEXT_BOUNDARY_RE = re.compile(
    r"(?<![\d.])(?=\d\.\d\.\d\.\d-\s)"
    r"|(?=\bTotal\b)"
    r"|(?=Filtro aplicado)"
    r"|(?=R\.A\.F\.A\.M\.)"
    r"|(?=PRESUPUESTO DE GASTOS)"
    r"|(?=Firma y Sello)",
    re.I,
)

PROGRAM_RE = re.compile(
    r"(?P<code>\d{2})-\s+"
    r"(?P<denom>[^\d]{3,120}?)"
    r"(?=\s+(?:(?:\d{2,3}-)|\d\.\d\.\d\.\d|Total\b|Filtro aplicado|R\.A\.F\.A\.M\.|Firma y Sello|$))",
    re.I,
)

FUENTE_RE = re.compile(
    r"(?P<code>\d{3})-\s+"
    r"(?P<denom>[^\d]{3,120}?)"
    r"(?=\s+(?:(?:\d{2,3}-)|\d\.\d\.\d\.\d|Total\b|Filtro aplicado|R\.A\.F\.A\.M\.|Firma y Sello|$))",
    re.I,
)

STOP_RE = re.compile(
    r"(Filtro aplicado|R\.A\.F\.A\.M\.|Hoja:|PRESUPUESTO DE GASTOS|Form\.?\s*\d+|Firma y Sello)",
    re.I,
)


# --------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------

def normalize_total_words(text: str) -> str:
    return re.sub(r"(?i)\bT\s*o\s*t\s*a\s*l\b", "Total", text)


def prepare_gastos_text(text: str) -> str:
    """
    Normaliza el texto y separa códigos que vienen pegados.
    """
    text = normalize_total_words(text)
    flat = clean_text(text)

    # separar códigos de objeto pegados: ...33.600,003.4.5.0-...
    flat = re.sub(r"([^\s])(?=\d\.\d\.\d\.\d-\s)", r"\1 ", flat)

    # separar Total pegado
    flat = re.sub(r"([^\s])(?=\bTotal\b)", r"\1 ", flat, flags=re.I)

    # separar fuentes/programas pegados
    flat = re.sub(r"([^\s])(?=\d{3}-\s)", r"\1 ", flat)
    flat = re.sub(r"([^\s])(?=\d{2}-\s)", r"\1 ", flat)

    return flat


def nearest_before(matches, pos):
    """Encuentra el match más cercano antes de pos."""
    best = None
    for m in matches:
        if m.start() < pos:
            best = m
        else:
            break

    if not best:
        return None

    return f"{best.group('code')}- {clean_text(best.group('denom'))}"


# --------------------------------------------------------------------
# Extractor principal
# --------------------------------------------------------------------

def extract_gastos_jurisdiccion_page(page, page_number, page_text=None):
    if page_text is None:
        page_text = page.extract_text(layout=True) or page.extract_text() or ""

    flat = prepare_gastos_text(page_text)
    ctx = extract_page_context(flat)

    programs = list(PROGRAM_RE.finditer(flat))
    fuentes = list(FUENTE_RE.finditer(flat))

    records = []

    # ------------------------------------------------------------------
    # 1) Líneas de objeto del gasto: 3.0.0.0- Servicios no personales X
    # ------------------------------------------------------------------
    for m in OBJECT_START_RE.finditer(flat):
        nxt = NEXT_BOUNDARY_RE.search(flat, m.end())
        end = nxt.start() if nxt else len(flat)

        segment = flat[m.end():end]
        segment = STOP_RE.split(segment)[0]

        amount_matches = AMOUNT_FIND_RE.findall(segment)
        if not amount_matches:
            continue

        amount_s = amount_matches[-1]

        # La descripción es todo antes del último monto
        amount_pos = segment.rfind(amount_s)
        denom = segment[:amount_pos].strip()
        denom = clean_text(denom)

        if not denom:
            continue

        programa = nearest_before(programs, m.start())
        fuente = nearest_before(fuentes, m.start())

        codigo = m.group("code")

        rec = {
            "record_type": "gasto_objeto",
            "page": page_number,
            "entidad": ctx.get("entidad"),
            "jurisdiccion": ctx.get("jurisdiccion"),
            "subjurisdiccion": ctx.get("subjurisdiccion"),
            "hoja": ctx.get("hoja"),
            "programa": programa,
            "fuente": fuente,
            "codigo": codigo,
            "denominacion": denom,
            "nivel": "objeto",
            "is_total": 0,
            "credito_original_c": parse_c(amount_s),
            "raw": segment[:500],
        }

        rec["id"] = make_id(
            "gastos_jurisdiccion",
            page_number,
            codigo,
            denom,
            rec["credito_original_c"],
            programa,
            fuente,
        )

        records.append(rec)

    # ------------------------------------------------------------------
    # 2) Totales: Total X, Total Fuente X, Total Jurisdicción X
    # ------------------------------------------------------------------
    for tm in re.finditer(r"\bTotal\b", flat, re.I):
        nxt = NEXT_BOUNDARY_RE.search(flat, tm.end())
        end = nxt.start() if nxt else len(flat)

        segment = flat[tm.end():end]
        segment = STOP_RE.split(segment)[0]

        amount_m = AMOUNT_FIND_RE.search(segment)
        if not amount_m:
            continue

        before = segment[: amount_m.start()].strip()
        after = segment[amount_m.end():].strip()
        after = STOP_RE.split(after)[0].strip()

        denom = after or before
        denom = clean_text(denom)

        if not denom:
            continue

        # sacarle códigos que puedan haber quedado pegados
        denom = re.split(r"\d\.\d\.\d\.\d-", denom)[0].strip()

        f_before = fold(before)
        f_denom = fold(denom)

        nivel = "total"

        if "jurisdiccion" in f_before or "jurisdiccion" in f_denom:
            nivel = "total_jurisdiccion"
        elif "fuente" in f_before or "fuente" in f_denom:
            nivel = "total_fuente"

        rec = {
            "record_type": "gasto_total",
            "page": page_number,
            "entidad": ctx.get("entidad"),
            "jurisdiccion": ctx.get("jurisdiccion"),
            "subjurisdiccion": ctx.get("subjurisdiccion"),
            "hoja": ctx.get("hoja"),
            "programa": None,
            "fuente": None,
            "codigo": None,
            "denominacion": denom,
            "nivel": nivel,
            "is_total": 1,
            "credito_original_c": parse_c(amount_m.group(0)),
            "raw": segment[:500],
        }

        # Para totales de jurisdicción, la denominación suele ser la jurisdicción real
        if nivel == "total_jurisdiccion" and denom:
            rec["jurisdiccion"] = denom

        rec["id"] = make_id(
            "gastos_total",
            page_number,
            nivel,
            denom,
            rec["credito_original_c"],
        )

        records.append(rec)

    return records