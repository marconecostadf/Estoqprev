"""Cruzamento das ocorrências com o Levantamento de quebras do mesmo mercadinho (pedido de 07/12/2026).

A ocorrência é registrada pela análise das câmeras; o levantamento é a contagem no local. Quando a contagem
confirma a falta de um produto que a ocorrência registrou, o produto fica VERIFICADO: o furto está concretizado.
É automático, calculado na hora (ocorrência alterada, orçamento cancelado ou levantamento corrigido acompanham).

Regras:
- vale só no mesmo mercadinho e no mesmo produto;
- a contagem confirma o que aconteceu ANTES dela: a ocorrência precisa ter data e hora antes do levantamento
  (concluído: data da conclusão; aberto: agora, a contagem está em andamento);
- cada falta confirma uma vez só: os levantamentos são vistos do mais antigo para o mais novo e cada um usa primeiro
  as ocorrências mais antigas ainda não confirmadas;
- conta o que foi levado sem pagar (o "pago no caixa" não é furto) e orçamento cancelado não entra;
- VERIFICADO só com levantamento concluído; o levantamento aberto já mostra o "achado em ocorrência".
"""
from datetime import datetime, timezone

ABERTOS_OU_FECHADO = ["aberto", "fechando", "fechado"]

# Orçamento cancelado não conta como produto levado, a não ser quando o administrador só desistiu da cobrança
# (27/12/2026): o produto saiu da prateleira do mesmo jeito e precisa ser reposto.
FORA_CANCELADO = {"$or": [{"situacao": {"$ne": "cancelado"}}, {"desistida": True}]}


def _utc(d: datetime | None) -> datetime | None:
    if d is not None and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d


async def cruzar(db, mercadinho_id: str) -> tuple[dict[str, int], dict[tuple, int]]:
    """Devolve ({item do levantamento: unidades achadas em ocorrências},
                {(orcamento_id, posição do item): unidades verificadas por levantamento concluído})."""
    datas = {o["_id"]: _utc(o["data_hora"]) async for o in db.ocorrencias.find({"mercadinho_id": mercadinho_id},
                                                                               {"data_hora": 1})}
    if not datas:
        return {}, {}
    # itens das ocorrências por produto: [data, orcamento_id, posição, quanto falta confirmar]
    por_produto: dict[str, list[list]] = {}
    async for orc in db.orcamentos.find({"ocorrencia_id": {"$in": list(datas)}, **FORA_CANCELADO},
                                        {"ocorrencia_id": 1, "itens": 1}):
        for pos, i in enumerate(orc.get("itens", [])):
            if i.get("tipo") != "pago" and (i.get("quantidade") or 0) > 0:
                por_produto.setdefault(i["produto_codigo"], []).append(
                    [datas[orc["ocorrencia_id"]], orc["_id"], pos, i["quantidade"]])
    if not por_produto:
        return {}, {}
    for lista in por_produto.values():
        lista.sort(key=lambda x: x[0])
    agora = datetime.now(timezone.utc)
    levantamentos = [l async for l in db.acertos.find({"local": "mercadinho", "mercadinho_id": mercadinho_id,
                                                       "situacao": {"$in": ABERTOS_OU_FECHADO}})]
    marco = lambda l: _utc(l.get("fechado_em")) if l["situacao"] == "fechado" and l.get("fechado_em") else agora  # noqa: E731
    levantamentos.sort(key=marco)
    achados: dict[str, int] = {}
    verificados: dict[tuple, int] = {}
    for lev in levantamentos:
        ate = marco(lev)
        concluido = lev["situacao"] == "fechado"
        async for falta in db.acerto_itens.find({"acerto_id": lev["_id"], "diferenca": {"$lt": 0},
                                                 "produto_codigo": {"$in": list(por_produto)}}):
            resta = -falta["diferenca"]
            for oc in por_produto[falta["produto_codigo"]]:
                if resta <= 0 or oc[0] >= ate:
                    break
                if oc[3] <= 0:
                    continue
                usado = min(resta, oc[3])
                oc[3] -= usado
                resta -= usado
                achados[falta["_id"]] = achados.get(falta["_id"], 0) + usado
                if concluido:
                    verificados[(oc[1], oc[2])] = verificados.get((oc[1], oc[2]), 0) + usado
    return achados, verificados


def situacao_verificacao(quantidade: int, verificado: int) -> str:
    if verificado <= 0:
        return "a_verificar"
    return "verificado" if verificado >= quantidade else "parcial"


async def marcar_itens(db, orcamentos: list[dict]) -> None:
    """Põe em cada item levado sem pagar `verificado` (unidades) e `verificacao` (a_verificar/parcial/verificado),
    e no orçamento o resumo `verificacao`. Muda os dicionários recebidos."""
    cache: dict[str, dict] = {}
    for orc in orcamentos:
        mid = orc.get("mercadinho_id")
        if not mid or not orc.get("ocorrencia_id"):
            continue
        if mid not in cache:
            cache[mid] = (await cruzar(db, mid))[1]
        ver = cache[mid]
        oid = orc.get("_id") or orc.get("id")
        tot_q = tot_v = 0
        for pos, i in enumerate(orc.get("itens", [])):
            if i.get("tipo") == "pago":
                continue
            v = ver.get((oid, pos), 0) if orc.get("situacao") != "cancelado" or orc.get("desistida") else 0
            i["verificado"] = v
            i["verificacao"] = situacao_verificacao(i.get("quantidade") or 0, v)
            tot_q += i.get("quantidade") or 0
            tot_v += v
        orc["verificacao"] = situacao_verificacao(tot_q, tot_v) if tot_q else None
