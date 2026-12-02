import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..security import exige
from ..util import saida

router = APIRouter(prefix="/mercadinhos", tags=["mercadinhos"])
pode = exige("mercadinhos")


class MercadinhoNovo(BaseModel):
    nome: str
    endereco: str = ""
    prioritario: bool = False
    ativo: bool = True
    codigo_touchpay: str = ""
    sindico_nome: str = ""
    sindico_telefone: str = ""


class MercadinhoEdicao(BaseModel):
    nome: str | None = None
    endereco: str | None = None
    prioritario: bool | None = None
    ativo: bool | None = None
    codigo_touchpay: str | None = None
    sindico_nome: str | None = None
    sindico_telefone: str | None = None


def telefone_br(t: str | None) -> str | None:
    """Só números, com DDI 55 (WhatsApp). Aceita (61) 99999-9999, 61999999999 ou +55 61 99999-9999."""
    d = re.sub(r"\D", "", t or "")
    if not d:
        return None
    if not d.startswith("55") or len(d) <= 11:
        d = "55" + d
    if len(d) not in (12, 13):
        raise HTTPException(422, "Telefone inválido: use DDD + número, ex.: (61) 99999-9999.")
    return d


async def _codigo_livre(codigo: str, merc_id: str | None) -> None:
    """O código do ponto de venda no TouchPay liga os arquivos importados ao mercadinho: não pode repetir."""
    if codigo and not codigo.isdigit():
        raise HTTPException(422, "O código do TouchPay tem só números (ex.: 144480).")
    if codigo and await get_db().mercadinhos.find_one({"codigo_touchpay": codigo, "_id": {"$ne": merc_id}}):
        raise HTTPException(409, f"O código {codigo} do TouchPay já está em outro mercadinho.")


async def _desmarca_outros_prioritarios(merc_id: str) -> list[str]:
    """Só um mercadinho pode ser prioritário: desmarca os demais e devolve os nomes."""
    db = get_db()
    outros = [m["nome"] async for m in db.mercadinhos.find({"prioritario": True, "_id": {"$ne": merc_id}})]
    if outros:
        await db.mercadinhos.update_many({"prioritario": True, "_id": {"$ne": merc_id}}, {"$set": {"prioritario": False}})
    return outros


@router.get("")
async def listar(_: dict = Depends(pode)):
    return [saida(m) async for m in get_db().mercadinhos.find({}).sort("nome", 1)]


@router.post("", status_code=201)
async def criar(dados: MercadinhoNovo, usuario: dict = Depends(pode)):
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(422, "O nome do mercadinho é obrigatório.")
    db = get_db()
    if await db.mercadinhos.find_one({"nome": nome}):
        raise HTTPException(409, "Já existe um mercadinho com este nome.")
    cod = dados.codigo_touchpay.strip()
    await _codigo_livre(cod, None)
    doc = marca_teste({
        "_id": str(uuid.uuid4()), "nome": nome, "endereco": dados.endereco.strip(), "codigo_touchpay": cod or None,
        "prioritario": dados.prioritario, "ativo": dados.ativo, "criado_em": datetime.now(timezone.utc),
        "sindico_nome": dados.sindico_nome.strip() or None, "sindico_telefone": telefone_br(dados.sindico_telefone),
    })
    await db.mercadinhos.insert_one(doc)
    detalhes = {"nome": nome, "prioritario": dados.prioritario}
    if dados.prioritario:
        detalhes["prioritario_desmarcado_em"] = await _desmarca_outros_prioritarios(doc["_id"])
    await registrar("mercadinho_criado", usuario, "mercadinho", doc["_id"], detalhes)
    return saida(doc)


@router.put("/{merc_id}")
async def editar(merc_id: str, dados: MercadinhoEdicao, usuario: dict = Depends(pode)):
    db = get_db()
    atual = await db.mercadinhos.find_one({"_id": merc_id})
    if not atual:
        raise HTTPException(404, "Mercadinho não encontrado.")
    mud = {k: (v.strip() if isinstance(v, str) else v) for k, v in dados.model_dump(exclude_none=True).items()}
    if "nome" in mud:
        if not mud["nome"]:
            raise HTTPException(422, "O nome do mercadinho é obrigatório.")
        if await db.mercadinhos.find_one({"nome": mud["nome"], "_id": {"$ne": merc_id}}):
            raise HTTPException(409, "Já existe um mercadinho com este nome.")
    if "codigo_touchpay" in mud:
        await _codigo_livre(mud["codigo_touchpay"], merc_id)
        mud["codigo_touchpay"] = mud["codigo_touchpay"] or None
    if "sindico_telefone" in mud:
        mud["sindico_telefone"] = telefone_br(mud["sindico_telefone"])
    if "sindico_nome" in mud:
        mud["sindico_nome"] = mud["sindico_nome"] or None
    if mud:
        await db.mercadinhos.update_one({"_id": merc_id}, {"$set": mud})
        antes = {k: atual.get(k) for k in mud}
        detalhes = {"antes": antes, "depois": mud}
        if mud.get("prioritario") is True:
            desmarcados = await _desmarca_outros_prioritarios(merc_id)
            if desmarcados:
                detalhes["prioritario_desmarcado_em"] = desmarcados
        await registrar("mercadinho_alterado", usuario, "mercadinho", merc_id, detalhes)
    return saida(await db.mercadinhos.find_one({"_id": merc_id}))
