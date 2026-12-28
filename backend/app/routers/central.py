"""Etapa 1.3 — Estoque central: lotes, entradas manuais, ajustes, saldo e histórico.

Regras combinadas com o Marcone (29/11/2026):
- custo de compra é obrigatório na entrada (o app sugere: custo do cadastro ou percentual sobre a venda);
- ajuste manual pode aumentar ou diminuir um lote, nunca deixando o lote negativo;
- 07/12/2026: um lote por VALIDADE (automático). Entrada com a mesma validade de um lote do produto soma nele
  (custo médio só dentro do lote); validade diferente (ou sem validade) cria um lote novo, numerado (Lote 1, 2…).
  O saldo do produto é a soma dos lotes; a baixa sai primeiro do lote que vence antes (sair_por_validade).
  (Antes: um lote só por produto, com a validade mais antiga e custo médio, resposta ao cartão de 29/11.)
- verificação de validade: aviso de vencidos/vencendo; depois de conferir que não sobrou produto vencido,
  a validade do lote pode ser alterada (com motivo, fica no histórico);
- validade é opcional (há produtos sem validade); quantidades em unidades inteiras.
"""
import re
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..calculos import custo_de_compra, custo_medio, valor
from ..config import settings
from ..db import get_db, marca_teste
from ..reservas_central import acertar_reservas
from ..security import exige
from ..transferencias import exigir_fora_das_transferencias, reservado_em_transferencias
from ..util import saida
from .parametros import ler_parametros

router = APIRouter(prefix="/central", tags=["estoque central"])
pode = exige("estoque_central")

LOCAL = "Estoque central"
TIPOS = {
    "entrada_manual": "Entrada manual",
    "ajuste_entrada": "Ajuste para mais",
    "ajuste_saida": "Ajuste para menos",
    "validade_alterada": "Validade alterada",
    "custo_alterado": "Preço de compra alterado",
    "entrada_compra": "Entrada de compra",
    "estorno_compra": "Estorno de compra",
    "saida_envio": "Envio para mercadinho",
    "transferencia_saida": "Transferência para mercadinho",
    "devolucao_mercadinho": "Devolução de mercadinho",
    "conferencia_entrada": "Conferência: sobra",
    "conferencia_saida": "Conferência: falta",
    "acerto_entrada": "Levantamento: para mais",
    "acerto_saida": "Levantamento: para menos",
    "retirada_vencido": "Retirado (vencido)",
    "pausa": "Pausa para o prioritário",
    "pausa_cancelada": "Pausa cancelada (volta ao saldo)",
}


def hoje() -> date:
    return datetime.now(ZoneInfo(settings.fuso)).date()


def situacao_validade(validade: str | None, prazo_dias: int, referencia: date | None = None) -> tuple[str, int | None]:
    """'sem_validade', 'vencido', 'alerta' (dentro do prazo parametrizado) ou 'ok', e os dias que faltam."""
    if not validade:
        return "sem_validade", None
    dias = (date.fromisoformat(validade) - (referencia or hoje())).days
    if dias < 0:
        return "vencido", dias
    if dias <= prazo_dias:
        return "alerta", dias
    return "ok", dias


class Entrada(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0)
    validade: date | None = None
    custo_unitario: float = Field(gt=0)
    motivo: str | None = None


class NovaValidade(BaseModel):
    validade: date | None = None  # None = produto passa a ficar sem validade
    motivo: str | None = None
    conferido_sem_vencidos: bool = False


def validade_mais_antiga(a: str | None, b: str | None) -> str | None:
    """Ao somar no lote, fica a validade mais antiga; sem validade só quando nenhuma das duas tem."""
    datas = [d for d in (a, b) if d]
    return min(datas) if datas else None


class Ajuste(BaseModel):
    lote_id: str
    quantidade: int | None = None  # positivo aumenta, negativo diminui
    quantidade_final: int | None = Field(default=None, ge=0)  # 04/12/2026: quanto ficou no lote (0 zera)
    custo_unitario: float | None = Field(default=None, gt=0)  # 13/12/2026: novo preço de compra do lote
    motivo: str | None = None


def _motivo(m: str | None) -> str | None:
    """Motivo opcional desde 04/12/2026 (pedido do Marcone); vazio vira None."""
    return (m or "").strip() or None


async def _produto(codigo: str) -> dict:
    p = await get_db().produtos.find_one({"codigo": codigo})
    if not p:
        raise HTTPException(422, "Produto não encontrado no cadastro geral.")
    return p


async def prazos_transferencia(db) -> dict[str, int]:
    """Prazo de transferência próprio de cada produto (dias antes de vencer para entrar no alerta), pedido de
    07/12/2026. Produto sem prazo próprio usa o prazo geral dos Parâmetros."""
    return {p["codigo"]: p["prazo_transferencia_dias"] async for p in db.produtos.find(
        {"prazo_transferencia_dias": {"$type": "number"}}, {"codigo": 1, "prazo_transferencia_dias": 1})}


class PrazoTransferencia(BaseModel):
    dias: int | None = Field(default=None, ge=0, le=365)  # vazio = usa o prazo geral dos Parâmetros


async def _lote_para_somar(produto_codigo: str, validade: str | None) -> dict | None:
    """Regra de junção de lotes (07/12/2026): soma no lote do produto com a MESMA validade (com saldo primeiro)."""
    return await get_db().lotes_central.find_one({"produto_codigo": produto_codigo, "validade": validade},
                                                 sort=[("quantidade", -1)])


async def _proximo_numero(produto_codigo: str) -> int:
    """Número do lote novo do produto: o maior número já usado + 1 (lote antigo sem número conta como 1)."""
    maior = 0
    async for l in get_db().lotes_central.find({"produto_codigo": produto_codigo}, {"numero": 1}):
        maior = max(maior, l.get("numero") or 1)
    return maior + 1


def ordem_fefo(lote: dict) -> tuple:
    """Ordem de saída: vence primeiro sai primeiro; sem validade por último; empate pelo número do lote."""
    return (lote.get("validade") is None, lote.get("validade") or "", lote.get("numero") or 1)


async def _movimentar(usuario: dict, tipo: str, produto: dict, lote: dict, quantidade: int, custo: float,
                      motivo: str, origem: str, destino: str) -> dict:
    doc = marca_teste({
        "_id": str(uuid.uuid4()), "tipo": tipo, "produto_codigo": produto["codigo"], "produto_nome": produto["nome"],
        "lote_id": lote["_id"], "validade": lote.get("validade"), "quantidade": quantidade,
        "custo_unitario": round(custo, 4), "valor_total": valor(quantidade, custo),
        "origem": origem, "destino": destino, "motivo": motivo,
        "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "data": datetime.now(timezone.utc),
    })
    await get_db().movimentacoes_central.insert_one(doc)
    return doc


@router.get("/produtos")
async def buscar_produtos(busca: str = Query(min_length=1), _: dict = Depends(pode)):
    """Busca no cadastro geral por código, código de barras ou nome, com o custo sugerido."""
    termo = re.escape(busca.strip())
    filtro = {"$or": [{"codigo": busca.strip()}, {"codigo_barras": busca.strip()},
                      {"nome": {"$regex": termo, "$options": "i"}}]}
    pct = (await ler_parametros())["percentual_custo"]
    itens = []
    async for p in get_db().produtos.find(filtro).sort("nome", 1).limit(50):
        custo, origem = custo_de_compra(p.get("preco_compra"), p.get("preco_venda"), pct)
        itens.append({"codigo": p["codigo"], "nome": p["nome"], "codigo_barras": p.get("codigo_barras"),
                      "preco_venda": p.get("preco_venda"), "custo_sugerido": custo, "origem_custo": origem})
    return itens


async def entrar_no_central(usuario: dict, produto: dict, quantidade: int, validade: str | None, custo: float,
                            motivo: str, tipo: str = "entrada_manual", origem: str = "Lançamento manual",
                            extra: dict | None = None) -> tuple[dict, dict, bool]:
    """Entrada no estoque central (um lote por validade: soma no lote da mesma validade com custo médio,
    ou cria um lote novo numerado).

    Usada pelo lançamento manual e pelas compras (excedente ou compra direta para o central).
    Devolve (lote, movimentação, somou_em_lote_existente).
    """
    db = get_db()
    agora = datetime.now(timezone.utc)
    recebida = {"validade": validade, "quantidade": quantidade, "data": agora}
    lote = await _lote_para_somar(produto["codigo"], validade)
    if lote:
        novo_custo = custo_medio(lote["quantidade"], lote["custo_unitario"], quantidade, custo)
        r = await db.lotes_central.update_one({"_id": lote["_id"], "quantidade": lote["quantidade"]}, {
            "$inc": {"quantidade": quantidade},
            "$set": {"custo_unitario": novo_custo, "numero": lote.get("numero") or 1, "atualizado_em": agora},
            "$push": {"validades_recebidas": recebida}})
        if r.modified_count == 0:
            raise HTTPException(409, "O saldo do produto mudou ao mesmo tempo. Tente de novo.")
        somou = True
    else:
        lote = marca_teste({
            "_id": str(uuid.uuid4()), "produto_codigo": produto["codigo"], "produto_nome": produto["nome"],
            "numero": await _proximo_numero(produto["codigo"]),
            "validade": validade, "quantidade": quantidade, "custo_unitario": round(custo, 4),
            "validades_recebidas": [recebida], "criado_em": agora, "atualizado_em": agora,
        })
        await db.lotes_central.insert_one(lote)
        somou = False
    mov = await _movimentar(usuario, tipo, produto, {**lote, "validade": validade}, quantidade, custo, motivo, origem, LOCAL)
    if extra:
        await db.movimentacoes_central.update_one({"_id": mov["_id"]}, {"$set": extra})
        mov.update(extra)
    await registrar("central_entrada", usuario, "lote_central", lote["_id"],
                    {"produto": produto["codigo"], "quantidade": quantidade, "validade": validade, "tipo": tipo,
                     "custo_unitario": custo, "somou_em_lote_existente": somou, "motivo": motivo})
    return await db.lotes_central.find_one({"_id": lote["_id"]}), mov, somou


@router.post("/entradas", status_code=201)
async def entrada_manual(dados: Entrada, usuario: dict = Depends(pode)):
    motivo = _motivo(dados.motivo)
    produto = await _produto(dados.produto_codigo)
    validade = dados.validade.isoformat() if dados.validade else None
    lote, mov, somou = await entrar_no_central(usuario, produto, dados.quantidade, validade, dados.custo_unitario, motivo)
    return {"lote": saida(lote), "movimentacao": saida(mov), "somou_em_lote_existente": somou}


async def sair_do_central(usuario: dict, lote_id: str, quantidade: int, tipo: str, motivo: str, destino: str,
                          extra: dict | None = None) -> tuple[dict, dict]:
    """Baixa no lote (nunca negativo, protegido contra concorrência) e registra a movimentação."""
    db = get_db()
    lote = await db.lotes_central.find_one({"_id": lote_id})
    if not lote:
        raise HTTPException(404, "Lote do estoque central não encontrado.")
    r = await db.lotes_central.update_one(
        {"_id": lote_id, "quantidade": {"$gte": quantidade}},
        {"$inc": {"quantidade": -quantidade}, "$set": {"atualizado_em": datetime.now(timezone.utc)}})
    if r.modified_count == 0:
        raise HTTPException(422, f"O estoque central tem só {lote['quantidade']} unidade(s) de {lote.get('produto_nome')}.")
    produto = await db.produtos.find_one({"codigo": lote["produto_codigo"]}) or \
        {"codigo": lote["produto_codigo"], "nome": lote.get("produto_nome")}
    mov = await _movimentar(usuario, tipo, produto, lote, quantidade, lote["custo_unitario"], motivo, LOCAL, destino)
    if extra:
        await db.movimentacoes_central.update_one({"_id": mov["_id"]}, {"$set": extra})
        mov.update(extra)
    return await db.lotes_central.find_one({"_id": lote_id}), mov


async def sair_por_validade(usuario: dict, produto_codigo: str, quantidade: int, tipo: str, motivo: str, destino: str,
                            extra: dict | None = None, incluir_vencidos: bool = True) -> int:
    """Baixa do produto começando pelo lote que vence primeiro (vencidos primeiro), passando para o próximo
    quando um lote não basta. Devolve quanto foi baixado (nunca deixa saldo negativo)."""
    db = get_db()
    lotes = sorted([l async for l in db.lotes_central.find({"produto_codigo": produto_codigo, "quantidade": {"$gt": 0}})],
                   key=ordem_fefo)
    if not incluir_vencidos:
        lotes = [l for l in lotes if situacao_validade(l.get("validade"), 0)[0] != "vencido"]
    falta, baixado = quantidade, 0
    for l in lotes:
        if falta <= 0:
            break
        q = min(falta, l["quantidade"])
        await sair_do_central(usuario, l["_id"], q, tipo, motivo, destino, extra)
        falta -= q
        baixado += q
    return baixado


@router.post("/ajustes", status_code=201)
async def ajuste(dados: Ajuste, usuario: dict = Depends(pode)):
    motivo = _motivo(dados.motivo)
    db = get_db()
    lote = await db.lotes_central.find_one({"_id": dados.lote_id})
    if not lote:
        raise HTTPException(404, "Lote não encontrado.")
    # 13/12/2026 (pedido do Marcone): o ajuste também troca o preço de compra do lote; pode ser só o preço
    custo_novo = round(dados.custo_unitario, 4) if dados.custo_unitario is not None else None
    muda_custo = custo_novo is not None and abs(custo_novo - lote["custo_unitario"]) >= 0.005
    if dados.quantidade_final is not None:  # a tela informa quanto ficou; o ajuste é a diferença
        dados.quantidade = dados.quantidade_final - lote["quantidade"]
        if dados.quantidade == 0 and not muda_custo:
            raise HTTPException(422, f"O lote já tem {lote['quantidade']} unidades. Informe uma quantidade "
                                     "ou um preço de compra diferente.")
    if not dados.quantidade and not muda_custo:
        raise HTTPException(422, "Informe uma quantidade diferente de zero ou um novo preço de compra.")
    produto = await db.produtos.find_one({"codigo": lote["produto_codigo"]}) or \
        {"codigo": lote["produto_codigo"], "nome": lote.get("produto_nome")}
    mov_custo = None
    if muda_custo:
        await db.lotes_central.update_one({"_id": lote["_id"]}, {"$set": {"custo_unitario": custo_novo,
                                                                           "atualizado_em": datetime.now(timezone.utc)}})
        mov_custo = await _movimentar(usuario, "custo_alterado", produto, lote, 0, custo_novo, motivo,
                                      f"Preço anterior: {_real(lote['custo_unitario'])}", f"Novo preço: {_real(custo_novo)}")
        await db.movimentacoes_central.update_one({"_id": mov_custo["_id"]},
                                                  {"$set": {"custo_anterior": round(lote["custo_unitario"], 4)}})
        mov_custo["custo_anterior"] = round(lote["custo_unitario"], 4)
        await registrar("central_custo_alterado", usuario, "lote_central", lote["_id"],
                        {"produto": lote["produto_codigo"], "antes": lote["custo_unitario"], "depois": custo_novo,
                         "motivo": motivo})
        lote["custo_unitario"] = custo_novo
    if not dados.quantidade:
        return {"lote": saida(await db.lotes_central.find_one({"_id": lote["_id"]})), "movimentacao": saida(mov_custo),
                "custo_alterado": True, "separacao_ajustada": []}
    if lote["quantidade"] + dados.quantidade < 0:
        raise HTTPException(422, f"O lote tem só {lote['quantidade']} unidades; o ajuste deixaria o saldo negativo.")
    # o filtro garante que dois ajustes ao mesmo tempo não deixem o lote negativo
    r = await db.lotes_central.update_one(
        {"_id": lote["_id"], **({"quantidade": lote["quantidade"]} if dados.quantidade_final is not None
                                 else {"quantidade": {"$gte": -dados.quantidade}})},
        {"$inc": {"quantidade": dados.quantidade}, "$set": {"atualizado_em": datetime.now(timezone.utc)}})
    if r.modified_count == 0:
        raise HTTPException(409, "O saldo do lote mudou. Atualize a tela e tente de novo.")
    if dados.quantidade > 0:
        tipo, origem, destino = "ajuste_entrada", "Ajuste manual", LOCAL
    else:
        tipo, origem, destino = "ajuste_saida", LOCAL, "Ajuste manual"
    mov = await _movimentar(usuario, tipo, produto, lote, abs(dados.quantidade), lote["custo_unitario"],
                            motivo, origem, destino)
    await registrar("central_ajuste", usuario, "lote_central", lote["_id"],
                    {"produto": lote["produto_codigo"], "quantidade": dados.quantidade, "motivo": motivo})
    # 13/12/2026: se o ajuste para menos deixou o lote com menos do que está reservado na separação,
    # o que faltou sai da separação e vai para a compra no mercado, para o mesmo mercadinho
    separacao = await acertar_reservas(db, lote["produto_codigo"], usuario) if dados.quantidade < 0 else []
    return {"lote": saida(await db.lotes_central.find_one({"_id": lote["_id"]})), "movimentacao": saida(mov),
            "custo_alterado": muda_custo, "separacao_ajustada": separacao}


@router.get("/saldo")
async def saldo(busca: str | None = None, so_alerta: bool = False, todos: bool = False, _: dict = Depends(pode)):
    """Saldo por produto e por lote, com a situação de validade de cada lote.

    todos=true: mostra também os produtos cadastrados no estoque central que estão sem saldo (pedido 05/12/2026)."""
    prazo = (await ler_parametros())["prazo_alerta_validade_dias"]
    prazos = await prazos_transferencia(get_db())
    filtro: dict = {"quantidade": {"$gt": 0}}
    if busca:
        termo = re.escape(busca.strip())
        filtro["$or"] = [{"produto_codigo": busca.strip()}, {"produto_nome": {"$regex": termo, "$options": "i"}}]
    em_transferencia = await reservado_em_transferencias(get_db())
    produtos: dict[str, dict] = {}
    ordem = {"vencido": 0, "alerta": 1, "ok": 2, "sem_validade": 3, "sem_saldo": 4}
    async for l in get_db().lotes_central.find(filtro).sort([("validade", 1)]):
        sit, dias = situacao_validade(l.get("validade"), prazos.get(l["produto_codigo"], prazo))
        p = produtos.setdefault(l["produto_codigo"], {
            "produto_codigo": l["produto_codigo"], "produto_nome": l.get("produto_nome"),
            "quantidade": 0, "valor_total": 0.0, "situacao": "sem_validade", "lotes": []})
        p["quantidade"] += l["quantidade"]
        p["valor_total"] = round(p["valor_total"] + valor(l["quantidade"], l["custo_unitario"]), 2)
        posteriores = sorted({v["validade"] for v in l.get("validades_recebidas", [])
                              if v.get("validade") and (not l.get("validade") or v["validade"] > l["validade"])})
        p["lotes"].append({"id": l["_id"], "numero": l.get("numero") or 1, "validade": l.get("validade"), "quantidade": l["quantidade"],
                           "em_transferencia": em_transferencia.get(l["_id"], 0),
                           "validades_posteriores": posteriores,
                           "custo_unitario": round(l["custo_unitario"], 2), "situacao": sit, "dias_para_vencer": dias,
                           "valor_total": valor(l["quantidade"], l["custo_unitario"])})
        if ordem[sit] < ordem[p["situacao"]]:
            p["situacao"] = sit
    if todos and not so_alerta:
        filtro_base: dict = {"ativo": {"$ne": False}}
        if busca:
            filtro_base["$or"] = [{"produto_codigo": busca.strip()}, {"nome": {"$regex": termo, "$options": "i"}}]
        async for c in get_db().produtos_central.find(filtro_base):
            if c["produto_codigo"] not in produtos:
                produtos[c["produto_codigo"]] = {
                    "produto_codigo": c["produto_codigo"], "produto_nome": c.get("nome"), "quantidade": 0,
                    "valor_total": 0.0, "situacao": "sem_saldo", "lotes": []}
    lista = sorted(produtos.values(), key=lambda p: (ordem[p["situacao"]], p["produto_nome"] or ""))
    for p in lista:
        p["prazo_transferencia_dias"] = prazos.get(p["produto_codigo"])
    for p in lista:  # lotes: vencem primeiro no topo, sem validade por último
        p["lotes"].sort(key=ordem_fefo)
    if so_alerta:
        lista = [p for p in lista if p["situacao"] in ("vencido", "alerta")]
    return {"prazo_alerta_dias": prazo, "produtos": lista,
            "total_unidades": sum(p["quantidade"] for p in lista),
            "valor_total": round(sum(p["valor_total"] for p in lista), 2)}


@router.put("/produtos/{codigo}/prazo-transferencia")
async def alterar_prazo_transferencia(codigo: str, dados: PrazoTransferencia, usuario: dict = Depends(pode)):
    """Prazo de transferência próprio do produto (vazio volta a usar o prazo geral dos Parâmetros)."""
    db = get_db()
    prod = await db.produtos.find_one({"codigo": codigo})
    if not prod:
        raise HTTPException(404, "Produto não encontrado no cadastro geral.")
    if dados.dias is None:
        await db.produtos.update_one({"_id": prod["_id"]}, {"$unset": {"prazo_transferencia_dias": ""}})
    else:
        await db.produtos.update_one({"_id": prod["_id"]}, {"$set": {"prazo_transferencia_dias": dados.dias}})
    await registrar("produto_prazo_transferencia", usuario, "produto", codigo,
                    {"antes": prod.get("prazo_transferencia_dias"), "depois": dados.dias})
    return {"produto_codigo": codigo, "prazo_transferencia_dias": dados.dias,
            "prazo_geral_dias": (await ler_parametros())["prazo_alerta_validade_dias"]}


@router.get("/historico")
async def historico(produto_codigo: str | None = None, tipo: str | None = None, funcionario_id: str | None = None,
                    de: date | None = None, ate: date | None = None,
                    pagina: int = Query(1, ge=1), por_pagina: int = Query(50, ge=1, le=200),
                    _: dict = Depends(pode)):
    filtro: dict = {}
    if produto_codigo:
        filtro["produto_codigo"] = produto_codigo
    if tipo:
        filtro["tipo"] = tipo
    if funcionario_id:
        filtro["funcionario_id"] = funcionario_id
    fuso = ZoneInfo(settings.fuso)
    if de or ate:
        filtro["data"] = {}
        if de:
            filtro["data"]["$gte"] = datetime.combine(de, datetime.min.time(), fuso)
        if ate:
            filtro["data"]["$lte"] = datetime.combine(ate, datetime.max.time(), fuso)
    db = get_db()
    total = await db.movimentacoes_central.count_documents(filtro)
    cur = db.movimentacoes_central.find(filtro).sort("data", -1).skip((pagina - 1) * por_pagina).limit(por_pagina)
    return {"total": total, "tipos": TIPOS, "itens": [saida(m) async for m in cur]}


@router.put("/lotes/{lote_id}/validade")
async def alterar_validade(lote_id: str, dados: NovaValidade, usuario: dict = Depends(pode)):
    """Troca a validade do lote depois da verificação física (não sobrou produto vencido)."""
    motivo = _motivo(dados.motivo)
    if not dados.conferido_sem_vencidos:
        raise HTTPException(422, "Confirme que conferiu o estoque central e não há mais produto vencido deste item.")
    db = get_db()
    lote = await db.lotes_central.find_one({"_id": lote_id})
    if not lote or lote["quantidade"] <= 0:
        raise HTTPException(404, "Lote não encontrado.")
    nova = dados.validade.isoformat() if dados.validade else None
    if nova and dados.validade < hoje():
        raise HTTPException(422, "A nova validade não pode ser uma data que já passou.")
    if nova == lote.get("validade"):
        raise HTTPException(422, "A nova validade é igual à atual.")
    await db.lotes_central.update_one({"_id": lote_id}, {"$set": {"validade": nova, "atualizado_em": datetime.now(timezone.utc)}})
    produto = await db.produtos.find_one({"codigo": lote["produto_codigo"]}) or \
        {"codigo": lote["produto_codigo"], "nome": lote.get("produto_nome")}
    mov = await _movimentar(usuario, "validade_alterada", produto, {**lote, "validade": nova}, 0, lote["custo_unitario"],
                            motivo, f"Validade anterior: {_br(lote.get('validade'))}", f"Nova validade: {_br(nova)}")
    await db.movimentacoes_central.update_one({"_id": mov["_id"]}, {"$set": {"validade_anterior": lote.get("validade")}})
    await registrar("central_validade_alterada", usuario, "lote_central", lote_id,
                    {"produto": lote["produto_codigo"], "antes": lote.get("validade"), "depois": nova, "motivo": motivo})
    return {"lote": saida(await db.lotes_central.find_one({"_id": lote_id}))}


class Retirada(BaseModel):
    quantidade: int | None = Field(default=None, gt=0)  # vazio = o lote todo
    motivo: str | None = None


class TransferenciaLote(BaseModel):
    mercadinho_id: str
    quantidade: int = Field(gt=0)
    motivo: str | None = Field(default=None, max_length=200)


@router.get("/mercadinhos")
async def mercadinhos_ativos(_: dict = Depends(pode)):
    """Mercadinhos para o Transferir do lote."""
    return [{"id": m["_id"], "nome": m["nome"]} async for m in get_db().mercadinhos.find({"ativo": True}).sort("nome", 1)]


@router.post("/lotes/{lote_id}/retirar")
async def retirar_lote(lote_id: str, dados: Retirada, usuario: dict = Depends(pode)):
    """Retirar (lote vencido, 07/12/2026): baixa por vencimento, o produto sai do saldo do central."""
    lote = await get_db().lotes_central.find_one({"_id": lote_id})
    if not lote or lote["quantidade"] <= 0:
        raise HTTPException(404, "Lote não encontrado ou sem saldo.")
    q = dados.quantidade or lote["quantidade"]
    await exigir_fora_das_transferencias(get_db(), lote, q)
    motivo = _motivo(dados.motivo) or f"Retirado por vencimento (validade {_br(lote.get('validade'))})"
    novo, mov = await sair_do_central(usuario, lote_id, q, "retirada_vencido", motivo, "Retirado (vencido)")
    await registrar("central_lote_retirado", usuario, "lote_central", lote_id,
                    {"produto": lote["produto_codigo"], "quantidade": q, "validade": lote.get("validade"), "motivo": motivo})
    return {"lote": saida(novo), "movimentacao": saida(mov)}


@router.post("/lotes/{lote_id}/transferir", status_code=201)
async def transferir_lote(lote_id: str, dados: TransferenciaLote, usuario: dict = Depends(pode)):
    """Transferir um lote (inclusive vencido) do central para um mercadinho: entra na Separação
    e envio e só sai do central no envio (27/12/2026); usa a mesma rotina da tela
    Validade e transferências."""
    from .validade import Lado, Transferencia, transferir  # import aqui: validade.py importa este módulo
    return await transferir(Transferencia(origem=Lado(tipo="central", lote_id=lote_id),
                                          destino=Lado(tipo="mercadinho", mercadinho_id=dados.mercadinho_id),
                                          quantidade=dados.quantidade, motivo=dados.motivo), usuario)


def _br(iso: str | None) -> str:
    return "/".join(reversed(iso.split("-"))) if iso else "sem validade"


@router.get("/alertas")
async def alertas(_: dict = Depends(pode)):
    """Verificação de validade do estoque central: quantos produtos estão vencidos ou vencendo."""
    prazo = (await ler_parametros())["prazo_alerta_validade_dias"]
    vencidos, vencendo = [], []
    async for l in get_db().lotes_central.find({"quantidade": {"$gt": 0}, "validade": {"$ne": None}}).sort("validade", 1):
        sit, dias = situacao_validade(l["validade"], prazo)
        item = {"lote_id": l["_id"], "produto_codigo": l["produto_codigo"], "produto_nome": l.get("produto_nome"),
                "validade": l["validade"], "quantidade": l["quantidade"], "dias_para_vencer": dias}
        if sit == "vencido":
            vencidos.append(item)
        elif sit == "alerta":
            vencendo.append(item)
    return {"prazo_alerta_dias": prazo, "vencidos": vencidos, "vencendo": vencendo}


def _real(v: float) -> str:
    """Valor em reais no formato brasileiro (R$ 1.234,56), para o histórico do estoque central."""
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
