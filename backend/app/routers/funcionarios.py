import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..security import exige, hash_senha
from ..util import saida

router = APIRouter(prefix="/funcionarios", tags=["funcionários"])
pode = exige("funcionarios")

SENHA_MIN = 6


class FuncionarioNovo(BaseModel):
    nome: str = Field(min_length=1)
    login: str = Field(min_length=3)
    senha: str
    perfil_id: str
    ativo: bool = True

    @field_validator("nome", "login")
    @classmethod
    def _limpa(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("campo obrigatório")
        return v


class FuncionarioEdicao(BaseModel):
    nome: str | None = None
    perfil_id: str | None = None
    ativo: bool | None = None
    senha: str | None = None


def _valida_senha(senha: str) -> None:
    if len(senha) < SENHA_MIN:
        raise HTTPException(422, f"A senha precisa ter pelo menos {SENHA_MIN} caracteres.")


async def _valida_perfil(perfil_id: str) -> None:
    if not await get_db().perfis.find_one({"_id": perfil_id}):
        raise HTTPException(422, "Perfil inexistente.")


@router.get("")
async def listar(_: dict = Depends(pode)):
    cur = get_db().funcionarios.find({}).sort("nome", 1)
    return [saida(f) async for f in cur]


@router.post("", status_code=201)
async def criar(dados: FuncionarioNovo, usuario: dict = Depends(pode)):
    db = get_db()
    login_ = dados.login.lower()
    _valida_senha(dados.senha)
    await _valida_perfil(dados.perfil_id)
    if await db.funcionarios.find_one({"login": login_}):
        raise HTTPException(409, "Já existe um funcionário com este usuário de login.")
    doc = marca_teste({
        "_id": str(uuid.uuid4()),
        "nome": dados.nome,
        "login": login_,
        "senha_hash": hash_senha(dados.senha),
        "perfil_id": dados.perfil_id,
        "ativo": dados.ativo,
        "criado_em": datetime.now(timezone.utc),
    })
    await db.funcionarios.insert_one(doc)
    await registrar("funcionario_criado", usuario, "funcionario", doc["_id"],
                    {"nome": doc["nome"], "login": login_, "perfil_id": dados.perfil_id})
    return saida(doc)


@router.put("/{func_id}")
async def editar(func_id: str, dados: FuncionarioEdicao, usuario: dict = Depends(pode)):
    db = get_db()
    atual = await db.funcionarios.find_one({"_id": func_id})
    if not atual:
        raise HTTPException(404, "Funcionário não encontrado.")
    mud: dict = {}
    if dados.nome is not None:
        if not dados.nome.strip():
            raise HTTPException(422, "O nome é obrigatório.")
        mud["nome"] = dados.nome.strip()
    if dados.perfil_id is not None:
        await _valida_perfil(dados.perfil_id)
        mud["perfil_id"] = dados.perfil_id
    if dados.ativo is not None:
        mud["ativo"] = dados.ativo
    if dados.senha:
        _valida_senha(dados.senha)
        mud["senha_hash"] = hash_senha(dados.senha)

    if func_id == usuario["_id"] and (mud.get("ativo") is False or mud.get("perfil_id", atual["perfil_id"]) != atual["perfil_id"]):
        raise HTTPException(422, "Você não pode inativar nem trocar o perfil do seu próprio usuário.")

    era_admin_ativo = atual["perfil_id"] == PERFIL_ADMIN and atual.get("ativo", True)
    continua = mud.get("perfil_id", atual["perfil_id"]) == PERFIL_ADMIN and mud.get("ativo", atual.get("ativo", True))
    if era_admin_ativo and not continua:
        outros = await db.funcionarios.count_documents({"perfil_id": PERFIL_ADMIN, "ativo": True, "_id": {"$ne": func_id}})
        if outros == 0:
            raise HTTPException(422, "É preciso manter pelo menos um Administrador ativo.")

    if mud:
        await db.funcionarios.update_one({"_id": func_id}, {"$set": mud})
        detalhes = {k: v for k, v in mud.items() if k != "senha_hash"}
        if "senha_hash" in mud:
            detalhes["senha"] = "alterada"
        await registrar("funcionario_alterado", usuario, "funcionario", func_id, detalhes)
    return saida(await db.funcionarios.find_one({"_id": func_id}))
