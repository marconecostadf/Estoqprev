import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..modelo import NOVO, modelo_prevencao
from ..permissoes import PERFIL_ADMIN, PERMISSOES, PERMISSOES_MODELO_NOVO
from ..security import exige, usuario_atual
from ..util import saida

router = APIRouter(prefix="/perfis", tags=["perfis"])


class PerfilNovo(BaseModel):
    nome: str
    permissoes: list[str] = []


class PerfilEdicao(BaseModel):
    nome: str | None = None
    permissoes: list[str] | None = None


def _valida_permissoes(permissoes: list[str]) -> list[str]:
    invalidas = [p for p in permissoes if p not in PERMISSOES]
    if invalidas:
        raise HTTPException(422, f"Permissões desconhecidas: {', '.join(invalidas)}")
    return sorted(set(permissoes))


async def _valida_nome(nome: str, ignorar_id: str | None = None) -> str:
    nome = nome.strip()
    if not nome:
        raise HTTPException(422, "O nome do perfil é obrigatório.")
    existente = await get_db().perfis.find_one({"nome": {"$regex": f"^{re.escape(nome)}$", "$options": "i"}})
    if existente and existente["_id"] != ignorar_id:
        raise HTTPException(409, "Já existe um perfil com este nome.")
    return nome


async def _perfis_ou_funcionarios(usuario: dict = Depends(usuario_atual)) -> dict:
    if not {"perfis", "funcionarios"} & set(usuario["permissoes"]):
        raise HTTPException(403, "Seu perfil não tem acesso a esta tela.")
    return usuario


@router.get("")
async def listar(_: dict = Depends(_perfis_ou_funcionarios)):
    perfis = [saida(p) async for p in get_db().perfis.find({})]
    for p in perfis:
        if p["id"] == PERFIL_ADMIN:
            p["permissoes"] = list(PERMISSOES)
    nomes = PERMISSOES | (PERMISSOES_MODELO_NOVO if await modelo_prevencao() == NOVO else {})
    return {"perfis": perfis, "catalogo": [{"chave": k, "nome": v} for k, v in nomes.items()]}


@router.put("/{perfil_id}")
async def editar(perfil_id: str, dados: PerfilEdicao, usuario: dict = Depends(exige("perfis"))):
    db = get_db()
    perfil = await db.perfis.find_one({"_id": perfil_id})
    if not perfil:
        raise HTTPException(404, "Perfil não encontrado.")
    if perfil_id == PERFIL_ADMIN:
        raise HTTPException(422, "O perfil Administrador tem sempre todas as permissões e não pode ser alterado.")
    mud: dict = {}
    if dados.nome is not None:
        mud["nome"] = await _valida_nome(dados.nome, perfil_id)
    if dados.permissoes is not None:
        mud["permissoes"] = _valida_permissoes(dados.permissoes)
    if mud:
        await db.perfis.update_one({"_id": perfil_id}, {"$set": mud})
        await registrar("perfil_alterado", usuario, "perfil", perfil_id,
                        {"antes": {k: perfil.get(k) for k in mud}, "depois": mud})
    return saida(await db.perfis.find_one({"_id": perfil_id}))


@router.post("", status_code=201)
async def criar(dados: PerfilNovo, usuario: dict = Depends(exige("perfis"))):
    doc = marca_teste({
        "_id": str(uuid.uuid4()),
        "nome": await _valida_nome(dados.nome),
        "permissoes": _valida_permissoes(dados.permissoes),
        "fixo": False,
    })
    await get_db().perfis.insert_one(doc)
    await registrar("perfil_criado", usuario, "perfil", doc["_id"], {"nome": doc["nome"], "permissoes": doc["permissoes"]})
    return saida(doc)
