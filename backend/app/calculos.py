from decimal import Decimal, ROUND_HALF_UP


def custo_pelo_percentual(valor_venda: float, percentual: float) -> float:
    """Custo de compra estimado = venda x percentual, arredondado a 2 casas (meio para cima).

    Ex.: 15,99 x 60% = 9,594 -> 9,59.
    """
    v = Decimal(str(valor_venda)) * Decimal(str(percentual)) / Decimal("100")
    return float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
