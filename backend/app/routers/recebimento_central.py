"""Recebimento no estoque central (pedido de 07/12/2026).

O que é comprado para o estoque central não entra no saldo na hora: fica aqui, pendente, até alguém conferir.
Chegam aqui:
- o excedente de um "Peguei" (quantidade comprada maior que o pedido) quando o destino escolhido é o central;
- os itens da lista que vão direto para o central;
- o "Abastecimento do estoque central" feito no Comprar no mercado (produto, quantidade e valor pago);
- o que volta do mercadinho prioritário na troca da transferência com pausa (08/12/2026).
Na confirmação a pessoa informa a quantidade que chegou e a VALIDADE (ou "sem validade"); só então entra no saldo
(lote do produto: soma, validade mais antiga, custo médio). Diferença na quantidade fica registrada.
Desconsiderar (13/12/2026): o registro sai da fila e NÃO mexe em nenhuma quantidade (fica guardado como
"desconsiderado", com quem fez e quando, e na auditoria).
"""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..security import exige
from ..util import saida
from .central import entrar_no_central

router = APIRouter(prefix="/recebimento-central", tags=["recebimento_central"])
pode = exige("recebimento_central")

ORIGENS = {
    "compra_excedente": "Compra (quantidade a mais)",
    "compra_central": "Compra da lista para o central",
    "abastecimento": "Abastecimento do estoque central",
    "compra_fora_lista": "Compra fora da lista",
    "troca_pausa": "Troca com o mercadinho prioritário",
}


class Confirmar(BaseModel):
    quantidade_recebida: int = Field(ge=0)
    validade: date | None = None
    sem_validade: bool = False
    observacao: str | None = Field(default=None, max_length=300)


async def criar_pendente(usuario: dict, produto: dict, quantidade: int, custo: float, origem: str,
                         item_compra_id: str | None = None, extra: dict | None = None) -> dict:
    """Põe a compra na fila do Recebimento estoque central (ainda não entra no saldo)."""
    agora = datetime.now(timezone.utc)
    doc = marca_teste({
        "_id": str(uuid.uuid4()), "situacao": "pendente", "origem": origem, "item_compra_id": item_compra_id,
        "produto_codigo": produto["codigo"], "produto_nome": produto.get("nome") or produto.get("produto_nome"),
        "codigo_barras": produto.get("codigo_barras"), "categoria": produto.get("categoria"),
        "quantidade": quantidade, "custo_unitario": round(custo, 4),
        "comprado_por_id": usuario["_id"], "comprado_por_nome": usuario["nome"], "criado_em": agora,
        **(extra or {}),
    })
    await get_db().recebimentos_central.insert_one(doc)
    return doc


async def desfazer_pendente(item_compra_id: str) -> None:
    """Compra desfeita (Voltar) antes da conferência: tira da fila. Já conferida, não dá para voltar."""
    db = get_db()
    if await db.recebimentos_central.count_documents({"item_compra_id": item_compra_id, "situacao": "recebido"}):
        raise HTTPException(422, "Não dá para voltar: o estoque central já conferiu o recebimento desta compra.")
    await db.recebimentos_central.delete_many({"item_compra_id": item_compra_id, "situacao": "pendente"})


@router.get("")
async def pendentes(_: dict = Depends(pode)):
    itens = [saida(r) async for r in get_db().recebimentos_central.find({"situacao": "pendente"}).sort("criado_em", 1)]
    for i in itens:
        i["origem_nome"] = ORIGENS.get(i.get("origem"), i.get("origem"))
    return itens


@router.post("/{rec_id}/confirmar")
async def confirmar(rec_id: str, dados: Confirmar, usuario: dict = Depends(pode)):
    db = get_db()
    rec = await db.recebimentos_central.find_one({"_id": rec_id})
    if not rec:
        raise HTTPException(404, "Recebimento não encontrado.")
    if rec["situacao"] != "pendente":
        raise HTTPException(409, "Este produto já foi conferido.")
    if dados.quantidade_recebida > 0 and not dados.validade and not dados.sem_validade:
        raise HTTPException(422, "Informe a validade ou marque 'sem validade'.")
    validade = None if dados.sem_validade or not dados.validade else dados.validade.isoformat()
    agora = datetime.now(timezone.utc)
    r = await db.recebimentos_central.update_one({"_id": rec_id, "situacao": "pendente"}, {"$set": {
        "situacao": "recebido", "quantidade_recebida": dados.quantidade_recebida,
        "divergencia": dados.quantidade_recebida - rec["quantidade"], "validade": validade,
        "observacao": dados.observacao, "recebido_por_id": usuario["_id"], "recebido_por_nome": usuario["nome"],
        "recebido_em": agora}})
    if r.modified_count == 0:
        raise HTTPException(409, "Este produto já foi conferido.")
    lote_id = None
    if dados.quantidade_recebida > 0:
        produto = await db.produtos.find_one({"codigo": rec["produto_codigo"]}) or \
            {"codigo": rec["produto_codigo"], "nome": rec["produto_nome"]}
        lote, mov, _ = await entrar_no_central(
            usuario, produto, dados.quantidade_recebida, validade, rec["custo_unitario"],
            f"Troca com {rec.get('mercadinho_nome')} (pausa) — enviado por {rec['comprado_por_nome']}"
            if rec.get("origem") == "troca_pausa" else f"Recebimento estoque central — comprado por {rec['comprado_por_nome']}",
            "devolucao_mercadinho" if rec.get("origem") == "troca_pausa" else "entrada_compra",
            ORIGENS.get(rec.get("origem"), "Compra"), {"recebimento_central_id": rec_id, "item_compra_id": rec.get("item_compra_id")})
        lote_id = lote["_id"]
        await db.recebimentos_central.update_one({"_id": rec_id}, {"$set": {"lote_central_id": lote_id,
                                                                          "movimentacao_central_id": mov["_id"]}})
    if rec.get("item_compra_id"):
        await db.itens_compra.update_one({"_id": rec["item_compra_id"]}, {"$set": {"lote_central_id": lote_id}})
    await registrar("recebimento_central", usuario, "recebimento_central", rec_id, {
        "produto": rec["produto_codigo"], "enviado": rec["quantidade"], "recebido": dados.quantidade_recebida,
        "validade": validade, "observacao": dados.observacao})
    return saida(await db.recebimentos_central.find_one({"_id": rec_id}))


@router.post("/{rec_id}/desconsiderar")
async def desconsiderar(rec_id: str, usuario: dict = Depends(pode)):
    """Tira o registro da fila sem entrar no saldo e sem alterar nenhuma quantidade."""
    db = get_db()
    rec = await db.recebimentos_central.find_one({"_id": rec_id})
    if not rec:
        raise HTTPException(404, "Recebimento não encontrado.")
    r = await db.recebimentos_central.update_one({"_id": rec_id, "situacao": "pendente"}, {"$set": {
        "situacao": "desconsiderado", "desconsiderado_por_id": usuario["_id"],
        "desconsiderado_por_nome": usuario["nome"], "desconsiderado_em": datetime.now(timezone.utc)}})
    if r.modified_count == 0:
        raise HTTPException(409, "Este produto já foi conferido ou desconsiderado.")
    await registrar("recebimento_central_desconsiderado", usuario, "recebimento_central", rec_id, {
        "produto": rec["produto_codigo"], "quantidade": rec["quantidade"], "origem": rec.get("origem")})
    return saida(await db.recebimentos_central.find_one({"_id": rec_id}))
