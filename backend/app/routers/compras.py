"""Etapa 2.2 — Lista de compra compartilhada (uso no mercado), com atualização em tempo real.

Estados do item: a_comprar -> indo_buscar (mostra quem foi buscar) -> comprado. Dá para voltar um passo.
Atalhos (pedido de 03/12/2026): "Comprado" direto de "A comprar" (pula o "Indo buscar") e "Não encontrado"
(o item fica separado, com as mesmas ações, para o operador tentar em outro mercado).
Ao marcar comprado:
- a parte que atende a necessidade vai para os mercadinhos (prioritário primeiro) como entrega "enviada",
  que o mercadinho confere na Etapa 2.3 (recebimento) e que desconta a necessidade da próxima lista;
- o excedente entra no estoque central (lote do produto: soma, validade mais antiga, custo médio) com o custo real;
- item "direto para o central": tudo entra no central.
O custo real (valor pago ou, sem ele, o preço de compra calculado) fica sempre gravado.
"""
import re
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..categorias import base_categorias, canonica
from ..quebras import corte, finalizacoes
from ..calculos import custo_de_compra
from ..db import get_db, marca_teste
from ..security import exige, usuario_do_token
from ..tempo_real import canais
from ..util import saida
from .central import entrar_no_central, sair_do_central
from .parametros import ler_parametros

router = APIRouter(prefix="/compras", tags=["compras"])
pode = exige("compras")
CANAL = "compras"
ORDEM = {"a_comprar": 0, "nao_encontrado": 1, "indo_buscar": 2, "comprado": 3}
PODE_COMPRAR = ("a_comprar", "indo_buscar", "nao_encontrado")
SEM_INDO = {"indo_buscar_por_id": "", "indo_buscar_por_nome": "", "indo_buscar_em": ""}
SEM_NAO_ENCONTRADO = {"nao_encontrado_por_id": "", "nao_encontrado_por_nome": "", "nao_encontrado_em": ""}


class Compra(BaseModel):
    quantidade_comprada: int | None = Field(default=None, gt=0)
    valor_real_unitario: float | None = Field(default=None, gt=0)
    validade: date | None = None
    sem_validade: bool = False
    de: str | None = None  # estado que a pessoa estava vendo; se mudou, 409 (evita pular dois passos)
    mercadinho_id: str | None = None  # Peguei com o filtro de mercadinho: compra só a parte dele


class Finalizar(BaseModel):
    mercadinho_id: str


class NovaQuantidade(BaseModel):
    quantidade: int = Field(gt=0)


class ItemCentral(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0)


def _quem(item: dict) -> str:
    return item.get("comprado_por_nome") or item.get("indo_buscar_por_nome") or item.get("nao_encontrado_por_nome") \
        or "outra pessoa"


def _conferir_de(item: dict, de: str | None) -> None:
    if de and de != item["situacao"]:
        raise HTTPException(409, f"Este item acabou de ser atualizado por {_quem(item)}. A lista foi atualizada.")


async def _avisar(item: dict) -> None:
    await canais.avisar(CANAL, {"tipo": "item", "item": saida(dict(item))})


async def _item(item_id: str) -> dict:
    item = await get_db().itens_compra.find_one({"_id": item_id, "ativa": True})
    if not item:
        raise HTTPException(404, "Item não está na lista atual (a lista pode ter sido gerada de novo).")
    return item


async def _trocar(item: dict, de: str, mudancas: dict) -> dict:
    """Muda o estado só se ninguém mudou antes (duas pessoas clicando ao mesmo tempo)."""
    db = get_db()
    r = await db.itens_compra.update_one({"_id": item["_id"], "situacao": de}, mudancas)
    if r.modified_count == 0:
        atual = await db.itens_compra.find_one({"_id": item["_id"]})
        quem = _quem(atual)
        raise HTTPException(409, f"Este item acabou de ser atualizado por {quem}. A lista foi atualizada.")
    novo = await db.itens_compra.find_one({"_id": item["_id"]})
    await _avisar(novo)
    return novo


@router.get("/lista")
async def lista(_: dict = Depends(pode)):
    db = get_db()
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    itens = [saida(i) async for i in db.itens_compra.find({"ativa": True})]
    itens.sort(key=lambda i: (ORDEM.get(i["situacao"], 9), i["produto_nome"] or ""))
    base = await base_categorias(db)
    for i in itens:
        i["categoria"] = canonica(i.get("categoria"), base)
    return {"geracao": saida(g) if g else None, "itens": itens, "categorias": base}


@router.get("/finalizacoes")
async def ultimas_finalizacoes(_: dict = Depends(pode)):
    """Última compra finalizada de cada mercadinho ativo e a partir de quando as quebras contam."""
    db = get_db()
    saida_ = []
    async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1):
        ult = await finalizacoes(db, m["_id"], 1)
        f = ult[0] if ult else None
        saida_.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"],
                       "finalizada_em": f["finalizada_em"] if f else None, "finalizada_por_nome": f["finalizada_por_nome"] if f else None,
                       "quebras_desde": corte(f["finalizada_em"]) if f else None})
    return saida_


@router.post("/finalizar", status_code=201)
async def finalizar(dados: Finalizar, usuario: dict = Depends(pode)):
    """Botão "Finalizar compra" do mercadinho: grava data e hora. As quebras do dia seguinte em diante (00:00)
    entram na próxima lista."""
    db = get_db()
    m = await db.mercadinhos.find_one({"_id": dados.mercadinho_id, "ativo": True})
    if not m:
        raise HTTPException(404, "Mercadinho não encontrado.")
    agora = datetime.now(timezone.utc)
    doc = marca_teste({"_id": str(uuid.uuid4()), "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"],
                       "finalizada_em": agora, "finalizada_por_id": usuario["_id"], "finalizada_por_nome": usuario["nome"]})
    await db.finalizacoes_compra.insert_one(doc)
    await registrar("compra_finalizada", usuario, "mercadinho", m["_id"], {"mercadinho": m["nome"]})
    return {**saida(doc), "quebras_desde": corte(agora)}


@router.get("/categorias")
async def categorias(_: dict = Depends(pode)):
    """Base de categorias montada a partir do cadastro de produtos."""
    return await base_categorias(get_db())


@router.post("/itens/{item_id}/avancar")
async def avancar(item_id: str, dados: Compra | None = None, usuario: dict = Depends(pode)):
    item = await _item(item_id)
    agora = datetime.now(timezone.utc)
    dados = dados or Compra()
    _conferir_de(item, dados.de)
    if item["situacao"] in ("a_comprar", "nao_encontrado"):
        return saida(await _trocar(item, item["situacao"], {"$set": {
            "situacao": "indo_buscar", "indo_buscar_por_id": usuario["_id"], "indo_buscar_por_nome": usuario["nome"],
            "indo_buscar_em": agora}, "$unset": SEM_NAO_ENCONTRADO}))
    if item["situacao"] != "indo_buscar":
        raise HTTPException(422, "Este item já está comprado.")
    return saida(await _comprar(item, dados, usuario))


@router.post("/itens/{item_id}/comprado")
async def comprado(item_id: str, dados: Compra, usuario: dict = Depends(pode)):
    """Marca comprado de qualquer estado em aberto (de "A comprar" ou "Não encontrado" pula o "Indo buscar")."""
    item = await _item(item_id)
    _conferir_de(item, dados.de)
    if item["situacao"] not in PODE_COMPRAR:
        raise HTTPException(422, "Este item já está comprado.")
    if dados.mercadinho_id and len(item.get("destinos") or []) > 1:
        item = await _separar_parte(item, dados.mercadinho_id, usuario)
    return saida(await _comprar(item, dados, usuario))


async def _separar_parte(item: dict, mercadinho_id: str, usuario: dict) -> dict:
    """Peguei com um mercadinho escolhido no filtro (04/12/2026): a parte dele vira um item próprio (que é o
    comprado) e o resto do produto continua na lista para os outros mercadinhos."""
    db = get_db()
    parte = next((d for d in item["destinos"] if d["mercadinho_id"] == mercadinho_id), None)
    if not parte:
        raise HTTPException(422, "Este produto não tem pedido para o mercadinho escolhido.")
    resto = [d for d in item["destinos"] if d["mercadinho_id"] != mercadinho_id]
    r = await db.itens_compra.update_one(
        {"_id": item["_id"], "situacao": item["situacao"], "quantidade": item["quantidade"]},
        {"$set": {"destinos": resto, "quantidade": max(1, item["quantidade"] - parte["quantidade"])}})
    if r.modified_count == 0:
        raise HTTPException(409, f"Este item acabou de ser atualizado por {_quem(item)}. A lista foi atualizada.")
    novo = marca_teste({**{k: v for k, v in item.items() if k != "_id"}, "_id": str(uuid.uuid4()),
                        "destinos": [parte], "quantidade": parte["quantidade"], "separado_de": item["_id"],
                        "criado_em": datetime.now(timezone.utc)})
    await db.itens_compra.insert_one(novo)
    await registrar("compra_parte_separada", usuario, "item_compra", item["_id"],
                    {"mercadinho": parte["mercadinho_nome"], "quantidade": parte["quantidade"], "novo_item": novo["_id"]})
    await _avisar(await db.itens_compra.find_one({"_id": item["_id"]}))
    await _avisar(novo)
    return novo


@router.post("/itens/{item_id}/nao-encontrado")
async def nao_encontrado(item_id: str, dados: Compra | None = None, usuario: dict = Depends(pode)):
    """O operador não achou o produto neste mercado: o item fica em "Não encontrado" para tentar em outro."""
    item = await _item(item_id)
    _conferir_de(item, (dados or Compra()).de)
    if item["situacao"] not in ("a_comprar", "indo_buscar"):
        raise HTTPException(422, "Só dá para marcar \"Não encontrado\" em item a comprar ou indo buscar.")
    novo = await _trocar(item, item["situacao"], {"$set": {
        "situacao": "nao_encontrado", "nao_encontrado_por_id": usuario["_id"], "nao_encontrado_por_nome": usuario["nome"],
        "nao_encontrado_em": datetime.now(timezone.utc)}, "$unset": SEM_INDO})
    await registrar("compra_nao_encontrada", usuario, "item_compra", item_id, {"produto": item["produto_codigo"]})
    return saida(novo)


async def _comprar(item: dict, dados: Compra, usuario: dict) -> dict:
    db = get_db()
    agora = datetime.now(timezone.utc)
    qtd = dados.quantidade_comprada or item["quantidade"]
    custo_calc = item.get("preco_compra")
    if not custo_calc:
        prod = await db.produtos.find_one({"codigo": item["produto_codigo"]}) or {}
        custo_calc, _ = custo_de_compra(prod.get("preco_compra"), prod.get("preco_venda") or item.get("preco_venda"),
                                        (await ler_parametros())["percentual_custo"])
    custo_real = dados.valor_real_unitario or custo_calc
    if not custo_real:
        raise HTTPException(422, "Informe o valor pago por unidade.")
    destinos = [] if item.get("destino") == "central" else \
        sorted(item.get("destinos", []), key=lambda d: (not d.get("prioritario"), -d["quantidade"]))
    restante, entregas = qtd, []
    for d in destinos:
        q = min(d["quantidade"], restante)
        restante -= q
        if q > 0:
            entregas.append((d, q))
    excedente = restante
    validade = None if dados.sem_validade else (dados.validade.isoformat() if dados.validade else None)
    if excedente > 0 and not validade and not dados.sem_validade:
        alvo = "o estoque central" if item.get("destino") == "central" else f"o excedente de {excedente} un (vai para o estoque central)"
        raise HTTPException(422, f"Informe a validade para {alvo}, ou marque 'sem validade'.")

    # 1) muda o estado primeiro (trava contra clique duplo); 2) gera entregas e entrada no central
    novo = await _trocar(item, item["situacao"], {"$set": {
        "situacao": "comprado", "comprado_de": item["situacao"], "comprado_por_id": usuario["_id"], "comprado_por_nome": usuario["nome"],
        "comprado_em": agora, "quantidade_comprada": qtd, "valor_real_unitario": dados.valor_real_unitario,
        "custo_real_unitario": round(custo_real, 4), "validade_compra": validade, "excedente_central": excedente}})
    ids_entregas = []
    for d, q in entregas:
        doc = marca_teste({
            "_id": str(uuid.uuid4()), "origem": "compra", "item_compra_id": item["_id"], "geracao_id": item.get("geracao_id"),
            "situacao": "enviada", "mercadinho_id": d["mercadinho_id"], "mercadinho_nome": d["mercadinho_nome"],
            "prioritario": bool(d.get("prioritario")), "produto_codigo": item["produto_codigo"],
            "produto_nome": item["produto_nome"], "codigo_barras": item.get("codigo_barras"), "lote_id": None,
            "validade": validade, "quantidade": q, "custo_unitario": round(custo_real, 4), "criado_em": agora,
            "enviado_em": agora, "enviado_por_id": usuario["_id"], "enviado_por_nome": usuario["nome"],
        })
        await db.separacoes.insert_one(doc)
        ids_entregas.append(doc["_id"])
    lote_id = mov_id = None
    if excedente > 0:
        produto = await db.produtos.find_one({"codigo": item["produto_codigo"]}) or \
            {"codigo": item["produto_codigo"], "nome": item["produto_nome"]}
        origem = "Compra direta para o central" if item.get("destino") == "central" else "Compra (excedente)"
        lote, mov, _ = await entrar_no_central(usuario, produto, excedente, validade, custo_real,
                                               f"Lista de compra — comprado por {usuario['nome']}", "entrada_compra",
                                               origem, {"item_compra_id": item["_id"]})
        lote_id, mov_id = lote["_id"], mov["_id"]
    await db.itens_compra.update_one({"_id": item["_id"]}, {"$set": {
        "entregas_ids": ids_entregas, "lote_central_id": lote_id, "movimentacao_central_id": mov_id}})
    await registrar("compra_registrada", usuario, "item_compra", item["_id"], {
        "produto": item["produto_codigo"], "quantidade": qtd, "custo_real": custo_real, "excedente_central": excedente,
        "entregas": [{"mercadinho": d["mercadinho_nome"], "quantidade": q} for d, q in entregas]})
    novo = await db.itens_compra.find_one({"_id": item["_id"]})
    await _avisar(novo)
    return novo


@router.post("/itens/{item_id}/voltar")
async def voltar(item_id: str, usuario: dict = Depends(pode)):
    db = get_db()
    item = await _item(item_id)
    if item["situacao"] in ("indo_buscar", "nao_encontrado"):
        novo = await _trocar(item, item["situacao"], {"$set": {"situacao": "a_comprar"},
                                                      "$unset": {**SEM_INDO, **SEM_NAO_ENCONTRADO}})
        await registrar("compra_voltou", usuario, "item_compra", item_id, {"para": "a_comprar"})
        return saida(novo)
    if item["situacao"] != "comprado":
        raise HTTPException(422, "O item já está em \"A comprar\".")
    ids = item.get("entregas_ids", [])
    if ids and await db.separacoes.count_documents({"_id": {"$in": ids}, "situacao": {"$ne": "enviada"}}):
        raise HTTPException(422, "Não dá para voltar: o mercadinho já conferiu o recebimento desta compra.")
    if item.get("lote_central_id") and item.get("excedente_central"):
        lote = await db.lotes_central.find_one({"_id": item["lote_central_id"]})
        if not lote or lote["quantidade"] < item["excedente_central"]:
            raise HTTPException(422, "Não dá para voltar: o excedente desta compra já saiu do estoque central.")
    # volta para onde estava antes do "Comprado" (quem pulou o "Indo buscar" volta para "A comprar"/"Não encontrado")
    para = item.get("comprado_de") or "indo_buscar"
    novo = await _trocar(item, "comprado", {"$set": {"situacao": para}, "$unset": {
        "comprado_de": "", "comprado_por_id": "", "comprado_por_nome": "", "comprado_em": "", "quantidade_comprada": "",
        "valor_real_unitario": "", "custo_real_unitario": "", "validade_compra": "", "entregas_ids": "",
        "lote_central_id": "", "movimentacao_central_id": "", "excedente_central": ""}})
    if ids:
        await db.separacoes.delete_many({"_id": {"$in": ids}, "situacao": "enviada"})
    if item.get("lote_central_id") and item.get("excedente_central"):
        await sair_do_central(usuario, item["lote_central_id"], item["excedente_central"], "estorno_compra",
                              "Compra desfeita na lista de compra", "Estorno de compra", {"item_compra_id": item_id})
    await registrar("compra_voltou", usuario, "item_compra", item_id, {"para": para, "desfez": item.get("quantidade_comprada")})
    return saida(novo)


@router.put("/itens/{item_id}/quantidade")
async def ajustar_quantidade(item_id: str, dados: NovaQuantidade, usuario: dict = Depends(pode)):
    item = await _item(item_id)
    if item["situacao"] == "comprado":
        raise HTTPException(422, "Volte o item antes de ajustar a quantidade.")
    novo = await _trocar(item, item["situacao"], {"$set": {"quantidade": dados.quantidade}})
    await registrar("compra_quantidade_ajustada", usuario, "item_compra", item_id,
                    {"antes": item["quantidade"], "depois": dados.quantidade})
    return saida(novo)


@router.get("/produtos")
async def buscar_produtos(busca: str = Query(min_length=1), _: dict = Depends(pode)):
    """Busca no cadastro geral por nome, código ou código de barras (para montar a compra do estoque central)."""
    termo = busca.strip()
    filtro = {"ativo": {"$ne": False}, "$or": [{"codigo": termo}, {"codigo_barras": termo},
                                                {"nome": {"$regex": re.escape(termo), "$options": "i"}}]}
    return [{"codigo": p["codigo"], "nome": p["nome"], "codigo_barras": p.get("codigo_barras"), "categoria": p.get("categoria")}
            async for p in get_db().produtos.find(filtro).sort("nome", 1).limit(20)]


@router.post("/itens-central", status_code=201)
async def comprar_para_o_central(dados: ItemCentral, usuario: dict = Depends(pode)):
    db = get_db()
    prod = await db.produtos.find_one({"codigo": dados.produto_codigo})
    if not prod:
        raise HTTPException(422, "Produto não encontrado no cadastro geral.")
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    vendas = [p["preco_venda"] async for p in db.precos_mercadinho.find({"produto_codigo": prod["codigo"]})]
    venda = max(vendas) if vendas else prod.get("preco_venda")  # maior preço de venda entre as tabelas dos mercadinhos
    preco, _ = custo_de_compra(None, venda, (await ler_parametros())["percentual_custo"])
    item = marca_teste({
        "_id": str(uuid.uuid4()), "geracao_id": g["_id"] if g else None, "ativa": True, "situacao": "a_comprar",
        "destino": "central", "produto_codigo": prod["codigo"], "produto_nome": prod["nome"],
        "codigo_barras": prod.get("codigo_barras"), "categoria": prod.get("categoria"), "preco_compra": preco,
        "preco_venda": venda, "quantidade": dados.quantidade, "destinos": [], "criado_em": datetime.now(timezone.utc),
        "criado_por_nome": usuario["nome"],
    })
    await db.itens_compra.insert_one(item)
    await registrar("compra_central_incluida", usuario, "item_compra", item["_id"],
                    {"produto": prod["codigo"], "quantidade": dados.quantidade})
    await _avisar(item)
    return saida(item)


async def tempo_real(ws: WebSocket, token: str = Query(...)):
    usuario = await usuario_do_token(token)
    if not usuario or "compras" not in usuario["permissoes"]:
        await ws.close(code=4401)
        return
    await canais.entrar(CANAL, ws)
    try:
        while True:
            await ws.receive_text()  # mantém a conexão; o app só escuta
    except WebSocketDisconnect:
        pass
    finally:
        canais.sair(CANAL, ws)
