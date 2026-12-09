import argparse
import json
import re
from pathlib import Path


PARTIDA_RE = re.compile(
    r"(?P<partida>\d\.\d\.\d\.\d{5})\s*(?P<fuente>\d{3})"
)

NUM_RE = re.compile(r"\d[\d.,]*\d|\d")

STOP_RE = re.compile(
    r"(Total|Firma y Sello|Hoja:|FORM\.|R\.A\.F\.A\.M\.)",
    re.I,
)


def clean_text(text: str) -> str:
    if not text:
        return ""

    # espacios raros
    text = text.replace("\u00a0", " ")
    text = text.replace("\u2007", " ")
    text = text.replace("\u202f", " ")
    text = text.replace("\u2009", " ")
    text = text.replace("\u2002", " ")
    text = text.replace("\u2003", " ")

    # zero width
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text)

    # colapsar whitespace
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def is_amount(s: str) -> bool:
    """
    Accepta:
      1.900.000,00
      2,00
      1.800.000
      320000
    """
    return bool(
        re.fullmatch(
            r"(?:\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|\d{1,3}(?:\.\d{3})+|\d+)",
            s,
        )
    )


def scan_text(text: str, page: int):
    text = clean_text(text)

    matches = list(PARTIDA_RE.finditer(text))

    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)

        segment = text[start:end]
        segment = STOP_RE.split(segment)[0]

        nums = [n for n in NUM_RE.findall(segment) if is_amount(n)]

        if len(nums) < 3:
            continue

        price_s, qty_s, cost_s = nums[-3], nums[-2], nums[-1]

        desc = segment
        price_pos = segment.find(price_s)
        if price_pos >= 0:
            desc = segment[:price_pos].strip()

        yield {
            "page": page,
            "partida": m.group("partida"),
            "fuente": m.group("fuente"),
            "descripcion": desc,
            "precio": price_s,
            "cantidad": qty_s,
            "costo": cost_s,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-pages", type=int, default=None)
    args = parser.parse_args()

    records = []

    # PyMuPDF primero
    try:
        import fitz

        doc = fitz.open(args.pdf)
        total = len(doc)

        limit = total if not args.max_pages else min(args.max_pages, total)

        print(f"[pymupdf] páginas: {total}, procesando: {limit}")

        for i in range(limit):
            page = doc.load_page(i)
            text = page.get_text("text")
            records.extend(scan_text(text, i + 1))

    except Exception as e:
        print(f"[pymupdf] error: {e}")

        # fallback pdfplumber
        try:
            import pdfplumber

            with pdfplumber.open(args.pdf) as pdf:
                total = len(pdf.pages)
                limit = total if not args.max_pages else min(args.max_pages, total)

                print(f"[pdfplumber] páginas: {total}, procesando: {limit}")

                for i, page in enumerate(pdf.pages[:limit], start=1):
                    text = page.extract_text(layout=True) or page.extract_text() or ""
                    records.extend(scan_text(text, i))

        except Exception as e2:
            print(f"[pdfplumber] error: {e2}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Items encontrados: {len(records)}")
    print(f"Salida: {out_path}")


if __name__ == "__main__":
    main()