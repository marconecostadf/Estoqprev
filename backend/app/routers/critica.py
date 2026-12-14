"""Etapa 3.3 — Tela de crítica de quebra e divergência (para mais e para menos).

Mostra as divergências das conferências finalizadas, com filtros por local/mercadinho, período, motivo e
funcionário (quem contou o item). Cada item com diferença vira uma linha; o que foi trocado (3.2) aparece
como "troca" e não entra nas perdas.
"""
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends

from ..calculos import valor
from ..config import settings
from ..db import get_db
from ..security import exige
from ..util import saida

router = APIRouter(prefix="/critica", tags=["crítica de perdas"])
pode = exige("critica_perdas")
# 05/12/2026: a Conferência física saiu do app; as conferências já feitas continuam aparecendo aqui.
MOTIVOS = {"quebra": "Quebra", "furto": "Evento", "perda": "Perda", "sobra": "Sobra", "furto_pendente": "Evento/pendente",
           "recuperado": "Recuperado"}


@router.get("")
async def critica(local: Literal["todos", "central", "mercadinhos"] = "todos", mercadinho_id: str | None = None,
                  de: date | None = None, ate: date | None = None,
                  motivo: Literal["quebra", "furto", "furto_pendente", "recuperado", "perda", "sobra", "troca"] | None = None,
                  direcao: Literal["falta", "sobra"] | None = None,
                  funcionario_id: str | None = None, _: dict = Depends(pode)):
    db = get_db()
    filtro: dict = {"finalizada_em": {"$exists": True}, "diferenca": {"$nin": [None, 0]}}
    if local == "central":
        filtro["local"] = "central"
    elif local == "mercadinhos":
        filtro["local"] = "mercadinho"
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    fuso = ZoneInfo(settings.fuso)
    if de or ate:
        filtro["finalizada_em"] = {}
        if de:
            filtro["finalizada_em"]["$gte"] = datetime.combine(de, datetime.min.time(), fuso)
        if ate:
            filtro["finalizada_em"]["$lte"] = datetime.combine(ate, datetime.max.time(), fuso)
    if funcionario_id:
        filtro["contado_por_id"] = funcionario_id
    if direcao == "falta":
        filtro["diferenca"] = {"$lt": 0}
    elif direcao == "sobra":
        filtro["diferenca"] = {"$gt": 0}

    linhas = []
    funcionarios = {i["contado_por_id"]: i["contado_por_nome"] async for i in db.conferencia_itens.find(
        {"finalizada_em": {"$exists": True}, "diferenca": {"$nin": [None, 0]}}, {"contado_por_id": 1, "contado_por_nome": 1})}
    async for i in db.conferencia_itens.find(filtro).sort("finalizada_em", -1):
        custo = i.get("custo_unitario") or 0
        base = {k: i.get(k) for k in ("conferencia_id", "produto_codigo", "produto_nome", "local", "mercadinho_id",
                                      "quantidade_sistema", "quantidade_contada", "diferenca", "custo_unitario",
                                      "preco_venda", "contado_por_id", "contado_por_nome", "contado_em", "finalizada_em")}
        base["local_nome"] = "Estoque central" if i["local"] == "central" else i.get("mercadinho_nome")
        partes = []
        if i.get("quantidade_perda"):
            atrib = {"furto_pendente": 0, "recuperado": 0}
            for a in i.get("atribuicoes", []):
                o = await db.orcamentos.find_one({"_id": a["orcamento_id"]}, {"situacao": 1})
                if o and o["situacao"] != "cancelado":
                    atrib["recuperado" if o["situacao"] == "pago" else "furto_pendente"] += a["quantidade"]
            resto = i["quantidade_perda"] - sum(atrib.values())
            if resto > 0:
                partes.append((i.get("motivo") or "perda", resto, -1))
            partes += [(k, q, -1) for k, q in atrib.items() if q]
        if i.get("quantidade_sobra"):
            partes.append(("sobra", i["quantidade_sobra"], 1))
        if i.get("quantidade_troca"):
            partes.append(("troca", i["quantidade_troca"], 1 if i["diferenca"] > 0 else -1))
        for mot, qtd, sinal in partes:
            if motivo and mot != motivo:
                continue
            linhas.append({**base, "id": f"{i['_id']}-{mot}", "item_id": i["_id"], "motivo": mot,
                           "motivo_nome": MOTIVOS.get(mot, "Troca"), "quantidade": qtd * sinal,
                           "valor": valor(qtd, custo) * sinal,
                           "valor_venda": valor(qtd, i["preco_venda"]) * sinal if i.get("preco_venda") else None})

    totais = {m: {"unidades": 0, "valor": 0.0} for m in ("quebra", "furto", "furto_pendente", "recuperado", "perda", "sobra", "troca")}
    for l in linhas:
        t = totais[l["motivo"]]
        t["unidades"] += abs(l["quantidade"])
        t["valor"] = round(t["valor"] + abs(l["valor"]), 2)
    perdas = [l for l in linhas if l["motivo"] in ("quebra", "furto", "furto_pendente", "perda")]

    conf_ids = list({l["conferencia_id"] for l in linhas})
    trocas = [saida(t) async for t in db.trocas.find({"conferencia_id": {"$in": conf_ids}}).sort("criado_em", -1)] \
        if (motivo in (None, "troca")) else []
    return {
        "linhas": linhas, "trocas": trocas, "totais": totais,
        "resumo": {"unidades_perdidas": sum(abs(l["quantidade"]) for l in perdas),
                   "valor_perdido": round(sum(abs(l["valor"]) for l in perdas), 2),
                   "unidades_sobra": totais["sobra"]["unidades"], "valor_sobra": totais["sobra"]["valor"],
                   "diferenca_trocas": round(sum(t["diferenca_valor"] for t in trocas), 2)},
        "mercadinhos": [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({}).sort("nome", 1)],
        "funcionarios": [{"id": k, "nome": v} for k, v in sorted(funcionarios.items(), key=lambda x: x[1])],
    }
