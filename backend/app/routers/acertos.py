"""Levantamento de quebras do estoque central (antes "Acerto de estoque").

Regras combinadas com o Marcone:
- 30/11/2026: vale só para o estoque central e é separado da Conferência física (não é contagem cega);
  o saldo só muda quando o levantamento é CONCLUÍDO (fechado); no central não é preciso motivo
  (no histórico aparece "Acerto: para mais" ou "Acerto: para menos");
- 03/12/2026: passou a se chamar "Levantamento de quebras" e substitui o Acerto de estoque. A lista já abre
  com a quantidade editável (começa no saldo) e os botões − e +; tem 3 abas: "Todos os produtos" (sem
  diferença), "Menor" (contou menos que o saldo) e "Maior" (contou mais). Ao mudar a quantidade o produto vai
  para a aba certa. O que foi mexido é salvo ao sair da tela (vários produtos de uma vez).

A diferença de cada produto é a quantidade informada menos o saldo no momento em que o produto foi salvo.
Assim, uma entrada ou um envio feitos entre salvar e concluir não são apagados pelo levantamento.
Só um levantamento aberto por vez. Nomes internos (acertos, acerto_itens, permissão acerto_estoque) mantidos
para não perder os dados já gravados.
"""
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..calculos import custo_de_compra
from ..db import get_db, marca_teste
from ..security import exige
from ..util import saida
from .central import entrar_no_central, sair_do_central
from .parametros import ler_parametros

router = APIRouter(prefix="/acertos", tags=["acerto de estoque"])
pode = exige("acerto_estoque")


class ItemAcerto(BaseModel):
    produto_codigo: str
    quantidade: int = Field(ge=0)


class ItensAcerto(BaseModel):
    itens: list[ItemAcerto] = Field(min_length=1)


async def _acerto(aid: str, aberto: bool = False) -> dict:
    a = await get_db().acertos.find_one({"_id": aid})
    if not a:
        raise HTTPException(404, "Levantamento não encontrado.")
    if aberto and a["situacao"] != "aberto":
        textos = {"fechando": "está sendo concluído", "fechado": "já foi concluído", "cancelado": "foi cancelado"}
        raise HTTPException(409, f"Este levantamento {textos.get(a['situacao'], 'não está aberto')}.")
    return a


async def _produtos_do_central() -> dict[str, dict]:
    """Produtos do central: os do cadastro do central (planograma) e os que têm saldo, com o saldo atual."""
    db = get_db()
    res: dict[str, dict] = {}
    async for p in db.produtos_central.find({"ativo": {"$ne": False}}):
        res[p["produto_codigo"]] = {"produto_codigo": p["produto_codigo"], "produto_nome": p.get("nome"), "saldo": 0}
    async for lote in db.lotes_central.find({"quantidade": {"$gt": 0}}):
        d = res.setdefault(lote["produto_codigo"], {"produto_codigo": lote["produto_codigo"],
                                                    "produto_nome": lote.get("produto_nome"), "saldo": 0})
        d["saldo"] += lote["quantidade"]
        d["produto_nome"] = d["produto_nome"] or lote.get("produto_nome")
    if res:
        async for p in db.produtos.find({"codigo": {"$in": list(res)}}):
            d = res[p["codigo"]]
            d["produto_nome"] = d["produto_nome"] or p.get("nome")
            d["codigo_barras"] = p.get("codigo_barras")
    return res


async def _saldo(codigo: str) -> int:
    total = 0
    async for lote in get_db().lotes_central.find({"produto_codigo": codigo, "quantidade": {"$gt": 0}}):
        total += lote["quantidade"]
    return total


def aba_de(diferenca: int | None) -> str:
    if diferenca is None or diferenca == 0:
        return "todos"
    return "menor" if diferenca < 0 else "maior"


async def montar(a: dict) -> dict:
    """Todos os produtos do central com a aba de cada um. Aberto: inclui os ainda não mexidos (quantidade começa
    no saldo). Fechado/cancelado: só os que foram salvos."""
    db = get_db()
    salvos = [saida(i) async for i in db.acerto_itens.find({"acerto_id": a["_id"]})]
    por_codigo = {i["produto_codigo"]: i for i in salvos}
    produtos: list[dict] = []
    for i in salvos:
        produtos.append({**i, "saldo": i["saldo_ao_salvar"], "salvo": True, "aba": aba_de(i["diferenca"])})
    if a["situacao"] == "aberto":
        for c, p in (await _produtos_do_central()).items():
            if c not in por_codigo:
                produtos.append({**p, "quantidade": p["saldo"], "diferenca": 0, "salvo": False, "aba": "todos"})
    produtos.sort(key=lambda p: (p.get("produto_nome") or "").lower())
    menor = [p for p in produtos if p["aba"] == "menor"]
    maior = [p for p in produtos if p["aba"] == "maior"]
    anterior = await db.acertos.find_one({"situacao": "fechado", "_id": {"$ne": a["_id"]},
                                          "fechado_em": {"$lt": a.get("criado_em")}}, sort=[("fechado_em", -1)])
    return {
        "acerto": saida(dict(a)), "produtos": produtos,
        "ultima_contagem": anterior["fechado_em"] if anterior else None,
        "resumo": {
            "salvos": len(salvos), "todos": len(produtos) - len(menor) - len(maior),
            "menor": len(menor), "maior": len(maior),
            "para_menos": -sum(p["diferenca"] for p in menor), "para_mais": sum(p["diferenca"] for p in maior),
        },
    }


@router.get("")
async def listar(_: dict = Depends(pode)):
    """O levantamento aberto (se houver), os últimos concluídos e a data da última contagem."""
    db = get_db()
    aberto = await db.acertos.find_one({"situacao": {"$in": ["aberto", "fechando"]}})
    fechados = [saida(a) async for a in db.acertos.find({"situacao": "fechado"}).sort("fechado_em", -1).limit(20)]
    return {"aberto": saida(aberto) if aberto else None, "fechados": fechados,
            "ultima_contagem": fechados[0]["fechado_em"] if fechados else None}


@router.post("", status_code=201)
async def criar(usuario: dict = Depends(pode)):
    db = get_db()
    if await db.acertos.find_one({"situacao": {"$in": ["aberto", "fechando"]}}):
        raise HTTPException(409, "Já existe um levantamento aberto. Continue o que está aberto ou cancele-o.")
    ultimo = await db.acertos.find_one({}, sort=[("numero", -1)])
    a = marca_teste({
        "_id": str(uuid.uuid4()), "numero": (ultimo or {}).get("numero", 0) + 1, "situacao": "aberto",
        "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
    })
    await db.acertos.insert_one(a)
    await registrar("acerto_aberto", usuario, "acerto", a["_id"], {"numero": a["numero"]})
    return await montar(a)


@router.get("/{aid}")
async def ver(aid: str, _: dict = Depends(pode)):
    return await montar(await _acerto(aid))


@router.get("/{aid}/buscar")
async def buscar(aid: str, busca: str, _: dict = Depends(pode)):
    """Acha um produto do cadastro geral para incluir no levantamento (por nome, código ou código de barras)."""
    await _acerto(aid, aberto=True)
    termo = busca.strip()
    if len(termo) < 2:
        return []
    rx = {"$regex": re.escape(termo), "$options": "i"}
    db = get_db()
    res = []
    async for p in db.produtos.find({"$or": [{"nome": rx}, {"codigo": rx}, {"codigo_barras": rx}]}).sort("nome", 1).limit(20):
        res.append({"produto_codigo": p["codigo"], "produto_nome": p.get("nome"),
                    "codigo_barras": p.get("codigo_barras"), "saldo": await _saldo(p["codigo"])})
    return res


@router.put("/{aid}/itens")
async def salvar_itens(aid: str, dados: ItensAcerto, usuario: dict = Depends(pode)):
    """Salva de uma vez as quantidades mexidas na tela (é chamado ao sair). O saldo ainda não muda."""
    await _acerto(aid, aberto=True)
    db = get_db()
    agora = datetime.now(timezone.utc)
    ultimos = {i.produto_codigo.strip(): i.quantidade for i in dados.itens}  # se repetir, vale o último
    for codigo, quantidade in ultimos.items():
        produto = await db.produtos.find_one({"codigo": codigo})
        lote = await db.lotes_central.find_one({"produto_codigo": codigo}, sort=[("quantidade", -1)])
        central = await db.produtos_central.find_one({"produto_codigo": codigo})
        if not (produto or lote or central):
            raise HTTPException(422, f"Produto {codigo} não encontrado.")
    for codigo, quantidade in ultimos.items():
        produto = await db.produtos.find_one({"codigo": codigo})
        lote = await db.lotes_central.find_one({"produto_codigo": codigo}, sort=[("quantidade", -1)])
        central = await db.produtos_central.find_one({"produto_codigo": codigo})
        nome = (produto or {}).get("nome") or (lote or {}).get("produto_nome") or (central or {}).get("nome")
        saldo = await _saldo(codigo)
        campos = {
            "produto_nome": nome, "codigo_barras": (produto or {}).get("codigo_barras"),
            "saldo_ao_salvar": saldo, "quantidade": quantidade, "diferenca": quantidade - saldo,
            "conferido_por_id": usuario["_id"], "conferido_por_nome": usuario["nome"], "conferido_em": agora,
        }
        await db.acerto_itens.update_one(
            {"acerto_id": aid, "produto_codigo": codigo},
            {"$set": campos, "$setOnInsert": marca_teste({"_id": str(uuid.uuid4())})}, upsert=True)
    await db.acertos.update_one({"_id": aid}, {"$set": {"atualizado_em": agora}})
    return await montar(await _acerto(aid))


@router.delete("/{aid}/itens/{codigo}")
async def voltar_item(aid: str, codigo: str, _: dict = Depends(pode)):
    """Desfaz o que foi salvo do produto (ele volta ao saldo, na aba "Todos os produtos")."""
    await _acerto(aid, aberto=True)
    await get_db().acerto_itens.delete_one({"acerto_id": aid, "produto_codigo": codigo})
    return await montar(await _acerto(aid))


async def _custo(codigo: str) -> float:
    """Custo para uma entrada: o do lote do produto; sem lote, o do cadastro (ou o percentual sobre a venda)."""
    db = get_db()
    lote = await db.lotes_central.find_one({"produto_codigo": codigo}, sort=[("atualizado_em", -1)])
    if lote and lote.get("custo_unitario"):
        return lote["custo_unitario"]
    produto = await db.produtos.find_one({"codigo": codigo}) or {}
    pct = (await ler_parametros())["percentual_custo"]
    return custo_de_compra(produto.get("preco_compra"), produto.get("preco_venda"), pct)[0] or 0


@router.post("/{aid}/fechar")
async def fechar(aid: str, usuario: dict = Depends(pode)):
    """Aplica no saldo do central a diferença de cada produto conferido."""
    a = await _acerto(aid, aberto=True)
    db = get_db()
    itens = [i async for i in db.acerto_itens.find({"acerto_id": aid})]
    if not itens:
        raise HTTPException(422, "Mexa em pelo menos um produto antes de concluir o levantamento.")
    r = await db.acertos.update_one({"_id": aid, "situacao": "aberto"}, {"$set": {"situacao": "fechando"}})
    if not r.modified_count:
        raise HTTPException(409, "Este levantamento já está sendo concluído.")
    motivo = f"Levantamento de quebras nº {a['numero']}"
    ajustes, mais, menos = 0, 0, 0
    try:
        for i in itens:
            if i.get("aplicado_em"):
                continue  # já aplicado numa tentativa anterior
            dif = i["diferenca"]
            aplicado = 0
            extra = {"acerto_id": aid, "acerto_item_id": i["_id"]}
            if dif < 0:
                lote = await db.lotes_central.find_one({"produto_codigo": i["produto_codigo"], "quantidade": {"$gt": 0}})
                if lote:
                    aplicado = -min(-dif, lote["quantidade"])  # nunca deixa o saldo negativo
                    await sair_do_central(usuario, lote["_id"], -aplicado, "acerto_saida", motivo, "Levantamento de quebras", extra)
                    menos += -aplicado
            elif dif > 0:
                produto = await db.produtos.find_one({"codigo": i["produto_codigo"]}) or \
                    {"codigo": i["produto_codigo"], "nome": i["produto_nome"]}
                lote = await db.lotes_central.find_one({"produto_codigo": i["produto_codigo"], "quantidade": {"$gt": 0}})
                await entrar_no_central(usuario, produto, dif, lote.get("validade") if lote else None,
                                        await _custo(i["produto_codigo"]), motivo,
                                        tipo="acerto_entrada", origem="Levantamento de quebras", extra=extra)
                aplicado = dif
                mais += dif
            if aplicado:
                ajustes += 1
            await db.acerto_itens.update_one({"_id": i["_id"]}, {"$set": {
                "aplicado": aplicado, "aplicado_em": datetime.now(timezone.utc)}})
    except Exception:
        await db.acertos.update_one({"_id": aid}, {"$set": {"situacao": "aberto"}})
        raise
    agora = datetime.now(timezone.utc)
    await db.acertos.update_one({"_id": aid}, {"$set": {
        "situacao": "fechado", "fechado_em": agora, "fechado_por_id": usuario["_id"], "fechado_por_nome": usuario["nome"],
        "ajustes": ajustes, "unidades_para_mais": mais, "unidades_para_menos": menos}})
    await registrar("acerto_fechado", usuario, "acerto", aid, {"numero": a["numero"], "conferidos": len(itens),
                                                              "ajustes": ajustes, "para_mais": mais, "para_menos": menos})
    return await montar(await _acerto(aid))


@router.post("/{aid}/cancelar")
async def cancelar(aid: str, usuario: dict = Depends(pode)):
    """Descarta o levantamento aberto sem mexer no saldo."""
    a = await _acerto(aid, aberto=True)
    await get_db().acertos.update_one({"_id": aid}, {"$set": {
        "situacao": "cancelado", "cancelado_em": datetime.now(timezone.utc), "cancelado_por_nome": usuario["nome"]}})
    await registrar("acerto_cancelado", usuario, "acerto", aid, {"numero": a["numero"]})
    return {"ok": True}
