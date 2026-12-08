from decimal import Decimal, ROUND_HALF_UP


def custo_pelo_percentual(valor_venda: float, percentual: float) -> float:
    """Custo de compra estimado = venda x percentual, arredondado a 2 casas (meio para cima).

    Ex.: 15,99 x 60% = 9,594 -> 9,59.
    """
    v = Decimal(str(valor_venda)) * Decimal(str(percentual)) / Decimal("100")
    return float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def venda_pelo_percentual(custo: float, percentual: float) -> float:
    """Preço de venda calculado a partir do preço de compra (Acertar preço, 08/12/2026): a conta ao contrário do
    percentual de custo. Venda = compra / percentual, arredondado a 2 casas (meio para cima).

    Ex.: 6,00 / 60% = 10,00; 9,59 / 60% = 15,983 -> 15,98.
    """
    v = Decimal(str(custo)) * Decimal("100") / Decimal(str(percentual))
    return float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def custo_de_compra(preco_compra: float | None, preco_venda: float | None, percentual: float) -> tuple[float | None, str]:
    """Custo de compra de um produto: o custo real registrado ou, na falta dele, o percentual sobre a venda.

    Devolve (custo, origem), com origem "registrado", "percentual" ou "sem_preco".
    """
    if preco_compra:
        return round(float(preco_compra), 2), "registrado"
    if preco_venda:
        return custo_pelo_percentual(preco_venda, percentual), "percentual"
    return None, "sem_preco"


def custo_medio(qtd_a: int, custo_a: float, qtd_b: int, custo_b: float) -> float:
    """Custo médio ponderado ao somar duas quantidades num mesmo lote (4 casas)."""
    total = qtd_a + qtd_b
    if total <= 0:
        return round(custo_b, 4)
    v = (Decimal(qtd_a) * Decimal(str(custo_a)) + Decimal(qtd_b) * Decimal(str(custo_b))) / Decimal(total)
    return float(v.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def valor(quantidade: int, custo_unitario: float) -> float:
    v = Decimal(abs(quantidade)) * Decimal(str(custo_unitario))
    return float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
