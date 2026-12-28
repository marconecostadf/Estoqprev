"""Transferência do estoque central para um mercadinho pela Separação e envio (pedido do Marcone, 27/12/2026).

- Transferir um lote do central não tira o produto na hora: cria um pedido na Separação e envio ("A separar") e
  reserva a quantidade no lote. O saldo do central só baixa quando o envio é feito;
- o pedido não depende da lista de compra: gerar outra lista, Excluir lista ou Limpar base não cancelam nem concluem.
  Ele só sai da fila quando é enviado ou quando alguém cancela a transferência;
- só no envio a transferência entra no Histórico de transferências (coleção `transferencias`, com `separacao_id`).
  Nas contas do que já foi mandado ao mercadinho vale a separação; o registro com `separacao_id` não soma de novo.
"""
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from .auditoria import registrar
from .calculos import valor
from .db import marca_teste
from .reservas_central import acertar_reservas

ORIGEM = "transferencia"
ATIVA = ("reservada", "separada")
# separações que saem da fila quando a lista é refeita, excluída ou zerada (as transferências ficam)
RESERVADA_DA_LISTA = {"situacao": "reservada", "origem": {"$ne": ORIGEM}}
# transferências que não passaram pela Separação (as que passaram já contam pela separação)
SEM_SEPARACAO = {"separacao_id": {"$exists": False}}


async def reservado_em_transferencias(db, lote_id: str | None = None) -> dict[str, int]:
    """{lote_id: unidades} já pedidas para transferência e ainda não enviadas."""
    filtro: dict = {"origem": ORIGEM, "situacao": {"$in": list(ATIVA)}}
    if lote_id:
        filtro["lote_id"] = lote_id
    total: dict[str, int] = {}
    async for s in db.separacoes.find(filtro, {"lote_id": 1, "quantidade": 1}):
        total[s["lote_id"]] = total.get(s["lote_id"], 0) + s["quantidade"]
    return total


async def exigir_fora_das_transferencias(db, lote: dict, quantidade: int) -> None:
    """Bloqueia uma saída do lote que usaria o que está esperando o envio de uma transferência."""
    preso = (await reservado_em_transferencias(db, lote["_id"])).get(lote["_id"], 0)
    livre = max(0, lote["quantidade"] - preso)
    if preso and quantidade > livre:
        raise HTTPException(422, f"{preso} unidade(s) deste lote estão em transferência na Separação e envio; "
                                 f"só {livre} estão livres. Para usar as outras, cancele a transferência antes.")


async def pedir(db, usuario: dict, lote: dict, merc: dict, quantidade: int, motivo: str) -> tuple[dict, list[dict]]:
    """Coloca a transferência na Separação e envio. Devolve (separação, o que mudou nas outras separações).

    Se o lote já estava reservado pela lista de compra, a transferência tem preferência: primeiro ela substitui a
    reserva do mesmo mercadinho; o que ainda faltar para outros mercadinhos segue a regra do ajuste do central (vai
    para a compra). O que já foi separado não é mexido."""
    agora = datetime.now(timezone.utc)
    seps = [s async for s in db.separacoes.find({"lote_id": lote["_id"], "situacao": {"$in": list(ATIVA)}})]
    da_lista = [s for s in seps if s["situacao"] == "reservada" and s.get("origem") != ORIGEM]
    na_lista = sum(s["quantidade"] for s in da_lista)
    livre = max(0, lote["quantidade"] - (sum(s["quantidade"] for s in seps) - na_lista))
    if quantidade > livre:
        preso = lote["quantidade"] - livre
        raise HTTPException(422, f"O estoque central tem só {livre} unidade(s) de {lote.get('produto_nome')} para transferir"
                                 + (f" ({preso} já estão separadas ou em outra transferência)." if preso else "."))
    prod = await db.produtos.find_one({"codigo": lote["produto_codigo"]}) or {}
    s = marca_teste({
        "_id": str(uuid.uuid4()), "geracao_id": None, "situacao": "reservada", "origem": ORIGEM,
        "mercadinho_id": merc["_id"], "mercadinho_nome": merc["nome"], "prioritario": bool(merc.get("prioritario")),
        "produto_codigo": lote["produto_codigo"], "produto_nome": lote.get("produto_nome") or prod.get("nome"),
        "codigo_barras": prod.get("codigo_barras"), "lote_id": lote["_id"], "lote_numero": lote.get("numero") or 1,
        "validade": lote.get("validade"), "quantidade": quantidade, "custo_unitario": lote["custo_unitario"],
        "motivo": motivo, "criado_em": agora, "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
    })
    await db.separacoes.insert_one(s)

    mudancas = []
    excesso = na_lista - (livre - quantidade)
    for r in da_lista:
        if excesso <= 0:
            break
        if r["mercadinho_id"] != merc["_id"]:
            continue
        corte = min(excesso, r["quantidade"])
        fica = r["quantidade"] - corte
        muda = {"quantidade": fica, "ajustado_em": agora, "ajustado_por_nome": usuario["nome"]}
        if fica == 0:
            muda.update({"situacao": "cancelada", "cancelada_em": agora, "cancelada_motivo": "transferencia"})
        feito = await db.separacoes.update_one(
            {"_id": r["_id"], "situacao": "reservada", "quantidade": r["quantidade"]}, {"$set": muda})
        if feito.modified_count:
            excesso -= corte
            mudancas.append({"mercadinho_nome": r.get("mercadinho_nome"), "produto_nome": r.get("produto_nome"),
                             "de": r["quantidade"], "para": fica, "para_compra": 0})
    if excesso > 0:
        mudancas += await acertar_reservas(db, lote["produto_codigo"], usuario)
    await registrar("transferencia_pedida", usuario, "separacao", s["_id"], {
        "produto": s["produto_codigo"], "quantidade": quantidade, "de": "Estoque central", "para": merc["nome"],
        "validade": s["validade"]})
    return s, mudancas


async def concluir(db, s: dict, usuario: dict, mov: dict, situacao_validade: str) -> dict:
    """O envio foi feito: agora sim a transferência entra no Histórico de transferências."""
    custo = s.get("custo_unitario") or 0
    doc = marca_teste({
        "_id": str(uuid.uuid4()), "data": s["enviado_em"], "separacao_id": s["_id"],
        "produto_codigo": s["produto_codigo"], "produto_nome": s.get("produto_nome"), "quantidade": s["quantidade"],
        "validade": s.get("validade"), "situacao_validade": situacao_validade, "custo_unitario": round(custo, 4),
        "valor": valor(s["quantidade"], custo), "motivo": s.get("motivo"),
        "origem_tipo": "central", "origem_mercadinho_id": None, "origem_nome": "Estoque central",
        "destino_tipo": "mercadinho", "destino_mercadinho_id": s["mercadinho_id"], "destino_nome": s.get("mercadinho_nome"),
        "funcionario_id": s.get("criado_por_id"), "funcionario_nome": s.get("criado_por_nome"),
        "enviado_por_id": usuario["_id"], "enviado_por_nome": usuario["nome"], "movimentacao_central_id": mov["_id"],
    })
    await db.transferencias.insert_one(doc)
    await registrar("transferencia", usuario, "transferencia", doc["_id"], {
        "produto": doc["produto_codigo"], "quantidade": doc["quantidade"], "de": doc["origem_nome"],
        "para": doc["destino_nome"], "validade": doc["validade"], "valor": doc["valor"]})
    return doc


async def cancelar(db, sep_id: str, usuario: dict) -> dict:
    """Desiste da transferência antes do envio: a quantidade volta a ficar livre no lote."""
    s = await db.separacoes.find_one({"_id": sep_id, "origem": ORIGEM})
    if not s or s["situacao"] not in ATIVA:
        raise HTTPException(404, "Transferência não encontrada, já enviada ou já cancelada.")
    if s["situacao"] == "separada":
        raise HTTPException(422, "A transferência já foi separada. Desfaça a separação antes de cancelar.")
    r = await db.separacoes.update_one({"_id": sep_id, "situacao": "reservada"}, {"$set": {
        "situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc), "cancelada_motivo": "transferencia_cancelada",
        "cancelada_por_nome": usuario["nome"]}})
    if r.modified_count == 0:
        raise HTTPException(409, "A transferência mudou ao mesmo tempo. Atualize a tela.")
    await registrar("transferencia_cancelada", usuario, "separacao", sep_id, {
        "produto": s["produto_codigo"], "quantidade": s["quantidade"], "para": s.get("mercadinho_nome")})
    return await db.separacoes.find_one({"_id": sep_id})
