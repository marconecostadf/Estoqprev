from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from ..auditoria import registrar
from ..db import get_db
from .funcionarios import SENHA_MIN
from ..security import confere_senha, cria_token, hash_senha, permissoes_do_perfil, usuario_atual

router = APIRouter(prefix="/auth", tags=["autenticação"])


class LoginEntrada(BaseModel):
    login: str
    senha: str


async def _dados_usuario(func: dict) -> dict:
    perfil = await get_db().perfis.find_one({"_id": func["perfil_id"]})
    return {
        "id": func["_id"],
        "nome": func["nome"],
        "login": func["login"],
        "perfil_id": func["perfil_id"],
        "perfil_nome": perfil["nome"] if perfil else func["perfil_id"],
        "permissoes": func.get("permissoes") or await permissoes_do_perfil(func["perfil_id"]),
    }


@router.post("/login")
async def login(dados: LoginEntrada):
    login_ = dados.login.strip().lower()
    func = await get_db().funcionarios.find_one({"login": login_})
    if not func or not confere_senha(dados.senha, func.get("senha_hash", "")):
        await registrar("login_falhou", None, "funcionario", func["_id"] if func else None, {"login": login_})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos.")
    if not func.get("ativo", True):
        await registrar("login_falhou", None, "funcionario", func["_id"], {"login": login_, "motivo": "inativo"})
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Funcionário inativo. Procure o administrador.")
    await registrar("login", func, "funcionario", func["_id"])
    return {"token": cria_token(func["_id"]), "usuario": await _dados_usuario(func)}


@router.get("/eu")
async def eu(usuario: dict = Depends(usuario_atual)):
    return await _dados_usuario(usuario)


class TrocaSenha(BaseModel):
    senha_atual: str
    nova_senha: str


@router.post("/trocar-senha")
async def trocar_senha(dados: TrocaSenha, usuario: dict = Depends(usuario_atual)):
    """Qualquer funcionário logado pode trocar a própria senha, informando a atual."""
    if not confere_senha(dados.senha_atual, usuario.get("senha_hash", "")):
        raise HTTPException(422, "A senha atual está incorreta.")
    if len(dados.nova_senha) < SENHA_MIN:
        raise HTTPException(422, f"A senha precisa ter pelo menos {SENHA_MIN} caracteres.")
    await get_db().funcionarios.update_one({"_id": usuario["_id"]}, {"$set": {"senha_hash": hash_senha(dados.nova_senha)}})
    await registrar("senha_trocada", usuario, "funcionario", usuario["_id"])
    return {"ok": True}
