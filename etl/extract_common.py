import hashlib
import re

from etl.amounts import parse_amount, to_hundredths
from etl.normalize import fold


AMOUNT_RE = r"\d{1,3}(?:\.\d{3})*,\d{2}"
AMOUNT_FIND_RE = re.compile(AMOUNT_RE)


def clean_text(s) -> str:
    if s is None:
        return ""
    s = str(s)
    s = s.replace("$", "")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def is_amount_str(s: str) -> bool:
    s = clean_text(s)
    return bool(re.fullmatch(AMOUNT_RE, s))


def parse_c(s: str) -> int:
    return to_hundredths(parse_amount(s))


def make_id(*parts) -> str:
    key = "|".join(str(p or "") for p in parts)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]

def extract_page_context(text: str) -> dict:
    flat = clean_text(text)
    f = fold(flat)

    entidad = None

    if any(k in f for k in ("emvial", "vialidad y alumbrado")):
        entidad = "EMVIAL"
    elif any(k in f for k in ("emsur", "e.m.s.ur", "servicios urbanos", "enosur")):
        entidad = "EMSUr"
    elif any(k in f for k in ("emder", "deportes y recreacion")):
        entidad = "EMDER"
    elif any(k in f for k in ("emtury", "emturyc", "turismo y cultura", "ente municipal de turismo")):
        entidad = "EMTURYC"
    elif any(k in f for k in ("honorable concejo", "h.c.d")):
        entidad = "HCD"
    elif any(k in f for k in ("departamento ejecutivo", "municipalidad de gral")):
        entidad = "Departamento Ejecutivo"

    jurisdiccion = None
    subjurisdiccion = None

    # Primero intentar con labels explícitos
    jur_m = re.search(
        r"Jurisdicci[oó]n:?\s*(11\d{8})\s*-\s*(.+?)(?=Subjurisdicci|Entidad:|Presupuesto:|$)",
        flat,
        re.I,
    )

    subj_m = re.search(
        r"Subjurisdicci[oó]n:?\s*(11\d{8})\s*-\s*(.+?)(?=Entidad:|Jurisdicci|Presupuesto:|$)",
        flat,
        re.I,
    )

    if jur_m:
        jurisdiccion = f"{jur_m.group(1)}- {clean_text(jur_m.group(2))}"

    if subj_m:
        subjurisdiccion = f"{subj_m.group(1)}- {clean_text(subj_m.group(2))}"

    # Fallback genérico
    if not jurisdiccion or not subjurisdiccion:
        codes = re.findall(
            r"(11\d{8})\s*-\s*([^\d|]{3,120}?)(?=\s*11\d{8}\s*-|$)",
            flat,
        )

        if codes:
            if not jurisdiccion:
                jurisdiccion = f"{codes[0][0]}- {clean_text(codes[0][1])}"

            if not subjurisdiccion and len(codes) > 1:
                subjurisdiccion = f"{codes[1][0]}- {clean_text(codes[1][1])}"

    hoja = None
    m = re.search(r"Hoja:\s*(\d+)\s*de\s*(\d+)", flat, re.I)
    if m:
        hoja = f"{m.group(1)} de {m.group(2)}"

    return {
        "entidad": entidad,
        "jurisdiccion": jurisdiccion,
        "subjurisdiccion": subjurisdiccion,
        "hoja": hoja,
    }