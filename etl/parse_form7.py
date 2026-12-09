from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Iterable, Optional

from .amounts import parse_amount, to_hundredths


# --------------------------------------------------------------------
# Marcadores de formulario
# --------------------------------------------------------------------

FORM7_MARKERS = [
    "FORM. 7",
    "FORM.7",
    "FORM 7",
    "PROGRAMACIÓN ANUAL DE COMPRAS",
]

OTHER_FORM_MARKERS = [
    "FORM. 4",
    "FORM.4",
    "FORM. 5",
    "FORM.5",
    "FORM. 6",
    "FORM.6",
    "FORM. 8",
    "FORM.8",
    "FORM. 12",
    "FORM.12",
    "CUADRO DE METAS",
    "DESCRIPCION DEL PROGRAMA",
]

ENTITY_KEYWORDS = [
    ("EMVIAL", "EMVIAL"),
    ("EMSUR", "EMSUr"),
    ("EMDER", "EMDER"),
    ("EMTURyC", "EMTURYC"),
    ("EMTURYC", "EMTURYC"),
    ("H.C.D", "HCD"),
    ("HCD", "HCD"),
    ("Departamento Ejecutivo", "Departamento Ejecutivo"),
]


# --------------------------------------------------------------------
# Regex de ítems
# --------------------------------------------------------------------

# Sirve para encontrar el inicio de un ítems en cualquier parte del texto.
ITEM_ANY_RE = re.compile(
    r"\d\.\d\.\d\.\d{5}\s+\d{3}\s+"
)

# Boundary para cortar chunks cuando empieza una nueva partida.
ITEM_BOUNDARY_RE = re.compile(
    r"(?<![\d.])(?=\d\.\d\.\d\.\d{5}\s+\d{3}\s+)"
)

# Regex principal para parsear un chunk que empieza en partida.
ITEM_CHUNK_RE = re.compile(
    r"""
    ^\s*
    (?P<partida>\d\.\d\.\d\.\d{5})
    \s+
    (?P<fuente>\d{3})
    \s+
    (?P<before>.*?)
    \s+
    (?P<precio>[\d.,]+)
    \s+
    (?P<cantidad>[\d.,]+)
    \s+
    (?P<costo>[\d.,]+)
    """,
    re.S | re.X,
)

# Unidades frecuentes detectadas en el documento.
UNIT_RE = re.compile(
    r"""
    \s+
    (?P<unit>
        PROV\ ANU
      | ALQMEN\ S
      | C/U
      | Hs\.
      | ABMEN
      | SERV
      | UN
      | L
      | m2
      | Kg
      | MES
      | Copia
      | PAQ
      | RL
      | TAM
      | BD
      | caja
      | m
      | PROV
      | ANU
    )
    $
    """,
    re.I | re.X,
)


# --------------------------------------------------------------------
# Regex de contexto / encabezado
# --------------------------------------------------------------------

HOJA_RE = re.compile(r"Hoja:\s*(?P<hoja>\d+\s*de\s*\d+)", re.I)

FECHA_RE = re.compile(
    r"Fecha de Registro:\s*(?P<fecha>\d{1,2}/\d{1,2}/\d{4}\s*\d{0,2}:?\d{0,2})",
    re.I,
)

CAT_RE = re.compile(r"Cat\.?\s*Programática:\s*(?P<cat>[^\n]+)", re.I)

CAT_LINE_RE = re.compile(
    r"(?P<cat>\d{2}\.\d{2}\.\d{2}-[^\n]+)",
    re.I,
)

SUBJUR_RE = re.compile(
    r"(?P<code>11[12]\d{7})-\s*(?P<name>[^\n|]+)",
    re.I,
)

JUR_RE = re.compile(r"Jurisdicción:\s*(?P<jur>[^\n]+)", re.I)


# --------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------

def normalize_ws(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def upper_has_any(text: str, markers: Iterable[str]) -> bool:
    upper = text.upper()
    return any(marker.upper() in upper for marker in markers)


def is_form7_page(text: str) -> bool:
    return upper_has_any(text, FORM7_MARKERS)


def is_other_form_page(text: str) -> bool:
    return upper_has_any(text, OTHER_FORM_MARKERS) and not is_form7_page(text)


def detect_entity(text: str) -> Optional[str]:
    upper = text.upper()
    for keyword, entity in ENTITY_KEYWORDS:
        if keyword.upper() in upper:
            return entity
    return None


def split_unit(before: str) -> tuple[str, Optional[str]]:
    """
    Intenta separar la unidad de medida del final de la descripción.

    Ejemplo:
      "SOPORTE TECNICO UN" -> ("SOPORTE TECNICO", "UN")
      "FIBRA OPTICA PROV ANU" -> ("FIBRA OPTICA", "PROV ANU")
    """
    before = normalize_ws(before)
    m = UNIT_RE.search(before)
    if m:
        unit = normalize_ws(m.group("unit"))
        desc = before[: m.start()].strip()
        return desc, unit

    return before, None


def split_item_chunks(text: str) -> Iterable[str]:
    """
    Divide el texto en chunks que empiezan en una partida presupuestaria.
    """
    text = text.replace("\u00a0", " ")
    chunks = ITEM_BOUNDARY_RE.split(text)

    for chunk in chunks:
        chunk = chunk.strip()
        if chunk and ITEM_ANY_RE.match(chunk):
            yield chunk


# --------------------------------------------------------------------
# Contexto de página
# --------------------------------------------------------------------

def parse_page_context(text: str, page_number: int) -> Optional[Dict[str, Any]]:
    if not is_form7_page(text):
        return None

    first_item = ITEM_ANY_RE.search(text)
    header_text = text[: first_item.start()] if first_item else text

    entidad = detect_entity(header_text)

    hoja_m = HOJA_RE.search(text)
    hoja = normalize_ws(hoja_m.group("hoja")) if hoja_m else None

    fecha_m = FECHA_RE.search(text)
    fecha = normalize_ws(fecha_m.group("fecha")) if fecha_m else None

    cat = None
    cat_m = CAT_RE.search(text)
    if cat_m and normalize_ws(cat_m.group("cat")):
        cat = normalize_ws(cat_m.group("cat"))
    else:
        cats = CAT_LINE_RE.findall(text)
        if cats:
            cat = normalize_ws(cats[-1])

    subjurisdiccion = None
    subj_m = SUBJUR_RE.search(text)
    if subj_m:
        code = normalize_ws(subj_m.group("code"))
        name = normalize_ws(subj_m.group("name"))
        subjurisdiccion = f"{code}- {name}"

    jurisdiccion = None
    jur_m = JUR_RE.search(text)
    if jur_m:
        jurisdiccion = normalize_ws(jur_m.group("jur"))

    return {
        "page_context_detected": page_number,
        "formulario": "Form. 7",
        "entidad": entidad,
        "jurisdiccion": jurisdiccion,
        "subjurisdiccion": subjurisdiccion,
        "cat_programatica": cat,
        "hoja": hoja,
        "fecha_registro": fecha,
    }


# --------------------------------------------------------------------
# Parseo de ítems
# --------------------------------------------------------------------

def parse_item_chunk(
    chunk: str,
    page_number: int,
    context: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    chunk = normalize_ws(chunk)

    m = ITEM_CHUNK_RE.match(chunk)
    if not m:
        return None

    partida = m.group("partida")
    fuente = m.group("fuente")
    before = m.group("before")

    descripcion, unidad_medida = split_unit(before)

    precio = parse_amount(m.group("precio"))
    cantidad = parse_amount(m.group("cantidad"))
    costo = parse_amount(m.group("costo"))

    precio_c = to_hundredths(precio)
    cantidad_c = to_hundredths(cantidad)
    costo_c = to_hundredths(costo)

    # Validación:
    # precio_c está en centavos.
    # cantidad_c está en centésimas de unidad.
    # costo_c debería ser precio_c * cantidad_c / 100.
    computed_c = int(
        (
            Decimal(precio_c) * Decimal(cantidad_c) / Decimal(100)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )

    warning = None
    if abs(computed_c - costo_c) > 1:
        warning = (
            f"costo_documento={costo_c} "
            f"costo_calculado={computed_c}"
        )

    context = context or {}

    return {
        "partida": partida,
        "inciso": int(partida[0]) if partida and partida[0].isdigit() else None,
        "fuente": fuente,
        "descripcion": descripcion,
        "unidad_medida": unidad_medida,
        "precio_unit_c": precio_c,
        "cantidad_c": cantidad_c,
        "costo_total_c": costo_c,
        "validacion": warning,
        "page": page_number,
        "raw": chunk[:1000],
        "formulario": "Form. 7",
        "entidad": context.get("entidad"),
        "jurisdiccion": context.get("jurisdiccion"),
        "subjurisdiccion": context.get("subjurisdiccion"),
        "cat_programatica": context.get("cat_programatica"),
        "hoja": context.get("hoja"),
        "fecha_registro": context.get("fecha_registro"),
    }


def parse_item_from_text(
    text: str,
    page_number: int = 0,
    context: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Helper para testear líneas sueltas.
    """
    chunks = list(split_item_chunks(text))
    if not chunks:
        return None

    return parse_item_chunk(chunks[0], page_number, context)


# --------------------------------------------------------------------
# Parseo de PDF
# --------------------------------------------------------------------

def parse_pdf(
    pdf_path: str,
    max_pages: Optional[int] = None,
    require_context: bool = True,
) -> list[Dict[str, Any]]:
    import pdfplumber

    items: list[Dict[str, Any]] = []
    current_context: Optional[Dict[str, Any]] = None

    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            if max_pages and page_number > max_pages:
                break

            try:
                text = page.extract_text(layout=True) or page.extract_text() or ""
            except Exception:
                text = ""

            if not text.strip():
                continue

            if is_form7_page(text):
                ctx = parse_page_context(text, page_number)
                if ctx:
                    current_context = ctx

            elif is_other_form_page(text):
                current_context = None

            if require_context and not current_context:
                continue

            for chunk in split_item_chunks(text):
                item = parse_item_chunk(chunk, page_number, current_context)
                if item:
                    items.append(item)

    return items