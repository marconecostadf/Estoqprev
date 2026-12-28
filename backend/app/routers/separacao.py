"""Etapa 2.3 — Separação, envio e recebimento.

Do estoque central: Reservada (lista gerada) -> Separada -> Enviada (sai do central e fica em trânsito) -> Recebida.
Transferência pedida no central (27/12/2026): entra em Reservada na hora, sem lista de compra — ver app/transferencias.py.
Das compras (Etapa 2.2): já nascem Enviadas (em trânsito do mercado para o mercadinho) -> Recebida.
No recebimento o mercadinho confere a quantidade; se for diferente do enviado, a divergência fica registrada.
A validade aparece em destaque em todas as fases e na impressão. Grava quem separou, enviou e recebeu.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..categorias import SEM_CATEGORIA, base_categorias, canonica
from ..db import get_db
from ..security import exige, exige_alguma, usuario_atual
from ..transferencias import ORIGEM as TRANSFERENCIA, cancelar as cancelar_pedido, concluir
from ..util import saida
from .central import sair_do_central, situacao_validade
from .parametros import ler_parametros

router = APIRouter(prefix="/separacao", tags=["separacao"])
pode_separar = exige("separacao")
pode_receber = exige("recebimento")
SITUACOES = ("reservada", "separada", "enviada", "recebida")


class Ids(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


class Recebimento(BaseModel):
    quantidade_recebida: int = Field(ge=0)
    observacao: str | None = Field(default=None, max_length=300)


def _pode_ver(usuario: dict) -> None:
    if not {"separacao", "recebimento"} & set(usuario["permissoes"]):
        raise HTTPException(403, "Você não tem permissão para acessar esta tela.")


async def _com_validade(docs: list[dict]) -> list[dict]:
    prazo = (await ler_parametros())["prazo_alerta_validade_dias"]
    for s in docs:
        s["situacao_validade"], s["dias_para_vencer"] = situacao_validade(s.get("validade"), prazo)
    return docs


async def _com_categoria(docs: list[dict]) -> list[dict]:
    """Categoria de cada item pelo cadastro de produtos (para o filtro por categorias da Separação e envio)."""
    db = get_db()
    codigos = list({s["produto_codigo"] for s in docs if s.get("produto_codigo")})
    cats = {p["codigo"]: p.get("categoria") async for p in db.produtos.find({"codigo": {"$in": codigos}}, {"codigo": 1, "categoria": 1})}
    base = await base_categorias(db)
    for s in docs:
        s["categoria"] = canonica(cats.get(s.get("produto_codigo")) or s.get("categoria"), base) or SEM_CATEGORIA
    return docs


def _agrupar(docs: list[dict]) -> list[dict]:
    grupos: dict[str, dict] = {}
    for s in docs:
        g = grupos.setdefault(s["mercadinho_id"], {"mercadinho_id": s["mercadinho_id"], "mercadinho_nome": s.get("mercadinho_nome"),
                                                   "prioritario": bool(s.get("prioritario")), "itens": []})
        g["itens"].append(saida(s))
    for g in grupos.values():
        g["itens"].sort(key=lambda i: (i.get("produto_nome") or ""))
    return sorted(grupos.values(), key=lambda g: (not g["prioritario"], g["mercadinho_nome"] or ""))


@router.get("")
async def listar(situacao: str | None = Query(default=None), mercadinho_id: str | None = None,
                 usuario: dict = Depends(usuario_atual)):
    _pode_ver(usuario)
    filtro: dict = {}
    if situacao:
        if situacao not in SITUACOES:
            raise HTTPException(422, "Situação inválida.")
        filtro["situacao"] = situacao
    else:
        filtro["situacao"] = {"$in": ["reservada", "separada", "enviada"]}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    docs = await _com_categoria(await _com_validade(
        [s async for s in get_db().separacoes.find(filtro).sort("criado_em", -1).limit(2000)]))
    contagem = {k: 0 for k in SITUACOES}
    async for c in get_db().separacoes.aggregate([{"$group": {"_id": "$situacao", "n": {"$sum": 1}}}]):
        if c["_id"] in contagem:
            contagem[c["_id"]] = c["n"]
    return {"mercadinhos": _agrupar(docs), "contagem": contagem}


async def _uma(sep_id: str) -> dict:
    s = await get_db().separacoes.find_one({"_id": sep_id})
    if not s:
        raise HTTPException(404, "Separação não encontrada.")
    return s


async def _trocar(s: dict, de: str, mudancas: dict) -> dict:
    db = get_db()
    r = await db.separacoes.update_one({"_id": s["_id"], "situacao": de}, mudancas)
    if r.modified_count == 0:
        raise HTTPException(409, f"{s.get('produto_nome')} para {s.get('mercadinho_nome')} já foi atualizado por outra pessoa.")
    return await db.separacoes.find_one({"_id": s["_id"]})


async def _em_lote(ids: list[str], acao):
    feitos, erros = [], []
    for sep_id in dict.fromkeys(ids):
        try:
            feitos.append(saida(await acao(sep_id)))
        except HTTPException as e:
            erros.append({"id": sep_id, "erro": e.detail})
    return {"feitos": feitos, "erros": erros}


async def _separar(sep_id: str, usuario: dict) -> dict:
    s = await _uma(sep_id)
    if s["situacao"] != "reservada":
        raise HTTPException(422, f"{s.get('produto_nome')}: só dá para separar o que está reservado.")
    novo = await _trocar(s, "reservada", {"$set": {"situacao": "separada", "separado_em": datetime.now(timezone.utc),
                                                   "separado_por_id": usuario["_id"], "separado_por_nome": usuario["nome"]}})
    await registrar("separacao_separada", usuario, "separacao", sep_id,
                    {"produto": s["produto_codigo"], "mercadinho": s.get("mercadinho_nome"), "quantidade": s["quantidade"]})
    return novo


async def _enviar(sep_id: str, usuario: dict) -> dict:
    s = await _uma(sep_id)
    if s["situacao"] != "separada":
        raise HTTPException(422, f"{s.get('produto_nome')}: só dá para enviar o que já foi separado.")
    if s.get("origem") == "pausa":
        return await _enviar_pausa(s, usuario)
    lote = await get_db().lotes_central.find_one({"_id": s["lote_id"]}) or {}
    # lote vencido só é enviado com o parâmetro "Usar produtos vencidos do estoque central" (13/12/2026)
    params = await ler_parametros()
    # transferência: quem pediu escolheu o lote sabendo que está vencido, então vai mesmo com o parâmetro desmarcado
    transferencia = s.get("origem") == TRANSFERENCIA
    situacao_lote = situacao_validade(lote.get("validade"), params["prazo_alerta_validade_dias"])[0]
    if not transferencia and not params["usar_vencidos_central"] and situacao_lote == "vencido":
        raise HTTPException(422, f"{s.get('produto_nome')}: o lote do central está vencido e não pode ser enviado.")
    agora = datetime.now(timezone.utc)
    novo = await _trocar(s, "separada", {"$set": {"situacao": "enviada", "enviado_em": agora, "validade": lote.get("validade"),
                                                  "custo_unitario": lote.get("custo_unitario", s.get("custo_unitario")),
                                                  "enviado_por_id": usuario["_id"], "enviado_por_nome": usuario["nome"]}})
    try:
        _, mov = await sair_do_central(usuario, s["lote_id"], s["quantidade"], "transferencia_saida" if transferencia else "saida_envio",
                                       (transferencia and s.get("motivo")) or f"Envio para {s.get('mercadinho_nome')}", s.get("mercadinho_nome") or "Mercadinho",
                                       {"separacao_id": sep_id, "mercadinho_id": s["mercadinho_id"]})
    except HTTPException:
        await get_db().separacoes.update_one({"_id": sep_id}, {"$set": {"situacao": "separada"}, "$unset": {
            "enviado_em": "", "enviado_por_id": "", "enviado_por_nome": ""}})
        raise
    await get_db().separacoes.update_one({"_id": sep_id}, {"$set": {"movimentacao_central_id": mov["_id"]}})
    if transferencia:
        await concluir(get_db(), novo, usuario, mov, situacao_lote)
    await registrar("separacao_enviada", usuario, "separacao", sep_id,
                    {"produto": s["produto_codigo"], "mercadinho": s.get("mercadinho_nome"), "quantidade": s["quantidade"],
                     "validade": lote.get("validade")})
    novo["movimentacao_central_id"] = mov["_id"]
    return novo


async def _enviar_pausa(s: dict, usuario: dict) -> dict:
    """Envio obrigatório da pausa (08/12/2026): o produto já estava fora do saldo do central. Se houver troca,
    o que volta do prioritário entra na fila do Recebimento estoque central (validade digitada lá)."""
    from .recebimento_central import criar_pendente  # import aqui: evita ciclo entre routers
    db = get_db()
    agora = datetime.now(timezone.utc)
    novo = await _trocar(s, "separada", {"$set": {"situacao": "enviada", "enviado_em": agora,
                                                  "enviado_por_id": usuario["_id"], "enviado_por_nome": usuario["nome"]}})
    await db.pausas_central.update_one({"_id": s["pausa_id"]}, {"$set": {
        "situacao": "enviada", "enviado_em": agora, "enviado_por_nome": usuario["nome"],
        "reabastecimento": s.get("reabastecimento", 0), "troca": s.get("troca", 0)}})
    if s.get("troca"):
        produto = await db.produtos.find_one({"codigo": s["produto_codigo"]}) or \
            {"codigo": s["produto_codigo"], "nome": s.get("produto_nome"), "codigo_barras": s.get("codigo_barras")}
        rec = await criar_pendente(usuario, produto, s["troca"], s.get("custo_unitario") or 0, "troca_pausa",
                                   extra={"separacao_id": s["_id"], "pausa_id": s["pausa_id"],
                                          "mercadinho_id": s["mercadinho_id"], "mercadinho_nome": s.get("mercadinho_nome")})
        await db.separacoes.update_one({"_id": s["_id"]}, {"$set": {"recebimento_central_id": rec["_id"]}})
        novo["recebimento_central_id"] = rec["_id"]
    await registrar("separacao_enviada", usuario, "separacao", s["_id"],
                    {"produto": s["produto_codigo"], "mercadinho": s.get("mercadinho_nome"), "quantidade": s["quantidade"],
                     "validade": s.get("validade"), "pausa": True, "troca": s.get("troca", 0)})
    return novo


async def _receber(sep_id: str, usuario: dict, dados: Recebimento | None) -> dict:
    s = await _uma(sep_id)
    if s["situacao"] != "enviada":
        raise HTTPException(422, f"{s.get('produto_nome')}: só dá para receber o que foi enviado.")
    recebida = s["quantidade"] if dados is None else dados.quantidade_recebida
    divergencia = recebida - s["quantidade"]
    novo = await _trocar(s, "enviada", {"$set": {
        "situacao": "recebida", "recebido_em": datetime.now(timezone.utc), "recebido_por_id": usuario["_id"],
        "recebido_por_nome": usuario["nome"], "quantidade_recebida": recebida, "divergencia": divergencia,
        "observacao_recebimento": dados.observacao if dados else None}})
    await registrar("separacao_recebida", usuario, "separacao", sep_id, {
        "produto": s["produto_codigo"], "mercadinho": s.get("mercadinho_nome"), "enviada": s["quantidade"],
        "recebida": recebida, "divergencia": divergencia})
    return novo


@router.post("/separar")
async def separar(dados: Ids, usuario: dict = Depends(pode_separar)):
    return await _em_lote(dados.ids, lambda i: _separar(i, usuario))


@router.post("/{sep_id}/desfazer-separacao")
async def desfazer(sep_id: str, usuario: dict = Depends(pode_separar)):
    s = await _uma(sep_id)
    if s["situacao"] != "separada":
        raise HTTPException(422, "Só dá para desfazer o que está separado e ainda não foi enviado.")
    novo = await _trocar(s, "separada", {"$set": {"situacao": "reservada"},
                                         "$unset": {"separado_em": "", "separado_por_id": "", "separado_por_nome": ""}})
    await registrar("separacao_desfeita", usuario, "separacao", sep_id, {"produto": s["produto_codigo"]})
    return saida(novo)


@router.post("/{sep_id}/cancelar-transferencia")
async def cancelar_transferencia(sep_id: str, usuario: dict = Depends(exige_alguma("separacao", "validade", "estoque_central"))):
    """Desiste de uma transferência do central que ainda não foi enviada (27/12/2026)."""
    return saida(await cancelar_pedido(get_db(), sep_id, usuario))


@router.post("/enviar")
async def enviar(dados: Ids, usuario: dict = Depends(pode_separar)):
    return await _em_lote(dados.ids, lambda i: _enviar(i, usuario))


@router.post("/{sep_id}/receber")
async def receber(sep_id: str, dados: Recebimento, usuario: dict = Depends(pode_receber)):
    return saida(await _receber(sep_id, usuario, dados))


@router.post("/receber-tudo")
async def receber_tudo(dados: Ids, usuario: dict = Depends(pode_receber)):
    """Recebe sem divergência (chegou exatamente o que foi enviado)."""
    return await _em_lote(dados.ids, lambda i: _receber(i, usuario, None))


@router.get("/transito")
async def transito(usuario: dict = Depends(usuario_atual)):
    """Saldo em trânsito: enviado e ainda não recebido, valorizado pelo custo."""
    _pode_ver(usuario)
    docs = await _com_categoria(await _com_validade([s async for s in get_db().separacoes.find({"situacao": "enviada"})]))
    total = {"unidades": 0, "valor": 0.0, "do_central": 0, "de_compras": 0}
    for s in docs:
        q, v = s["quantidade"], s["quantidade"] * (s.get("custo_unitario") or 0)
        s["valor"] = round(v, 2)
        total["unidades"] += q
        total["valor"] += v
        total["de_compras" if s.get("origem") == "compra" else "do_central"] += q
    total["valor"] = round(total["valor"], 2)
    return {"total": total, "mercadinhos": _agrupar(docs)}
