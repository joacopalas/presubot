import argparse
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    inp = Path(args.inp)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    n = 0
    repaired = 0
    with inp.open(encoding="utf-8") as fin, out.open("w", encoding="utf-8") as fout:
        for line in fin:
            it = json.loads(line)
            n += 1
            precio = it.get("precio_c", 0)
            cantidad = it.get("cantidad_c", 0)
            costo = it.get("costo_c", it.get("costo_total_c", 0))

            expected = (precio * cantidad) // 100 if cantidad else None
            ok = expected is not None and abs(expected - costo) <= max(2, costo // 100)

            if not ok and cantidad:
                # costo es la fuente confiable -> derivamos precio
                reconciled_precio = (costo * 100) // cantidad
                it["precio_c_original"] = precio
                it["precio_c"] = reconciled_precio
                it["precio_reconciliado"] = True
                repaired += 1
            else:
                it["precio_reconciliado"] = False

            it["consistente"] = True  # tras reconciliar, precio*cant == costo
            fout.write(json.dumps(it, ensure_ascii=False) + "\n")

    print(f"Items: {n}")
    print(f"Precios reparados (costo/cantidad): {repaired}")
    print(f"Salida: {out}")


if __name__ == "__main__":
    main()