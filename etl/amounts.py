from decimal import Decimal, ROUND_HALF_UP


def parse_amount(value: str) -> Decimal:
    """
    Convierte montos en formato argentino a Decimal.

    Ejemplos:
      "1.234,56"       -> Decimal("1234.56")
      "1.606.000.000,00" -> Decimal("1606000000.00")
      "174,417,000,000.00" -> Decimal("174417000000.00")
      "55,66"          -> Decimal("55.66")
    """
    s = str(value or "").strip().replace(" ", "")
    if not s:
        return Decimal("0")

    s = s.replace("$", "")

    last_comma = s.rfind(",")
    last_dot = s.rfind(".")

    if last_comma != -1 and last_dot != -1:
        if last_comma > last_dot:
            # Formato argentino típico: 1.234,56
            s = s.replace(".", "").replace(",", ".")
        else:
            # Formato tipo 174,417,000,000.00
            s = s.replace(",", "")

    elif last_comma != -1:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            # Probable decimal: 55,66
            s = s.replace(",", ".")
        else:
            # Probables miles: 1,234,567
            s = s.replace(",", "")

    elif last_dot != -1:
        parts = s.split(".")
        if len(parts) > 2:
            # Miles: 1.234.567
            s = s.replace(".", "")
        elif len(parts) == 2 and len(parts[1]) <= 2:
            # Decimal: 55.66
            pass
        else:
            # Probable miles: 1.234.567
            s = s.replace(".", "")

    try:
        return Decimal(s)
    except Exception:
        return Decimal("0")


def to_hundredths(amount: Decimal) -> int:
    """
    Convierte un Decimal a centésimas.

    Para montos monetarios:
      Decimal("1234.56") -> 123456 centavos

    También lo usamos para cantidades:
      Decimal("11.00") -> 1100 centésimas de unidad
    """
    return int((amount * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))