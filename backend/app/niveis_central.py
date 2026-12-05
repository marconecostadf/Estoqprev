"""Estoque crítico e estoque ideal do estoque central, e a base de níveis por mercadinho (05/12/2026).

Regras combinadas com o Marcone:
- cada produto do central pode ter "Estoque crítico" e "Estoque ideal" (preenchidos juntos). Com crítico zero
  (ou vazio) o produto não entra na compra do central;
- quando o saldo disponível do central (saldo − reservas para os mercadinhos) chega no crítico ou abaixo, o produto
  entra na compra para o central, comprando até o estoque ideal;
- base separada `niveis_mercadinho` (mercadinho + código de barras) com o Mínimo crítico, a Capacidade de mola e o
  Nível de par de cada mercadinho, que vem do planograma. A sugestão para o central é a soma dos mercadinhos ativos,
  então muda sozinha quando um mercadinho abre ou fecha.
"""
RESERVA_ATIVA = ("reservada", "separada")


async def saldos_disponiveis(db, codigos: list[str] | None = None) -> dict[str, int]:
    filtro = {"quantidade": {"$gt": 0}}
    if codigos is not None:
        filtro["produto_codigo"] = {"$in": codigos}
    reservado: dict[str, int] = {}
    async for s in db.separacoes.find({"situacao": {"$in": list(RESERVA_ATIVA)}}, {"lote_id": 1, "quantidade": 1}):
        reservado[s["lote_id"]] = reservado.get(s["lote_id"], 0) + s["quantidade"]
    saldos: dict[str, int] = {}
    async for l in db.lotes_central.find(filtro, {"produto_codigo": 1, "quantidade": 1}):
        saldos[l["produto_codigo"]] = saldos.get(l["produto_codigo"], 0) + max(0, l["quantidade"] - reservado.get(l["_id"], 0))
    return saldos


async def sugestoes(db) -> dict[str, dict]:
    """{produto_codigo: {minimo_critico, capacidade_mola, nivel_par, mercadinhos}} somando os mercadinhos ativos."""
    ativos = [m["_id"] async for m in db.mercadinhos.find({"ativo": True}, {"_id": 1})]
    soma: dict[str, dict] = {}
    async for n in db.niveis_mercadinho.find({"mercadinho_id": {"$in": ativos}, "ativo": {"$ne": False}}):
        s = soma.setdefault(n["produto_codigo"], {"minimo_critico": 0, "capacidade_mola": 0, "nivel_par": 0, "mercadinhos": 0})
        s["minimo_critico"] += n.get("minimo_critico") or 0
        s["capacidade_mola"] += n.get("capacidade_mola") or 0
        s["nivel_par"] += n.get("nivel_par") or 0
        s["mercadinhos"] += 1
    return soma


async def necessidade_central(db) -> list[dict]:
    """Produtos do central no crítico ou abaixo (crítico > 0), com quanto comprar até o ideal."""
    produtos = [p async for p in db.produtos_central.find({"ativo": {"$ne": False}, "estoque_critico": {"$gt": 0}})]
    saldos = await saldos_disponiveis(db, [p["produto_codigo"] for p in produtos])
    lista = []
    for p in produtos:
        saldo = saldos.get(p["produto_codigo"], 0)
        critico = p["estoque_critico"]
        ideal = max(p.get("estoque_ideal") or 0, critico)
        if saldo <= critico and ideal - saldo > 0:
            lista.append({"produto_codigo": p["produto_codigo"], "produto_nome": p.get("nome"), "categoria": p.get("categoria"),
                          "saldo": saldo, "estoque_critico": critico, "estoque_ideal": ideal, "comprar": ideal - saldo})
    lista.sort(key=lambda x: x["produto_nome"] or "")
    return lista
