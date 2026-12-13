"""Base de perdas das ocorrências (pedido do Marcone, 05/12/2026).

Regras combinadas:
- ao concluir a ocorrência, os produtos que a pessoa levou sem pagar entram na base de perdas;
- os produtos só saem da base quando a dívida da ocorrência é quitada inteira (pagamento parcial não tira nada);
- se o orçamento for cancelado (desistiu de cobrar), os produtos ficam como perda definitiva.

A base é lida direto dos orçamentos das ocorrências concluídas, assim alterações no orçamento, pagamentos e
estornos já aparecem sem precisar copiar nada: pendente = na base, pago = saiu, cancelado = perda definitiva.
O valor é pelo preço de venda (sem o acréscimo da cobrança).
"""
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends

from ..config import settings
from ..db import get_db
from ..security import exige
from ..verificacao import marcar_itens

router = APIRouter(prefix="/perdas", tags=["base de perdas"])
pode = exige("base_perdas")

SITUACAO_ORCAMENTO = {"pendente": "base", "pago": "saiu", "cancelado": "definitiva"}


def _limite(d: date, fim: bool = False) -> datetime:
    fuso = ZoneInfo(settings.fuso)
    return datetime.combine(d + timedelta(days=1) if fim else d, time.min, fuso)


@router.get("")
async def base_perdas(situacao: Literal["base", "saiu", "definitiva"] = "base", mercadinho_id: str | None = None,
                      de: date | None = None, ate: date | None = None, busca: str | None = None,
                      verificacao: Literal["verificado", "a_verificar", "parcial"] | None = None,
                      _: dict = Depends(pode)):
    db = get_db()
    filtro: dict = {"situacao": "concluida"}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if de or ate:
        filtro["data_hora"] = {**({"$gte": _limite(de)} if de else {}), **({"$lt": _limite(ate, True)} if ate else {})}
    ocorrencias = {o["_id"]: o async for o in db.ocorrencias.find(filtro)}
    termo = (busca or "").strip().lower()
    totais = {k: {"unidades": 0, "valor": 0.0} for k in SITUACAO_ORCAMENTO.values()}
    linhas, por_produto = [], {}
    orcamentos = [o async for o in db.orcamentos.find({"ocorrencia_id": {"$in": list(ocorrencias)},
                                                       "situacao": {"$in": list(SITUACAO_ORCAMENTO)}})]
    await marcar_itens(db, orcamentos)  # verificado pelo levantamento de quebras (07/12/2026)
    for orc in orcamentos:
        sit = SITUACAO_ORCAMENTO[orc["situacao"]]
        oc = ocorrencias[orc["ocorrencia_id"]]
        for i in orc.get("itens", []):
            if i.get("tipo") == "pago":
                continue
            if termo and termo not in (i.get("produto_nome") or "").lower() and termo not in i["produto_codigo"]:
                continue
            # filtro Verificação (13/12/2026): vazio = todos, como antes
            if verificacao and i.get("verificacao") != verificacao:
                continue
            valor = round(i["quantidade"] * (i.get("preco_venda") or 0), 2)
            totais[sit]["unidades"] += i["quantidade"]
            totais[sit]["valor"] = round(totais[sit]["valor"] + valor, 2)
            if sit != situacao:
                continue
            linhas.append({"ocorrencia_id": oc["_id"], "numero": oc.get("numero"), "data_hora": oc["data_hora"],
                           "mercadinho_id": oc["mercadinho_id"], "mercadinho_nome": oc.get("mercadinho_nome"),
                           "pessoa_rotulo": oc.get("pessoa_rotulo"), "produto_codigo": i["produto_codigo"],
                           "produto_nome": i.get("produto_nome"), "quantidade": i["quantidade"],
                           "preco_venda": i.get("preco_venda"), "valor": valor, "situacao": sit,
                           "verificado": i.get("verificado", 0), "verificacao": i.get("verificacao"),
                           "saldo": orc.get("saldo"), "pago": orc.get("pago") or 0,
                           "saiu_em": orc.get("pago_em") if sit == "saiu" else orc.get("cancelado_em") if sit == "definitiva" else None})
            p = por_produto.setdefault(i["produto_codigo"], {"produto_codigo": i["produto_codigo"],
                                                             "produto_nome": i.get("produto_nome"), "quantidade": 0, "valor": 0.0})
            p["quantidade"] += i["quantidade"]
            p["valor"] = round(p["valor"] + valor, 2)
    linhas.sort(key=lambda x: (x["data_hora"], x["produto_nome"] or ""), reverse=True)
    return {"situacao": situacao, "verificacao": verificacao, "linhas": linhas,
            "produtos": sorted(por_produto.values(), key=lambda p: (-p["valor"], p["produto_nome"] or "")),
            "totais": totais,
            "mercadinhos": [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({}).sort("nome", 1)]}
