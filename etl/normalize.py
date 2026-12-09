import unicodedata

# Mojibake detectado en este PDF
MOJIBAKE_MAP = str.maketrans({
    "ķ": "i", "Ķ": "I",   # Polķtica -> Politica
    "ń": "n", "Ń": "N",   # Ańo -> Ano
    "ā": "a", "Ā": "A",
    "ē": "e", "Ē": "E",
    "ī": "i", "Ī": "I",
    "ō": "o", "Ō": "O",
    "ū": "u", "Ū": "U",
})


def fold(text: str) -> str:
    """
    Normaliza texto para matching:
    - corrige mojibake del PDF
    - quita acentos
    - lowercase
    """
    if not text:
        return ""
    t = text.translate(MOJIBAKE_MAP)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.lower()


def detect_entity(folded: str) -> str | None:
    """Detecta entidad con prioridad (específicas antes que genéricas)."""
    if "emvial" in folded or "vialidad y alumbrado" in folded:
        return "EMVIAL"
    if "emsur" in folded or "e.m.s.ur" in folded or "servicios urbanos" in folded:
        return "EMSUr"
    if "emder" in folded or "deportes y recreacion" in folded:
        return "EMDER"
    if "emtury" in folded or "emturyc" in folded or "turismo" in folded:
        return "EMTURYC"
    if "h.c.d" in folded or "honorable concejo" in folded or folded.count("hcd") > 0:
        return "HCD"
    if "departamento ejecutivo" in folded or "municipalidad de gral" in folded:
        return "Departamento Ejecutivo"
    return None