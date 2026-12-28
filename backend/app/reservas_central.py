"""Baixa no estoque central durante a separação (pedido 13/12/2026).

Quando um ajuste (ou levantamento) deixa um lote do central com MENOS do que já está reservado para os mercadinhos
(separações "A separar" ou "Separadas"), o que faltou sai da separação e passa para a compra no mercado, para o
mesmo mercadinho, na mesma quantidade.
Ex.: creme de leite tinha 3 no central, todos reservados; na contagem só havia 2; ajustou para 2 -> a separação
fica com 2 e o Comprar no mercado ganha +1 para aquele mercadinho.

Ordem de corte: primeiro o que ainda está "A separar", depois o "Separado"; dentro disso, os mercadinhos não
prioritários antes do prioritário.

Transferência pedida (27/12/2026): perde só depois das reservas da lista, e o que faltou NÃO vai para a compra (foi uma
escolha de mandar aquele lote, não uma necessidade da lista).
"""
import uuid
from datetime import datetime, timezone

from .auditoria import registrar
from .calculos import custo_de_compra
from .db import marca_teste
from .routers.parametros import ler_parametros

# compra ainda em aberto, que pode receber a quantidade a mais
EM_ABERTO = ("a_comprar", "indo_buscar", "nao_encontrado")


async def _somar_na_compra(db, s: dict, falta: int, usuario: dict, agora: datetime) -> None:
    destino = {"mercadinho_id": s["mercadinho_id"], "mercadinho_nome": s.get("mercadinho_nome"),
               "prioritario": bool(s.get("prioritario")), "quantidade": falta}
    filtro = {"ativa": True, "produto_codigo": s["produto_codigo"], "situacao": {"$in": list(EM_ABERTO)},
              "destino": {"$ne": "central"}}
    # prefere o item que já leva o produto para este mercadinho
    item = await db.itens_compra.find_one({**filtro, "destinos.mercadinho_id": s["mercadinho_id"]}) or \
        await db.itens_compra.find_one(filtro)
    if item:
        destinos = [dict(d) for d in item.get("destinos") or []]
        d = next((d for d in destinos if d["mercadinho_id"] == s["mercadinho_id"]), None)
        if d:
            d["quantidade"] += falta
        else:
            destinos.append(destino)
        await db.itens_compra.update_one({"_id": item["_id"]}, {"$inc": {"quantidade": falta},
                                                                "$set": {"destinos": destinos}})
        return
    prod = await db.produtos.find_one({"codigo": s["produto_codigo"]}) or {}
    vendas = [p["preco_venda"] async for p in db.precos_mercadinho.find({"produto_codigo": s["produto_codigo"]})
              if p.get("preco_venda") is not None]
    venda = max(vendas) if vendas else prod.get("preco_venda")
    preco, _ = custo_de_compra(prod.get("preco_compra"), venda, (await ler_parametros())["percentual_custo"])
    destino.update({"preco_compra": preco, "preco_venda": venda, "quebra": 0, "quebra_ocorrencia": 0})
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    await db.itens_compra.insert_one(marca_teste({
        "_id": str(uuid.uuid4()), "geracao_id": s.get("geracao_id") or (g["_id"] if g else None), "ativa": True,
        "situacao": "a_comprar", "produto_codigo": s["produto_codigo"],
        "produto_nome": s.get("produto_nome") or prod.get("nome"), "codigo_barras": s.get("codigo_barras") or prod.get("codigo_barras"),
        "categoria": prod.get("categoria"), "preco_compra": preco, "preco_venda": venda, "quantidade": falta,
        "destinos": [destino], "origem": "ajuste_central", "criado_em": agora, "criado_por_nome": usuario["nome"],
    }))


async def acertar_reservas(db, produto_codigo: str, usuario: dict) -> list[dict]:
    """Depois de uma baixa no central: corta das separações o que o lote não tem mais e manda para a compra.

    Devolve o que mudou: [{mercadinho_nome, produto_nome, de, para, para_compra}]."""
    agora = datetime.now(timezone.utc)
    lotes = {l["_id"]: l["quantidade"] async for l in db.lotes_central.find({"produto_codigo": produto_codigo})}
    seps = [s async for s in db.separacoes.find({"produto_codigo": produto_codigo,
                                                  "situacao": {"$in": ["reservada", "separada"]},
                                                  "origem": {"$nin": ["pausa", "compra"]}})]
    por_lote: dict[str, list] = {}
    for s in seps:
        if s.get("lote_id"):
            por_lote.setdefault(s["lote_id"], []).append(s)
    mudancas = []
    for lote_id, lista in por_lote.items():
        excesso = sum(s["quantidade"] for s in lista) - lotes.get(lote_id, 0)
        if excesso <= 0:
            continue
        lista.sort(key=lambda s: (s["situacao"] == "separada", s.get("origem") == "transferencia", bool(s.get("prioritario")), s.get("mercadinho_nome") or ""))
        for s in lista:
            if excesso <= 0:
                break
            corte = min(excesso, s["quantidade"])
            fica = s["quantidade"] - corte
            mud = {"$set": {"quantidade": fica, "cortado_por_ajuste": s.get("cortado_por_ajuste", 0) + corte,
                            "ajustado_em": agora, "ajustado_por_nome": usuario["nome"]}}
            if fica == 0:
                mud["$set"].update({"situacao": "cancelada", "cancelada_em": agora, "cancelada_motivo": "ajuste_central"})
            r = await db.separacoes.update_one({"_id": s["_id"], "situacao": s["situacao"], "quantidade": s["quantidade"]}, mud)
            if not r.modified_count:
                continue  # mudou ao mesmo tempo (ex.: foi enviada); não mexe
            para_compra = 0 if s.get("origem") == "transferencia" else corte
            if para_compra:
                await _somar_na_compra(db, s, para_compra, usuario, agora)
            excesso -= corte
            mudancas.append({"mercadinho_nome": s.get("mercadinho_nome"), "produto_nome": s.get("produto_nome"),
                             "de": s["quantidade"], "para": fica, "para_compra": para_compra})
            await registrar("separacao_ajustada_central", usuario, "separacao", s["_id"],
                            {"produto": produto_codigo, "mercadinho": s.get("mercadinho_nome"),
                             "de": s["quantidade"], "para": fica, "para_compra": para_compra})
    return mudancas
