import argparse
import json
from collections import Counter
from pathlib import Path

from etl.amounts import parse_amount, to_hundredths
from etl.normalize import fold

IT_KEYWORDS = [
    "software", "sistema", "informatic", "computad", "servidor",
    "licencia", "soporte tecnico", "internet", "fibra", "switch",
    "router", "monitor", "impresora", "toner", "cartucho", "mouse",
    "teclado", "ups", "disco rigido", "auricular", "scanner",
    "notebook", "laptop", "paquete integrado hardware",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    items = []
    with open(args.inp, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                items.append(json.loads(line))

    total = len(items)
    print(f"Items totales: {total}")

    # Enriquecer + validar
    enriched = []
    seen = set()
    dup = 0
    cost_mismatch = 0
    zero_cost = 0
    no_cost = 0

    for it in items:
        try:
            precio = to_hundredths(parse_amount(it.get("precio", "0")))
            cantidad = to_hundredths(parse_amount(it.get("cantidad", "0")))
            costo = to_hundredths(parse_amount(it.get("costo", "0")))
        except Exception:
            no_cost += 1
            continue

        key = (it["partida"], it["fuente"], it.get("descripcion", ""), costo)
        if key in seen:
            dup += 1
            continue
        seen.add(key)

        # validación precio * cantidad ≈ costo
        expected = (precio * cantidad) // 100
        if costo == 0:
            zero_cost += 1
        elif expected and abs(expected - costo) > max(2, costo // 100):
            cost_mismatch += 1

        desc_fold = fold(it.get("descripcion", ""))
        is_it = any(k in desc_fold for k in IT_KEYWORDS)

        enriched.append({
            **it,
            "precio_c": precio,
            "cantidad_c": cantidad,
            "costo_c": costo,
            "is_it": is_it,
        })

    print(f"Duplicados exactos salteados: {dup}")
    print(f"Sin costo parseable: {no_cost}")
    print(f"Costo cero: {zero_cost}")
    print(f"Mismatch precio*cantidad != costo (>1%): {cost_mismatch}")

    # Totales
    total_cost = sum(e["costo_c"] for e in enriched)
    print(f"\nItems únicos válidos: {len(enriched)}")
    print(f"Costo total (pesos): {total_cost/100:,.2f}")

    # IT
    it_items = [e for e in enriched if e["is_it"]]
    print(f"\nItems informática/software/IT: {len(it_items)}")
    it_total = sum(e["costo_c"] for e in it_items)
    print(f"Costo total IT (pesos): {it_total/100:,.2f}")
    print("\nMuestra IT:")
    for e in it_items[:25]:
        print(f"  p{e['page']:>4} {e['partida']} {e['descripcion'][:48]:48} "
              f"{e['costo_c']/100:>18,.2f}")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for e in enriched:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        print(f"\nSalida enriquecida: {out}")


if __name__ == "__main__":
    main()