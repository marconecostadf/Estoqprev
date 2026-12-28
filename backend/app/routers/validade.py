"""Etapa 2.4 — Validade e transferências.

Tela de validade: produtos vencidos ou perto de vencer (prazo dos parâmetros) nos mercadinhos (arquivo
"Produtos a vencer" do TouchPay) e no estoque central (lote do produto).
A partir dela o produto pode ser transferido:
  - de um mercadinho para outro (sugestão: o que mais pede o produto no picklist);
  - de um mercadinho para o central (devolução: entra no lote do produto com a validade e o custo);
  - do central para um mercadinho: entra na Separação e envio e só sai do lote, e só vira transferência feita, quando
    for enviado (27/12/2026, ver app/transferencias.py).
Toda transferência fica no histórico (coleção `transferencias`), com o funcionário e o valor pelo custo de compra;
as que mexem no central também ficam no histórico do central. A transferência para um mercadinho é descontada
da necessidade na próxima lista de compra (regra da Etapa 2.1).
"""
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..calculos import custo_pelo_percentual, valor
from ..db import get_db, marca_teste
from ..validades_mercadinho import baixar_quantidade, registro_por_id, registros_validade
from ..security import exige
from ..transferencias import ATIVA, ORIGEM, exigir_fora_das_transferencias, pedir, reservado_em_transferencias
from ..util import saida
from .central import entrar_no_central, prazos_transferencia, sair_do_central, situacao_validade
from .parametros import ler_parametros

router = APIRouter(prefix="/validade", tags=["validade"])
pode = exige("validade")


class Lado(BaseModel):
    tipo: Literal["mercadinho", "central"]
    mercadinho_id: str | None = None
    registro_id: str | None = None  # origem mercadinho: linha do "Produtos a vencer"
    lote_id: str | None = None      # origem central


class Transferencia(BaseModel):
    origem: Lado
    destino: Lado
    quantidade: int = Field(gt=0)
    motivo: str | None = Field(default=None, max_length=200)
    custo_unitario: float | None = Field(default=None, gt=0)


async def _custo(mercadinho_id: str | None, produto_codigo: str, pct: float) -> float | None:
    """Custo de compra: preço de venda da tabela do mercadinho (ou o maior entre as tabelas) × percentual."""
    db = get_db()
    p = await db.precos_mercadinho.find_one({"mercadinho_id": mercadinho_id, "produto_codigo": produto_codigo}) if mercadinho_id else None
    if not p:
        p = await db.precos_mercadinho.find_one({"produto_codigo": produto_codigo}, sort=[("preco_venda", -1)])
    return custo_pelo_percentual(p["preco_venda"], pct) if p else None


@router.get("")
async def listar(situacao: Literal["atencao", "vencido", "alerta", "todos"] = "atencao",
                 local: Literal["todos", "central", "mercadinhos"] = "todos",
                 mercadinho_id: str | None = None, _: dict = Depends(pode)):
    db = get_db()
    params = await ler_parametros()
    prazo, pct = params["prazo_alerta_validade_dias"], params["percentual_custo"]
    prazos = await prazos_transferencia(db)  # prazo próprio do produto (07/12/2026); sem ele, o geral
    aceita = {"atencao": {"vencido", "alerta"}, "vencido": {"vencido"}, "alerta": {"alerta"},
              "todos": {"vencido", "alerta", "ok"}}[situacao]
    mercs = {m["_id"]: m async for m in db.mercadinhos.find({"ativo": True})}
    # quanto cada mercadinho pede de cada produto (picklist) -> sugestão de destino ("o que vende mais")
    pedidos: dict[str, list] = {}
    async for e in db.estoque_mercadinho.find({"ativo": True, "quantidade_pedida": {"$gt": 0}}):
        pedidos.setdefault(e["produto_codigo"], []).append((e["quantidade_pedida"], e["mercadinho_id"]))
    itens = []
    if local in ("todos", "mercadinhos"):
        async for v in registros_validade(mercadinho_id or list(mercs), so_com_quantidade=True):
            if v["mercadinho_id"] not in mercs:
                continue
            sit, dias = situacao_validade(v.get("validade"), prazos.get(v["produto_codigo"], prazo))
            if sit not in aceita:
                continue
            custo = await _custo(v["mercadinho_id"], v["produto_codigo"], pct)
            candidatos = sorted((q, m) for q, m in pedidos.get(v["produto_codigo"], []) if m != v["mercadinho_id"])
            sug = candidatos[-1] if candidatos else None
            itens.append({
                "id": v["_id"], "local": "mercadinho", "mercadinho_id": v["mercadinho_id"],
                "mercadinho_nome": mercs[v["mercadinho_id"]]["nome"], "produto_codigo": v["produto_codigo"],
                "produto_nome": v.get("nome"), "categoria": v.get("categoria"), "quantidade": v["quantidade"],
                "validade": v.get("validade"), "situacao_validade": sit, "dias_para_vencer": dias,
                "custo_unitario": custo, "valor": valor(v["quantidade"], custo) if custo else None,
                "sugestao": {"mercadinho_id": sug[1], "mercadinho_nome": mercs[sug[1]]["nome"], "pedido": sug[0]} if sug else None,
            })
    if local in ("todos", "central") and not mercadinho_id:
        em_transferencia = await reservado_em_transferencias(db)
        async for l in db.lotes_central.find({"quantidade": {"$gt": 0}}):
            sit, dias = situacao_validade(l.get("validade"), prazos.get(l["produto_codigo"], prazo))
            if sit not in aceita:
                continue
            candidatos = sorted(pedidos.get(l["produto_codigo"], []))
            sug = candidatos[-1] if candidatos else None
            itens.append({
                "id": l["_id"], "local": "central", "mercadinho_id": None, "mercadinho_nome": "Estoque central",
                "produto_codigo": l["produto_codigo"], "produto_nome": l.get("produto_nome"), "quantidade": l["quantidade"],
                "em_transferencia": em_transferencia.get(l["_id"], 0), "validade": l.get("validade"), "situacao_validade": sit, "dias_para_vencer": dias,
                "custo_unitario": l["custo_unitario"], "valor": valor(l["quantidade"], l["custo_unitario"]),
                "sugestao": {"mercadinho_id": sug[1], "mercadinho_nome": mercs[sug[1]]["nome"], "pedido": sug[0]}
                if sug and sug[1] in mercs else None,
            })
    itens.sort(key=lambda i: (i["validade"] or "9999", i["produto_nome"] or ""))
    resumo = {"vencidos": sum(1 for i in itens if i["situacao_validade"] == "vencido"),
              "vencendo": sum(1 for i in itens if i["situacao_validade"] == "alerta"),
              "valor": round(sum(i["valor"] or 0 for i in itens), 2), "prazo_dias": prazo}
    prio = next((m for m in mercs.values() if m.get("prioritario")), None)
    return {"itens": itens, "resumo": resumo,
            "prioritario": {"id": prio["_id"], "nome": prio["nome"]} if prio else None,
            "mercadinhos": [{"id": m["_id"], "nome": m["nome"]} for m in sorted(mercs.values(), key=lambda m: m["nome"])]}


@router.post("/transferir", status_code=201)
async def transferir(dados: Transferencia, usuario: dict = Depends(pode)):
    db = get_db()
    params = await ler_parametros()
    prazo, pct = params["prazo_alerta_validade_dias"], params["percentual_custo"]
    o, d, q = dados.origem, dados.destino, dados.quantidade
    if o.tipo == "central" and d.tipo == "central":
        raise HTTPException(422, "Escolha um mercadinho de destino.")
    destino_merc = None
    if d.tipo == "mercadinho":
        destino_merc = await db.mercadinhos.find_one({"_id": d.mercadinho_id, "ativo": True}) if d.mercadinho_id else None
        if not destino_merc:
            raise HTTPException(422, "Escolha o mercadinho de destino.")

    agora = datetime.now(timezone.utc)
    if o.tipo == "mercadinho":
        reg = await registro_por_id(o.registro_id) if o.registro_id else None
        if not reg:
            raise HTTPException(404, "Produto não encontrado no mercadinho (envie de novo o arquivo de validade em Importar planograma).")
        if destino_merc and destino_merc["_id"] == reg["mercadinho_id"]:
            raise HTTPException(422, "O destino precisa ser outro mercadinho.")
        origem_merc = await db.mercadinhos.find_one({"_id": reg["mercadinho_id"]})
        produto = {"codigo": reg["produto_codigo"], "nome": reg.get("nome")}
        validade, sit = reg.get("validade"), situacao_validade(reg.get("validade"), prazo)[0]
        custo = dados.custo_unitario or await _custo(reg["mercadinho_id"], reg["produto_codigo"], pct)
    else:
        lote = await db.lotes_central.find_one({"_id": o.lote_id}) if o.lote_id else None
        if not lote:
            raise HTTPException(404, "Lote do estoque central não encontrado.")
        origem_merc = None
        produto = {"codigo": lote["produto_codigo"], "nome": lote.get("produto_nome")}
        validade, sit = lote.get("validade"), situacao_validade(lote.get("validade"), prazo)[0]
        custo = lote["custo_unitario"]
    # 07/12/2026: lote VENCIDO do estoque central pode ser transferido para mercadinho (decisão do Marcone);
    # do mercadinho, o vencido continua só podendo voltar para o central
    if sit == "vencido" and d.tipo == "mercadinho" and o.tipo == "mercadinho":
        raise HTTPException(422, "Produto vencido não vai para mercadinho: só pode voltar para o estoque central.")
    if not custo:
        raise HTTPException(422, "Sem preço na tabela do mercadinho para calcular o custo: informe o custo por unidade.")

    nome_origem = origem_merc["nome"] if origem_merc else "Estoque central"
    nome_destino = destino_merc["nome"] if destino_merc else "Estoque central"
    motivo = (dados.motivo or "").strip() or f"Validade {'vencida' if sit == 'vencido' else 'próxima'}"
    if o.tipo == "central":  # 27/12/2026: vai para a Separação e envio; só conta como transferido depois do envio
        from .lista_compra import _lock  # import aqui: não deixa gerar uma lista (e reservar o mesmo saldo) no meio
        dono = str(uuid.uuid4())
        await _lock(db, dono)
        try:
            lote = await db.lotes_central.find_one({"_id": lote["_id"]})
            sep, mudancas = await pedir(db, usuario, lote, destino_merc, q, motivo)
        finally:
            await db.travas.delete_one({"_id": "gerar_lista", "dono": dono})
        return {**saida(sep), "pendente": True, "situacao_validade": sit, "valor": valor(q, custo),
                "origem_nome": nome_origem, "destino_nome": nome_destino, "separacao_ajustada": mudancas}

    doc = marca_teste({
        "_id": str(uuid.uuid4()), "data": agora, "produto_codigo": produto["codigo"], "produto_nome": produto["nome"],
        "quantidade": q, "validade": validade, "situacao_validade": sit, "custo_unitario": round(custo, 4),
        "valor": valor(q, custo), "motivo": motivo,
        "origem_tipo": o.tipo, "origem_mercadinho_id": origem_merc["_id"] if origem_merc else None, "origem_nome": nome_origem,
        "destino_tipo": d.tipo, "destino_mercadinho_id": destino_merc["_id"] if destino_merc else None, "destino_nome": nome_destino,
        "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"],
    })
    extra = {"transferencia_id": doc["_id"]}
    if not await baixar_quantidade(reg["_id"], q, agora):
        raise HTTPException(422, f"{nome_origem} tem só {reg['quantidade']} unidade(s) com esta validade.")
    if d.tipo == "central":  # devolução: entra no lote do produto com a validade e o custo
        prod = await db.produtos.find_one({"codigo": produto["codigo"]}) or produto
        lote, mov, _ = await entrar_no_central(usuario, prod, q, validade, custo, motivo, "devolucao_mercadinho",
                                               f"Devolução de {nome_origem}", extra)
        doc["movimentacao_central_id"] = mov["_id"]
    await db.transferencias.insert_one(doc)
    await registrar("transferencia", usuario, "transferencia", doc["_id"], {
        "produto": produto["codigo"], "quantidade": q, "de": nome_origem, "para": nome_destino, "validade": validade,
        "valor": doc["valor"]})
    return saida(doc)


@router.get("/transferencias/pendentes")
async def pendentes(_: dict = Depends(pode)):
    """Transferências do central que ainda esperam a separação ou o envio (não contam como transferidas)."""
    cur = get_db().separacoes.find({"origem": ORIGEM, "situacao": {"$in": list(ATIVA)}}).sort("criado_em", -1)
    return [saida(s) async for s in cur]


@router.get("/transferencias")
async def historico(limite: int = Query(100, ge=1, le=500), _: dict = Depends(pode)):
    cur = get_db().transferencias.find({}).sort("data", -1).limit(limite)
    return [saida(t) async for t in cur]


# ---------------------------------------------------------------------------------------------------------------
# Transferência com pausa no estoque central (08/12/2026) — regras em app/pausas.py
# ---------------------------------------------------------------------------------------------------------------
class Pausa(BaseModel):
    origem: Lado
    quantidade: int = Field(gt=0)
    motivo: str | None = Field(default=None, max_length=200)
    custo_unitario: float | None = Field(default=None, gt=0)


@router.post("/pausa", status_code=201)
async def criar_pausa(dados: Pausa, usuario: dict = Depends(pode)):
    """Tira o produto (validade próxima) do mercadinho ou do lote do central e deixa em pausa no central,
    reservado para o mercadinho prioritário, que recebe obrigatoriamente na próxima lista de compra."""
    db = get_db()
    params = await ler_parametros()
    prazos = await prazos_transferencia(db)
    o, q = dados.origem, dados.quantidade
    prio = await db.mercadinhos.find_one({"prioritario": True, "ativo": True})
    if not prio:
        raise HTTPException(422, "Nenhum mercadinho está marcado como prioritário. Marque um em Mercadinhos.")
    agora = datetime.now(timezone.utc)
    if o.tipo == "mercadinho":
        reg = await registro_por_id(o.registro_id) if o.registro_id else None
        if not reg:
            raise HTTPException(404, "Produto não encontrado no mercadinho (envie de novo o arquivo de validade em Importar planograma).")
        if reg["mercadinho_id"] == prio["_id"]:
            raise HTTPException(422, f"Este produto já está no mercadinho prioritário ({prio['nome']}).")
        origem_merc = await db.mercadinhos.find_one({"_id": reg["mercadinho_id"]})
        codigo, nome, validade = reg["produto_codigo"], reg.get("nome"), reg.get("validade")
        custo = dados.custo_unitario or await _custo(reg["mercadinho_id"], codigo, params["percentual_custo"])
    else:
        lote = await db.lotes_central.find_one({"_id": o.lote_id}) if o.lote_id else None
        if not lote:
            raise HTTPException(404, "Lote do estoque central não encontrado.")
        origem_merc = None
        codigo, nome, validade, custo = lote["produto_codigo"], lote.get("produto_nome"), lote.get("validade"), lote["custo_unitario"]
    prazo = prazos.get(codigo, params["prazo_alerta_validade_dias"])
    sit, dias = situacao_validade(validade, prazo)
    if sit != "alerta":
        raise HTTPException(422, f"A pausa no central é só para produto com validade próxima (até {prazo} dias para vencer).")
    if not custo:
        raise HTTPException(422, "Sem preço na tabela do mercadinho para calcular o custo: informe o custo por unidade.")
    nome_origem = origem_merc["nome"] if origem_merc else "Estoque central"
    motivo = (dados.motivo or "").strip() or "Validade próxima — pausa no central para o prioritário"
    prod = await db.produtos.find_one({"codigo": codigo}) or {}
    pausa = marca_teste({
        "_id": str(uuid.uuid4()), "situacao": "em_pausa", "produto_codigo": codigo, "produto_nome": nome or prod.get("nome"),
        "codigo_barras": prod.get("codigo_barras"), "quantidade": q, "validade": validade, "custo_unitario": round(custo, 4),
        "valor": valor(q, custo), "motivo": motivo,
        "origem_tipo": o.tipo, "origem_mercadinho_id": origem_merc["_id"] if origem_merc else None, "origem_nome": nome_origem,
        "destino_mercadinho_id": prio["_id"], "destino_nome": prio["nome"],
        "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "criado_em": agora,
    })
    destino_nome = f"Estoque central (em pausa para {prio['nome']})"
    transf = marca_teste({
        "_id": str(uuid.uuid4()), "data": agora, "produto_codigo": codigo, "produto_nome": pausa["produto_nome"],
        "quantidade": q, "validade": validade, "situacao_validade": sit, "custo_unitario": pausa["custo_unitario"],
        "valor": pausa["valor"], "motivo": motivo, "pausa_id": pausa["_id"],
        "origem_tipo": o.tipo, "origem_mercadinho_id": pausa["origem_mercadinho_id"], "origem_nome": nome_origem,
        "destino_tipo": "pausa", "destino_mercadinho_id": None, "destino_nome": destino_nome,
        "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"],
    })
    if o.tipo == "mercadinho":
        if not await baixar_quantidade(reg["_id"], q, agora):
            raise HTTPException(422, f"{nome_origem} tem só {reg['quantidade']} unidade(s) com esta validade.")
    else:
        await exigir_fora_das_transferencias(db, lote, q)
        _, mov = await sair_do_central(usuario, lote["_id"], q, "pausa", motivo, destino_nome,
                                       {"pausa_id": pausa["_id"], "transferencia_id": transf["_id"]})
        pausa["movimentacao_central_id"] = mov["_id"]
    pausa["transferencia_id"] = transf["_id"]
    await db.pausas_central.insert_one(pausa)
    await db.transferencias.insert_one(transf)
    await registrar("pausa_central", usuario, "pausa_central", pausa["_id"], {
        "produto": codigo, "quantidade": q, "de": nome_origem, "para": prio["nome"], "validade": validade})
    return saida(pausa)


@router.get("/pausas")
async def listar_pausas(situacao: Literal["em_pausa", "enviada", "cancelada", "todas"] = "em_pausa", _: dict = Depends(pode)):
    db = get_db()
    filtro = {} if situacao == "todas" else {"situacao": situacao}
    pausas = [p async for p in db.pausas_central.find(filtro).sort("criado_em", -1).limit(300)]
    ids = [p["separacao_id"] for p in pausas if p.get("separacao_id")]
    seps = {s["_id"]: s async for s in db.separacoes.find({"_id": {"$in": ids}})} if ids else {}
    prio = await db.mercadinhos.find_one({"prioritario": True, "ativo": True})
    out = []
    for p in pausas:
        s = seps.get(p.get("separacao_id"))
        if s and s["situacao"] != "cancelada":
            p["separacao_situacao"] = s["situacao"]
            p["reabastecimento"], p["troca"] = s.get("reabastecimento", 0), s.get("troca", 0)
        out.append(saida(p))
    return {"pausas": out, "prioritario": {"id": prio["_id"], "nome": prio["nome"]} if prio else None}


@router.post("/pausas/{pausa_id}/cancelar")
async def cancelar_pausa(pausa_id: str, usuario: dict = Depends(pode)):
    """Desiste da pausa: o produto, que já está no central, entra no saldo (lote da validade)."""
    db = get_db()
    p = await db.pausas_central.find_one({"_id": pausa_id})
    if not p or p["situacao"] != "em_pausa":
        raise HTTPException(404, "Pausa não encontrada ou já enviada.")
    if p.get("separacao_id") and await db.separacoes.count_documents({"_id": p["separacao_id"], "situacao": "separada"}):
        raise HTTPException(422, "A pausa já foi separada para o envio. Desfaça a separação antes de cancelar.")
    r = await db.pausas_central.update_one({"_id": pausa_id, "situacao": "em_pausa"}, {"$set": {
        "situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc), "cancelada_por_nome": usuario["nome"]}})
    if r.modified_count == 0:
        raise HTTPException(409, "A pausa mudou ao mesmo tempo. Atualize a tela.")
    if p.get("separacao_id"):
        await db.separacoes.update_many({"_id": p["separacao_id"], "situacao": "reservada"}, {"$set": {
            "situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc), "cancelada_por": "Pausa cancelada"}})
    prod = await db.produtos.find_one({"codigo": p["produto_codigo"]}) or {"codigo": p["produto_codigo"], "nome": p.get("produto_nome")}
    lote, mov, _ = await entrar_no_central(usuario, prod, p["quantidade"], p.get("validade"), p["custo_unitario"],
                                           "Pausa cancelada: produto entra no saldo do central", "pausa_cancelada",
                                           f"Pausa de {p['origem_nome']}", {"pausa_id": pausa_id})
    await registrar("pausa_central_cancelada", usuario, "pausa_central", pausa_id,
                    {"produto": p["produto_codigo"], "quantidade": p["quantidade"]})
    return saida(await db.pausas_central.find_one({"_id": pausa_id}))
