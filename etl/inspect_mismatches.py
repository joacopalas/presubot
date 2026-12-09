import argparse
import json
from collections import Counter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--limit", type=int, default=40)
    args = ap.parse_args()

    mismatches = []
    with open(args.inp, encoding="utf-8") as f:
        for line in f:
            it = json.loads(line)
            precio = it.get("precio_c", it.get("precio_unit_c", 0))
            cantidad = it.get("cantidad_c", 0)
            costo = it.get("costo_c", it.get("costo_total_c", 0))
            if not costo:
                continue
            expected = (precio * cantidad) // 100
            if expected and abs(expected - costo) > max(2, costo // 100):
                mismatches.append({**it, "expected_c": expected})

    print(f"Mismatches: {len(mismatches)}\n")

    # ¿El costo real coincide con precio * OTRA cantidad entera?
    # (revela si el scanner agarró mal la cantidad)
    pattern = Counter()
    for m in mismatches:
        precio, costo = m["precio_c"], m["costo_c"]
        if precio:
            ratio = costo / precio
            pattern["costo/precio es entero?" if abs(ratio - round(ratio)) < 0.01 else "costo/precio no entero"] += 1

    print("Patrón:", dict(pattern), "\n")

    print(f"{'partida':14} {'precio':>16} {'cant':>10} {'costo':>18} {'precio*cant':>18}")
    for m in mismatches[: args.limit]:
        print(
            f"{m['partida']:14} "
            f"{m['precio_c']/100:>16,.2f} "
            f"{m['cantidad_c']/100:>10,.2f} "
            f"{m['costo_c']/100:>18,.2f} "
            f"{m['expected_c']/100:>18,.2f} "
            f"| {m['descripcion'][:40]}"
        )


if __name__ == "__main__":
    main()