"""Fase 3 — Conferência física (3.1) e vínculo de troca (3.2).

Regras combinadas com o Marcone (30/11/2026, "pode seguir" nas recomendações):
- a conferência é feita por mercadinho ou no estoque central; pode ser parcial (só conta o que quiser);
- quantidade do sistema: no mercadinho, a "Qtd. Atual" do último picklist; na falta, a do "Produtos a vencer";
  sem nenhuma das duas, o produto fica "sem quantidade no sistema" (a contagem é registrada mesmo assim);
  no central, o saldo do lote. A quantidade é guardada no momento da contagem;
- contagem cega: enquanto conta, a pessoa não vê a quantidade do sistema; a diferença aparece ao terminar;
- falta pede motivo (quebra, furto ou perda); sobra é marcada como "sobra" automaticamente;
- cada contagem grava quem contou, e a divergência fica atribuída a quem contou o item;
- valor pelo custo: no mercadinho, preço de venda da tabela dele × percentual; no central, custo do lote;
- só o central tem o saldo ajustado pelo app (ao finalizar, com o motivo no histórico do central);
  no mercadinho a conferência só registra (o ajuste é feito no TouchPay);
- troca: liga um produto que faltou a outro que sobrou, na mesma conferência, na menor quantidade entre a
  falta e a sobra que ainda não foram trocadas; o que é trocado sai das perdas.

Situações: contando -> revisao (diferenças à mostra, motivos e trocas) -> finalizada; ou cancelada.
"""
import re
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..calculos import custo_de_compra, valor
from ..db import get_db, marca_teste
from ..validades_mercadinho import registros_validade
from ..security import exige
from ..util import saida
from .central import LOCAL as LOCAL_CENTRAL, entrar_no_central, sair_do_central
from .parametros import ler_parametros

router = APIRouter(prefix="/conferencias", tags=["conferência"])
pode = exige("conferencia")

MOTIVOS_FALTA = {"quebra": "Quebra", "furto": "Furto", "perda": "Perda"}
MOTIVOS = {**MOTIVOS_FALTA, "sobra": "Sobra", "furto_pendente": "Furto/pendente", "recuperado": "Recuperado"}
ABERTAS = ("contando", "revisao")


class NovaConferencia(BaseModel):
    local: Literal["mercadinho", "central"]
    mercadinho_id: str | None = None


class Contagem(BaseModel):
    produto_codigo: str
    quantidade_contada: int = Field(ge=0)


class Motivo(BaseModel):
    motivo: Literal["quebra", "furto", "perda"]


class NovaTroca(BaseModel):
    falta_item_id: str
    sobra_item_id: str


async def _conferencia(cid: str, situacoes: tuple[str, ...] | None = None) -> dict:
    c = await get_db().conferencias.find_one({"_id": cid})
    if not c:
        raise HTTPException(404, "Conferência não encontrada.")
    if situacoes and c["situacao"] not in situacoes:
        textos = {"contando": "ainda está na contagem", "revisao": "já terminou a contagem",
                  "finalizando": "está sendo finalizada", "finalizada": "já foi finalizada",
                  "cancelada": "foi cancelada"}
        raise HTTPException(409, f"Esta conferência {textos[c['situacao']]}.")
    return c


def _nome_local(c: dict) -> str:
    return LOCAL_CENTRAL if c["local"] == "central" else c.get("mercadinho_nome") or "Mercadinho"


async def _sistema(c: dict, codigo: str) -> dict:
    """Quantidade do sistema, custo e preço de venda do produto no local da conferência."""
    db = get_db()
    pct = (await ler_parametros())["percentual_custo"]
    produto = await db.produtos.find_one({"codigo": codigo}) or {}
    if c["local"] == "central":
        lote = await db.lotes_central.find_one({"produto_codigo": codigo, "quantidade": {"$gt": 0}})
        custo = lote["custo_unitario"] if lote else custo_de_compra(produto.get("preco_compra"), produto.get("preco_venda"), pct)[0]
        return {"quantidade_sistema": lote["quantidade"] if lote else 0, "origem_sistema": "central",
                "lote_id": lote["_id"] if lote else None, "custo_unitario": custo,
                "preco_venda": produto.get("preco_venda"), "produto_nome": (lote or {}).get("produto_nome") or produto.get("nome"),
                "codigo_barras": produto.get("codigo_barras")}
    mid = c["mercadinho_id"]
    e = await db.estoque_mercadinho.find_one({"mercadinho_id": mid, "produto_codigo": codigo})
    qtd, origem = None, None
    if e and e.get("ativo") and e.get("estoque_local") is not None:
        qtd, origem = e["estoque_local"], "picklist"
    vals = [v async for v in registros_validade(mid, codigo)]
    if qtd is None and vals:
        qtd, origem = sum(v.get("quantidade") or 0 for v in vals), "produtos_a_vencer"
    preco = await db.precos_mercadinho.find_one({"mercadinho_id": mid, "produto_codigo": codigo})
    preco_venda = preco["preco_venda"] if preco else produto.get("preco_venda")
    custo = custo_de_compra(None, preco_venda, pct)[0]
    nome = (e or {}).get("nome") or (vals[0].get("nome") if vals else None) or produto.get("nome")
    return {"quantidade_sistema": qtd, "origem_sistema": origem, "lote_id": None, "custo_unitario": custo,
            "preco_venda": preco_venda, "produto_nome": nome,
            "codigo_barras": (e or {}).get("codigo_barras") or produto.get("codigo_barras")}


def _item_saida(i: dict, cega: bool) -> dict:
    d = saida(dict(i))
    if cega:  # contagem cega: nada do sistema enquanto conta
        for k in ("quantidade_sistema", "origem_sistema", "diferenca", "valor_diferenca", "motivo", "quantidade_troca",
                  "quantidade_perda", "valor_perda"):
            d.pop(k, None)
    return d


def _recalcula(i: dict) -> dict:
    """Campos derivados do item: diferença, o que ainda é perda depois das trocas e o valor."""
    sist = i.get("quantidade_sistema")
    dif = None if sist is None else i["quantidade_contada"] - sist
    troca = i.get("quantidade_troca") or 0
    custo = i.get("custo_unitario") or 0
    i["diferenca"] = dif
    i["valor_diferenca"] = None if dif is None else valor(dif, custo) * (1 if dif >= 0 else -1)
    restante = 0 if not dif else abs(dif) - troca
    i["quantidade_perda"] = restante if dif and dif < 0 else 0
    i["quantidade_sobra"] = restante if dif and dif > 0 else 0
    i["valor_perda"] = valor(i["quantidade_perda"], custo)
    if dif and dif > 0:
        i["motivo"] = "sobra"
    elif not dif:
        i["motivo"] = None
    return i


async def montar(c: dict) -> dict:
    db = get_db()
    cega = c["situacao"] == "contando"
    itens = [i async for i in db.conferencia_itens.find({"conferencia_id": c["_id"]}).sort("produto_nome", 1)]
    trocas = [saida(t) async for t in db.trocas.find({"conferencia_id": c["_id"]}).sort("criado_em", 1)]
    res = {"conferencia": saida(dict(c)), "itens": [_item_saida(i, cega) for i in itens],
           "trocas": [] if cega else trocas}
    if not cega:
        com_dif = [i for i in itens if i.get("diferenca")]
        res["resumo"] = {
            "contados": len(itens), "com_divergencia": len(com_dif),
            "sem_sistema": sum(1 for i in itens if i.get("quantidade_sistema") is None),
            "unidades_falta": sum(i["quantidade_perda"] for i in itens),
            "valor_falta": round(sum(i["valor_perda"] for i in itens), 2),
            "unidades_sobra": sum(i["quantidade_sobra"] for i in itens),
            "unidades_troca": sum(t["quantidade"] for t in trocas),
            "faltas_sem_motivo": sum(1 for i in itens if i["quantidade_perda"] > 0 and not i.get("motivo")),
        }
    return res


@router.get("")
async def listar(local: Literal["mercadinho", "central"] | None = None, mercadinho_id: str | None = None,
                 situacao: str | None = None, _: dict = Depends(pode)):
    filtro: dict = {}
    if local:
        filtro["local"] = local
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if situacao:
        filtro["situacao"] = situacao
    return [saida(c) async for c in get_db().conferencias.find(filtro).sort("criado_em", -1).limit(50)]


@router.get("/locais")
async def locais(_: dict = Depends(pode)):
    """Mercadinhos ativos e as conferências em andamento, para a tela inicial da conferência."""
    db = get_db()
    mercs = [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1)]
    abertas = [saida(c) async for c in db.conferencias.find({"situacao": {"$in": list(ABERTAS)}}).sort("criado_em", -1)]
    return {"mercadinhos": mercs, "abertas": abertas}


@router.post("", status_code=201)
async def abrir(dados: NovaConferencia, usuario: dict = Depends(pode)):
    db = get_db()
    doc = {"local": dados.local, "mercadinho_id": None, "mercadinho_nome": None}
    if dados.local == "mercadinho":
        m = await db.mercadinhos.find_one({"_id": dados.mercadinho_id, "ativo": True}) if dados.mercadinho_id else None
        if not m:
            raise HTTPException(422, "Escolha um mercadinho ativo.")
        doc.update(mercadinho_id=m["_id"], mercadinho_nome=m["nome"])
    aberta = await db.conferencias.find_one({"local": dados.local, "mercadinho_id": doc["mercadinho_id"], "situacao": {"$in": list(ABERTAS)}})
    if aberta:
        raise HTTPException(409, f"Já existe uma conferência aberta em {_nome_local(aberta)}. Continue ou cancele a anterior.")
    doc = marca_teste({**doc, "_id": str(uuid.uuid4()), "situacao": "contando", "criado_em": datetime.now(timezone.utc),
                       "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    await db.conferencias.insert_one(doc)
    await registrar("conferencia_aberta", usuario, "conferencia", doc["_id"], {"local": _nome_local(doc)})
    return await montar(doc)


@router.get("/{cid}")
async def detalhe(cid: str, _: dict = Depends(pode)):
    return await montar(await _conferencia(cid))


@router.get("/{cid}/produtos")
async def produtos(cid: str, busca: str | None = None, _: dict = Depends(pode)):
    """Produtos para contar: os do local (picklist e "Produtos a vencer", ou cadastro e lotes do central) e, com busca,
    qualquer produto do cadastro geral. Não traz a quantidade do sistema (contagem cega)."""
    c = await _conferencia(cid)
    db = get_db()
    contados = {i["produto_codigo"] async for i in db.conferencia_itens.find({"conferencia_id": cid}, {"produto_codigo": 1})}
    lista: dict[str, dict] = {}

    def add(codigo, nome, barras):
        if codigo and codigo not in lista:
            lista[codigo] = {"produto_codigo": codigo, "produto_nome": nome, "codigo_barras": barras, "contado": codigo in contados}

    if c["local"] == "central":  # cadastro do central (planograma) e os que têm saldo
        async for pc in db.produtos_central.find({"ativo": {"$ne": False}}):
            add(pc["produto_codigo"], pc.get("nome"), None)
        async for l in db.lotes_central.find({"quantidade": {"$gt": 0}}):
            add(l["produto_codigo"], l.get("produto_nome"), None)
    else:
        async for e in db.estoque_mercadinho.find({"mercadinho_id": c["mercadinho_id"], "ativo": True}):
            add(e["produto_codigo"], e.get("nome"), e.get("codigo_barras"))
        async for v in registros_validade(c["mercadinho_id"]):
            add(v["produto_codigo"], v.get("nome"), None)
    if busca and busca.strip():
        b = busca.strip()
        termo = re.compile(re.escape(b), re.I)
        lista = {k: p for k, p in lista.items()
                 if p["produto_codigo"] == b or p.get("codigo_barras") == b or termo.search(p.get("produto_nome") or "")}
        async for p in db.produtos.find({"$or": [{"codigo": b}, {"codigo_barras": b}, {"nome": {"$regex": re.escape(b), "$options": "i"}}]}).limit(20):
            add(p["codigo"], p["nome"], p.get("codigo_barras"))
    return sorted(lista.values(), key=lambda p: (p["contado"], p["produto_nome"] or ""))


@router.put("/{cid}/itens")
async def contar(cid: str, dados: Contagem, usuario: dict = Depends(pode)):
    """Grava (ou corrige) a contagem de um produto. A quantidade do sistema é guardada agora, sem ser mostrada."""
    c = await _conferencia(cid, ("contando",))
    db = get_db()
    codigo = dados.produto_codigo.strip()
    sist = await _sistema(c, codigo)
    if not sist["produto_nome"]:
        raise HTTPException(422, "Produto não encontrado.")
    agora = datetime.now(timezone.utc)
    atual = await db.conferencia_itens.find_one({"conferencia_id": cid, "produto_codigo": codigo})
    item = {**(atual or {}), **sist, "conferencia_id": cid, "produto_codigo": codigo, "local": c["local"],
            "mercadinho_id": c["mercadinho_id"], "mercadinho_nome": c["mercadinho_nome"],
            "quantidade_contada": dados.quantidade_contada, "contado_por_id": usuario["_id"],
            "contado_por_nome": usuario["nome"], "contado_em": agora, "quantidade_troca": 0}
    _recalcula(item)
    if atual:
        await db.conferencia_itens.replace_one({"_id": atual["_id"]}, item)
    else:
        item = marca_teste({**item, "_id": str(uuid.uuid4())})
        await db.conferencia_itens.insert_one(item)
    return _item_saida(item, cega=True)


@router.delete("/{cid}/itens/{item_id}")
async def apagar_contagem(cid: str, item_id: str, _: dict = Depends(pode)):
    await _conferencia(cid, ("contando",))
    r = await get_db().conferencia_itens.delete_one({"_id": item_id, "conferencia_id": cid})
    if not r.deleted_count:
        raise HTTPException(404, "Contagem não encontrada.")
    return {"ok": True}


@router.post("/{cid}/terminar-contagem")
async def terminar_contagem(cid: str, usuario: dict = Depends(pode)):
    """Fecha a contagem e mostra as diferenças. Depois disso não dá para recontar nesta conferência."""
    c = await _conferencia(cid, ("contando",))
    db = get_db()
    if not await db.conferencia_itens.count_documents({"conferencia_id": cid}):
        raise HTTPException(422, "Conte pelo menos um produto antes de terminar.")
    agora = datetime.now(timezone.utc)
    await db.conferencias.update_one({"_id": cid}, {"$set": {"situacao": "revisao", "contagem_terminada_em": agora,
                                                            "contagem_terminada_por_nome": usuario["nome"]}})
    await registrar("conferencia_contagem_terminada", usuario, "conferencia", cid, {"local": _nome_local(c)})
    return await montar(await _conferencia(cid))


@router.put("/{cid}/itens/{item_id}/motivo")
async def marcar_motivo(cid: str, item_id: str, dados: Motivo, usuario: dict = Depends(pode)):
    await _conferencia(cid, ("revisao",))
    db = get_db()
    item = await db.conferencia_itens.find_one({"_id": item_id, "conferencia_id": cid})
    if not item:
        raise HTTPException(404, "Item não encontrado.")
    if not item.get("diferenca") or item["diferenca"] > 0:
        raise HTTPException(422, "Só o que faltou leva motivo (quebra, furto ou perda). O que sobrou fica como sobra.")
    if item.get("atribuicoes") and dados.motivo != "furto":
        raise HTTPException(422, "Este furto já está atribuído a uma pessoa. Desfaça a atribuição antes de trocar o motivo.")
    await db.conferencia_itens.update_one({"_id": item_id}, {"$set": {"motivo": dados.motivo, "motivo_por_nome": usuario["nome"]}})
    return await montar(await _conferencia(cid))


async def _reaplica_trocas(cid: str) -> None:
    db = get_db()
    usado: dict[str, int] = {}
    async for t in db.trocas.find({"conferencia_id": cid}):
        for k in ("falta_item_id", "sobra_item_id"):
            usado[t[k]] = usado.get(t[k], 0) + t["quantidade"]
    async for i in db.conferencia_itens.find({"conferencia_id": cid}):
        i["quantidade_troca"] = usado.get(i["_id"], 0)
        _recalcula(i)
        await db.conferencia_itens.replace_one({"_id": i["_id"]}, i)


@router.post("/{cid}/trocas", status_code=201)
async def trocar(cid: str, dados: NovaTroca, usuario: dict = Depends(pode)):
    """3.2 — Liga o produto que faltou ao que sobrou: a quantidade trocada sai das perdas."""
    c = await _conferencia(cid, ("revisao", "finalizada"))
    db = get_db()
    falta = await db.conferencia_itens.find_one({"_id": dados.falta_item_id, "conferencia_id": cid})
    sobra = await db.conferencia_itens.find_one({"_id": dados.sobra_item_id, "conferencia_id": cid})
    if not falta or not sobra:
        raise HTTPException(404, "Os dois produtos precisam ser da mesma conferência.")
    if not (falta.get("diferenca") or 0) < 0 or not (sobra.get("diferenca") or 0) > 0:
        raise HTTPException(422, "Escolha um produto que faltou e outro que sobrou.")
    qtd = min(falta["quantidade_perda"], sobra["quantidade_sobra"])
    if qtd <= 0:
        raise HTTPException(422, "Esta falta ou esta sobra já foi toda trocada.")
    v_falta, v_sobra = valor(qtd, falta.get("custo_unitario") or 0), valor(qtd, sobra.get("custo_unitario") or 0)
    t = marca_teste({
        "_id": str(uuid.uuid4()), "conferencia_id": cid, "local": c["local"], "mercadinho_id": c["mercadinho_id"],
        "mercadinho_nome": c["mercadinho_nome"], "quantidade": qtd,
        "falta_item_id": falta["_id"], "falta_produto_codigo": falta["produto_codigo"], "falta_produto_nome": falta["produto_nome"],
        "falta_custo_unitario": falta.get("custo_unitario"), "valor_falta": v_falta,
        "sobra_item_id": sobra["_id"], "sobra_produto_codigo": sobra["produto_codigo"], "sobra_produto_nome": sobra["produto_nome"],
        "sobra_custo_unitario": sobra.get("custo_unitario"), "valor_sobra": v_sobra,
        "diferenca_valor": round(v_sobra - v_falta, 2),
        "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
    })
    await db.trocas.insert_one(t)
    await _reaplica_trocas(cid)
    await registrar("troca_vinculada", usuario, "conferencia", cid,
                    {"faltou": falta["produto_codigo"], "sobrou": sobra["produto_codigo"], "quantidade": qtd})
    return await montar(await _conferencia(cid))


@router.delete("/{cid}/trocas/{troca_id}")
async def desfazer_troca(cid: str, troca_id: str, usuario: dict = Depends(pode)):
    await _conferencia(cid, ("revisao", "finalizada"))
    db = get_db()
    t = await db.trocas.find_one({"_id": troca_id, "conferencia_id": cid})
    if not t:
        raise HTTPException(404, "Troca não encontrada.")
    await db.trocas.delete_one({"_id": troca_id})
    await _reaplica_trocas(cid)
    await registrar("troca_desfeita", usuario, "conferencia", cid,
                    {"faltou": t["falta_produto_codigo"], "sobrou": t["sobra_produto_codigo"], "quantidade": t["quantidade"]})
    return await montar(await _conferencia(cid))


@router.post("/{cid}/finalizar")
async def finalizar(cid: str, usuario: dict = Depends(pode)):
    """Confere os motivos e, no central, ajusta o saldo de cada produto pela diferença contada."""
    c = await _conferencia(cid, ("revisao",))
    db = get_db()
    itens = [i async for i in db.conferencia_itens.find({"conferencia_id": cid})]
    sem_motivo = [i["produto_nome"] for i in itens if i["quantidade_perda"] > 0 and not i.get("motivo")]
    if sem_motivo:
        raise HTTPException(422, "Marque o motivo (quebra, furto ou perda) de: " + ", ".join(sem_motivo[:5]) +
                            (" e outros." if len(sem_motivo) > 5 else "."))
    r = await db.conferencias.update_one({"_id": cid, "situacao": "revisao"}, {"$set": {"situacao": "finalizando"}})
    if not r.modified_count:
        raise HTTPException(409, "Esta conferência já está sendo finalizada.")
    agora = datetime.now(timezone.utc)
    ajustes = 0
    try:
        if c["local"] == "central":
            for i in itens:
                dif = i.get("diferenca") or 0
                if not dif:
                    continue
                motivo = f"Conferência física: {MOTIVOS.get(i.get('motivo'), 'troca')}"
                if i.get("quantidade_troca") and i["quantidade_perda"] == 0 and i["quantidade_sobra"] == 0:
                    motivo = "Conferência física: troca"
                extra = {"conferencia_id": cid, "conferencia_item_id": i["_id"], "motivo_conferencia": i.get("motivo")}
                if dif < 0:
                    lote = await db.lotes_central.find_one({"produto_codigo": i["produto_codigo"], "quantidade": {"$gt": 0}})
                    if not lote:
                        continue  # já não há saldo para baixar
                    q = min(-dif, lote["quantidade"])
                    await sair_do_central(usuario, lote["_id"], q, "conferencia_saida", motivo, "Conferência física", extra)
                else:
                    produto = await db.produtos.find_one({"codigo": i["produto_codigo"]}) or \
                        {"codigo": i["produto_codigo"], "nome": i["produto_nome"]}
                    lote = await db.lotes_central.find_one({"produto_codigo": i["produto_codigo"], "quantidade": {"$gt": 0}})
                    validade = lote.get("validade") if lote else None
                    await entrar_no_central(usuario, produto, dif, validade, i.get("custo_unitario") or 0, motivo,
                                            tipo="conferencia_entrada", origem="Conferência física", extra=extra)
                ajustes += 1
    except Exception:
        await db.conferencias.update_one({"_id": cid}, {"$set": {"situacao": "revisao"}})
        raise
    await db.conferencia_itens.update_many({"conferencia_id": cid}, {"$set": {"finalizada_em": agora}})
    await db.conferencias.update_one({"_id": cid}, {"$set": {
        "situacao": "finalizada", "finalizada_em": agora, "finalizada_por_id": usuario["_id"],
        "finalizada_por_nome": usuario["nome"], "ajustes_central": ajustes}})
    res = await montar(await _conferencia(cid))
    await registrar("conferencia_finalizada", usuario, "conferencia", cid, {"local": _nome_local(c), **res["resumo"],
                                                                            "ajustes_central": ajustes})
    return res


@router.post("/{cid}/cancelar")
async def cancelar(cid: str, usuario: dict = Depends(pode)):
    c = await _conferencia(cid, ABERTAS)
    db = get_db()
    await db.conferencias.update_one({"_id": cid}, {"$set": {"situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc),
                                                            "cancelada_por_nome": usuario["nome"]}})
    await db.trocas.delete_many({"conferencia_id": cid})
    await registrar("conferencia_cancelada", usuario, "conferencia", cid, {"local": _nome_local(c)})
    return {"ok": True}


# ---------- Fase 4: furto atribuído a uma pessoa vira "furto/pendente" no orçamento dela ----------

class Atribuicao(BaseModel):
    pessoa_id: str
    quantidade: int = Field(gt=0)


@router.post("/{cid}/itens/{item_id}/pessoa", status_code=201)
async def atribuir_pessoa(cid: str, item_id: str, dados: Atribuicao, usuario: dict = Depends(pode)):
    from .pessoas import orcamento_aberto, recalcula
    c = await _conferencia(cid, ("revisao", "finalizada"))
    db = get_db()
    if c["local"] != "mercadinho":
        raise HTTPException(422, "Só a conferência de mercadinho atribui furto a uma pessoa.")
    item = await db.conferencia_itens.find_one({"_id": item_id, "conferencia_id": cid})
    if not item:
        raise HTTPException(404, "Item não encontrado.")
    if item.get("motivo") != "furto" or not item.get("quantidade_perda"):
        raise HTTPException(422, "Marque o motivo como furto antes de escolher a pessoa.")
    ja = sum(a["quantidade"] for a in item.get("atribuicoes", []))
    if ja + dados.quantidade > item["quantidade_perda"]:
        raise HTTPException(422, f"Só restam {item['quantidade_perda'] - ja} unidade(s) de furto para atribuir.")
    pessoa = await db.pessoas.find_one({"_id": dados.pessoa_id})
    if not pessoa or pessoa["mercadinho_id"] != c["mercadinho_id"]:
        raise HTTPException(422, "Escolha uma pessoa cadastrada neste mercadinho.")
    o = await orcamento_aberto(pessoa, usuario)
    o["itens"].append({"produto_codigo": item["produto_codigo"], "produto_nome": item["produto_nome"],
                       "quantidade": dados.quantidade, "preco_venda": item.get("preco_venda") or 0,
                       "origem": "conferencia", "conferencia_id": cid, "conferencia_item_id": item_id})
    recalcula(o)
    await db.orcamentos.replace_one({"_id": o["_id"]}, o)
    await db.conferencia_itens.update_one({"_id": item_id}, {"$push": {"atribuicoes": {
        "pessoa_id": pessoa["_id"], "pessoa_nome": pessoa.get("nome"), "quantidade": dados.quantidade, "orcamento_id": o["_id"]}}})
    await registrar("furto_atribuido", usuario, "conferencia", cid,
                    {"produto": item["produto_codigo"], "quantidade": dados.quantidade, "pessoa_id": pessoa["_id"]})
    return await montar(await _conferencia(cid))


@router.delete("/{cid}/itens/{item_id}/pessoa/{orcamento_id}")
async def desfazer_atribuicao(cid: str, item_id: str, orcamento_id: str, usuario: dict = Depends(pode)):
    from .pessoas import recalcula
    await _conferencia(cid, ("revisao", "finalizada"))
    db = get_db()
    o = await db.orcamentos.find_one({"_id": orcamento_id})
    if o and o["situacao"] != "aberto":
        raise HTTPException(409, "O orçamento desta pessoa já foi fechado. Cancele-o na tela de pessoas para desfazer.")
    if o:
        o["itens"] = [i for i in o["itens"] if i.get("conferencia_item_id") != item_id]
        recalcula(o)
        await db.orcamentos.replace_one({"_id": orcamento_id}, o)
    await db.conferencia_itens.update_one({"_id": item_id}, {"$pull": {"atribuicoes": {"orcamento_id": orcamento_id}}})
    await registrar("furto_atribuicao_desfeita", usuario, "conferencia", cid, {"item": item_id})
    return await montar(await _conferencia(cid))


@router.get("/{cid}/pessoas")
async def pessoas_do_mercadinho(cid: str, _: dict = Depends(pode)):
    c = await _conferencia(cid)
    return [{"id": p["_id"], "nome": p.get("nome"), "apartamento": p.get("apartamento"), "criado_em": p["criado_em"]}
            async for p in get_db().pessoas.find({"mercadinho_id": c["mercadinho_id"]}).sort("criado_em", -1)] \
        if c["local"] == "mercadinho" else []
