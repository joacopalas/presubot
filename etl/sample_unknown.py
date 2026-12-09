import argparse
import json
import random
import pdfplumber


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--classification", required=True)
    ap.add_argument("--n", type=int, default=15)
    args = ap.parse_args()

    unknown_pages = []
    with open(args.classification, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["primary"] == "desconocida":
                unknown_pages.append(r["page"])

    random.seed(42)
    sample = sorted(random.sample(unknown_pages, min(args.n, len(unknown_pages))))
    print(f"Desconocidas: {len(unknown_pages)}, muestreando: {sample}\n")

    with pdfplumber.open(args.pdf) as pdf:
        for p in sample:
            page = pdf.pages[p - 1]
            text = page.extract_text(layout=True) or page.extract_text() or ""
            snippet = " ".join(text.split())[:400]
            print(f"=== pág {p} ({len(text)} chars) ===")
            print(snippet)
            print()


if __name__ == "__main__":
    main()