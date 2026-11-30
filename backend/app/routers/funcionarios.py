import re
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..security import exige, hash_senha
from ..util import saida

router = APIRouter(prefix="/funcionarios", tags=["funcionários"])
pode = exige("funcionarios")

SENHA_MIN = 1  # regra do Marcone: a senha pode ter qualquer quantidade de caracteres
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def limpa_email(email: str | None) -> str | None:
    if email is None:
        return None
    e = email.strip().lower()
    if not e:
        return None
    if not EMAIL.match(e):
        raise HTTPException(422, "E-mail inválido.")
    return e


def valida_nascimento(d: date | None) -> str | None:
    if d is None:
        return None
    if d >= date.today() or d.year < 1900:
        raise HTTPException(422, "Data de nascimento inválida.")
    return d.isoformat()


class FuncionarioNovo(BaseModel):
    nome: str = Field(min_length=1)
    email: str | None = None
    login: str | None = None  # contas antigas (antes do login por e-mail)
    data_nascimento: date | None = None
    senha: str
    perfil_id: str
    ativo: bool = True

    @field_validator("nome")
    @classmethod
    def _limpa(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("campo obrigatório")
        return v


class FuncionarioEdicao(BaseModel):
    nome: str | None = None
    email: str | None = None
    data_nascimento: date | None = None
    perfil_id: str | None = None
    ativo: bool | None = None
    senha: str | None = None


def _valida_senha(senha: str) -> None:
    if len(senha) < SENHA_MIN:
        raise HTTPException(422, "Informe a senha.")


async def email_livre(email: str, func_id: str | None = None) -> None:
    db = get_db()
    if await db.funcionarios.find_one({"$or": [{"email": email}, {"login": email}], "_id": {"$ne": func_id}}):
        raise HTTPException(409, "Já existe uma conta com este e-mail.")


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
    email = limpa_email(dados.email)
    login_ = email or (dados.login or "").strip().lower()
    if not login_:
        raise HTTPException(422, "Informe o e-mail.")
    if not email and len(login_) < 3:
        raise HTTPException(422, "O usuário de login precisa ter pelo menos 3 caracteres.")
    _valida_senha(dados.senha)
    await _valida_perfil(dados.perfil_id)
    if email:
        await email_livre(email)
    if await db.funcionarios.find_one({"login": login_}):
        raise HTTPException(409, "Já existe um funcionário com este usuário de login.")
    doc = marca_teste({
        "_id": str(uuid.uuid4()),
        "nome": dados.nome,
        "login": login_,
        "senha_hash": hash_senha(dados.senha),
        "perfil_id": dados.perfil_id,
        "ativo": dados.ativo,
        "acesso": "aprovado",
        "criado_em": datetime.now(timezone.utc),
    })
    if email:
        doc["email"] = email
    if dados.data_nascimento:
        doc["data_nascimento"] = valida_nascimento(dados.data_nascimento)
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
    if dados.email is not None:
        email = limpa_email(dados.email)
        if email:
            await email_livre(email, func_id)
            mud["email"] = email
    if dados.data_nascimento is not None:
        mud["data_nascimento"] = valida_nascimento(dados.data_nascimento)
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


# ---- Aprovação de acesso (contas criadas pela própria pessoa na tela de login) ----
pode_aprovar = exige("acessos")


class Aprovacao(BaseModel):
    perfil_id: str


@router.get("/pendentes")
async def pendentes(_: dict = Depends(pode_aprovar)):
    cur = get_db().funcionarios.find({"acesso": "pendente"}).sort("criado_em", 1)
    return [saida(f) async for f in cur]


async def _pendente(func_id: str) -> dict:
    f = await get_db().funcionarios.find_one({"_id": func_id})
    if not f:
        raise HTTPException(404, "Conta não encontrada.")
    if f.get("acesso") != "pendente":
        raise HTTPException(422, "Esta conta não está aguardando aprovação.")
    return f


@router.post("/{func_id}/aprovar")
async def aprovar(func_id: str, dados: Aprovacao, usuario: dict = Depends(pode_aprovar)):
    f = await _pendente(func_id)
    await _valida_perfil(dados.perfil_id)
    if dados.perfil_id == PERFIL_ADMIN and "funcionarios" not in usuario["permissoes"]:
        raise HTTPException(403, "Só quem cadastra funcionários pode aprovar alguém como Administrador.")
    agora = datetime.now(timezone.utc)
    await get_db().funcionarios.update_one({"_id": func_id}, {"$set": {
        "acesso": "aprovado", "ativo": True, "perfil_id": dados.perfil_id, "aprovado_em": agora,
        "aprovado_por_id": usuario["_id"], "aprovado_por_nome": usuario["nome"]}})
    await registrar("acesso_aprovado", usuario, "funcionario", func_id,
                    {"nome": f["nome"], "email": f.get("email"), "perfil_id": dados.perfil_id})
    return saida(await get_db().funcionarios.find_one({"_id": func_id}))


@router.post("/{func_id}/recusar")
async def recusar(func_id: str, usuario: dict = Depends(pode_aprovar)):
    f = await _pendente(func_id)
    await get_db().funcionarios.update_one({"_id": func_id}, {"$set": {
        "acesso": "recusado", "ativo": False, "recusado_em": datetime.now(timezone.utc),
        "recusado_por_nome": usuario["nome"]}})
    await registrar("acesso_recusado", usuario, "funcionario", func_id, {"nome": f["nome"], "email": f.get("email")})
    return saida(await get_db().funcionarios.find_one({"_id": func_id}))
