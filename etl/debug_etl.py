import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--pages", type=int, default=30)
    parser.add_argument("--out", default="data/debug")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # Intento 1: pdfplumber
    try:
        import pdfplumber

        with pdfplumber.open(args.pdf) as pdf:
            total = len(pdf.pages)
            print(f"[pdfplumber] páginas totales: {total}")

            for i, page in enumerate(pdf.pages[: args.pages], start=1):
                try:
                    text = page.extract_text(layout=True) or page.extract_text() or ""
                except Exception:
                    text = ""

                try:
                    tables = page.find_tables()
                except Exception:
                    tables = []

                file_out = out / f"page_{i:03d}_pdfplumber.txt"
                file_out.write_text(text, encoding="utf-8")

                print(
                    f"[pdfplumber] page={i:03d} "
                    f"chars={len(text):06d} "
                    f"tables={len(tables):02d}"
                )

    except Exception as e:
        print(f"[pdfplumber] error: {e}")

    # Intento 2: PyMuPDF
    try:
        import fitz

        doc = fitz.open(args.pdf)
        total = len(doc)
        print(f"[pymupdf] páginas totales: {total}")

        for i in range(min(args.pages, total)):
            page = doc.load_page(i)
            text = page.get_text("text")

            file_out = out / f"page_{i + 1:03d}_pymupdf.txt"
            file_out.write_text(text, encoding="utf-8")

            print(f"[pymupdf] page={i + 1:03d} chars={len(text):06d}")

    except Exception as e:
        print(f"[pymupdf] error: {e}")


if __name__ == "__main__":
    main()