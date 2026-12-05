"""Quebras dos mercadinhos para a lista de compra e o aviso de produto acabando (pedido de 05/12/2026).

Regras combinadas com o Marcone:
- a compra de cada mercadinho é encerrada no botão "Finalizar compra" (Comprar no mercado), que grava data e hora;
- as quebras que contam são as faltas do Levantamento de quebras DO MERCADINHO, concluído a partir do dia seguinte
  ao da última finalização, às 00:00 (fuso do app). Ex.: finalizada 04/12 21:10 -> contam as de 05/12 00:00 em diante;
- antes da primeira finalização do mercadinho, nenhuma quebra conta;
- na geração da lista, as quebras somam ao que vem do planograma (planograma 5 + quebra 3 = 8);
- aviso de "produto acabando": quando as quebras do período chegam a 80% do que foi mandado ao mercadinho na última
  compra (entre a finalização anterior e a última). Ex.: compradas 10, quebras 8 -> avisa.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import settings

LIMITE_ACABANDO = 0.8


def corte(finalizada_em: datetime | None) -> datetime | None:
    """Dia seguinte ao da finalização, às 00:00 no fuso do app."""
    if not finalizada_em:
        return None
    if finalizada_em.tzinfo is None:
        finalizada_em = finalizada_em.replace(tzinfo=timezone.utc)
    fuso = ZoneInfo(settings.fuso)
    dia = finalizada_em.astimezone(fuso).date() + timedelta(days=1)
    return datetime.combine(dia, time.min, fuso)


async def finalizacoes(db, mercadinho_id: str, quantas: int = 2) -> list[dict]:
    return [f async for f in db.finalizacoes_compra.find({"mercadinho_id": mercadinho_id})
            .sort("finalizada_em", -1).limit(quantas)]


async def cortes(db, mercadinhos) -> dict[str, datetime]:
    """{mercadinho_id: corte} só dos mercadinhos que já finalizaram alguma compra."""
    saida = {}
    for mid in mercadinhos:
        ult = await finalizacoes(db, mid, 1)
        if ult:
            saida[mid] = corte(ult[0]["finalizada_em"])
    return saida


async def quebras_desde(db, desde: dict[str, datetime]) -> dict[tuple, int]:
    """{(mercadinho_id, produto_codigo): unidades} das faltas dos levantamentos concluídos depois do corte."""
    total: dict[tuple, int] = {}
    for mid, inicio in desde.items():
        ids = [a["_id"] async for a in db.acertos.find(
            {"local": "mercadinho", "mercadinho_id": mid, "situacao": "fechado", "fechado_em": {"$gte": inicio}}, {"_id": 1})]
        if not ids:
            continue
        async for i in db.acerto_itens.find({"acerto_id": {"$in": ids}, "diferenca": {"$lt": 0}},
                                            {"produto_codigo": 1, "diferenca": 1}):
            k = (mid, i["produto_codigo"])
            total[k] = total.get(k, 0) - i["diferenca"]
    return total


async def produtos_acabando(db) -> list[dict]:
    """Produtos cujas quebras do período chegaram a 80% do que foi mandado na última compra do mercadinho."""
    avisos = []
    async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1):
        fins = await finalizacoes(db, m["_id"], 2)
        if not fins:
            continue
        ultima = fins[0]["finalizada_em"]
        janela = {"$lte": ultima}
        if len(fins) > 1:
            janela["$gt"] = fins[1]["finalizada_em"]
        comprado: dict[str, dict] = {}
        async for s in db.separacoes.find({"mercadinho_id": m["_id"], "situacao": {"$ne": "cancelada"}, "enviado_em": janela},
                                          {"produto_codigo": 1, "produto_nome": 1, "quantidade": 1}):
            c = comprado.setdefault(s["produto_codigo"], {"nome": s.get("produto_nome"), "quantidade": 0})
            c["quantidade"] += s["quantidade"]
        quebras = await quebras_desde(db, {m["_id"]: corte(ultima)})
        for (_, codigo), q in quebras.items():
            c = comprado.get(codigo)
            if c and c["quantidade"] > 0 and q >= LIMITE_ACABANDO * c["quantidade"]:
                avisos.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "produto_codigo": codigo,
                               "produto_nome": c["nome"], "comprado": c["quantidade"], "quebras": q,
                               "percentual": round(100 * q / c["quantidade"])})
    avisos.sort(key=lambda a: (a["mercadinho_nome"] or "", -a["percentual"]))
    return avisos
