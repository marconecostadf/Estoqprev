from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings
from .db import get_db
from .modelo import NOVO, modelo_prevencao
from .permissoes import PERFIL_ADMIN, PERMISSOES

_bearer = HTTPBearer(auto_error=False)


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode(), bcrypt.gensalt()).decode()


def confere_senha(senha: str, hash_: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode(), hash_.encode())
    except ValueError:
        return False


def _secret() -> str:
    if not settings.jwt_secret:
        raise RuntimeError("JWT_SECRET não configurado no .env")
    return settings.jwt_secret


def cria_token(funcionario_id: str) -> str:
    agora = datetime.now(timezone.utc)
    payload = {"sub": funcionario_id, "iat": agora, "exp": agora + timedelta(hours=settings.jwt_expira_horas)}
    return jwt.encode(payload, _secret(), algorithm="HS256")


async def permissoes_do_perfil(perfil_id: str) -> list[str]:
    if perfil_id == PERFIL_ADMIN:
        return list(PERMISSOES)
    perfil = await get_db().perfis.find_one({"_id": perfil_id})
    return list(perfil.get("permissoes", [])) if perfil else []


async def usuario_do_token(token: str) -> dict | None:
    """Usado pelo WebSocket, que recebe o token pela URL."""
    try:
        payload = jwt.decode(token, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    func = await get_db().funcionarios.find_one({"_id": payload.get("sub")})
    if not func or not func.get("ativo", True):
        return None
    func["permissoes"] = await permissoes_do_perfil(func["perfil_id"])
    return func


async def usuario_atual(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    erro = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão expirada ou inválida. Entre novamente.")
    if cred is None:
        raise erro
    try:
        payload = jwt.decode(cred.credentials, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise erro
    func = await get_db().funcionarios.find_one({"_id": payload.get("sub")})
    if not func or not func.get("ativo", True):
        raise erro
    func["permissoes"] = await permissoes_do_perfil(func["perfil_id"])
    return func


def exige(permissao: str):
    """Dependência: bloqueia (403) quem não tem a permissão no perfil."""
    async def _dep(usuario: dict = Depends(usuario_atual)) -> dict:
        if permissao not in usuario["permissoes"]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Seu perfil não tem acesso a esta tela.")
        return usuario
    return _dep


def exige_alguma(*permissoes: str):
    """Dependência: libera quem tem pelo menos uma das permissões."""
    async def _dep(usuario: dict = Depends(usuario_atual)) -> dict:
        if not set(permissoes) & set(usuario["permissoes"]):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Seu perfil não tem acesso a esta tela.")
        return usuario
    return _dep


def exige_no_modelo(anteriores: tuple[str, ...], novas: tuple[str, ...] = ()):
    """Dependência: libera quem tem uma das permissões `anteriores`; no modelo novo da prevenção de perdas
    (27/12/2026), também quem tem uma das `novas`. Voltar ao modelo anterior devolve os acessos de antes."""
    async def _dep(usuario: dict = Depends(usuario_atual)) -> dict:
        tem = set(usuario["permissoes"])
        if set(anteriores) & tem or (set(novas) & tem and await modelo_prevencao() == NOVO):
            return usuario
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Seu perfil não tem acesso a esta tela.")
    return _dep


async def so_administrador(usuario: dict = Depends(usuario_atual)) -> dict:
    if usuario.get("perfil_id") != PERFIL_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só o administrador pode fazer isto.")
    return usuario
