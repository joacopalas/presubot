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
    adjusted = 0

    with inp.open(encoding="utf-8") as fin, out.open("w", encoding="utf-8") as fout:
        for line in fin:
            it = json.loads(line)
            n += 1

            precio = it.get("precio_c", 0)
            cantidad = it.get("cantidad_c", 0)
            costo = it.get("costo_c", 0)

            if cantidad > 0 and costo > 0:
                # precio derivado = costo / cantidad (en centavos)
                derived = (costo * 100) // cantidad

                # solo ajustar si difiere >1% del extraído
                if precio > 0 and abs(derived - precio) * 100 > precio:
                    it["precio_c_original"] = precio
                    it["precio_c"] = derived
                    it["precio_ajustado"] = True
                    adjusted += 1
                else:
                    it["precio_ajustado"] = False
            else:
                it["precio_ajustado"] = False

            fout.write(json.dumps(it, ensure_ascii=False) + "\n")

    print(f"Items: {n}")
    print(f"Precios ajustados (difieren >1%): {adjusted}")
    print(f"Salida: {out}")


if __name__ == "__main__":
    main()