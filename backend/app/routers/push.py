"""Inscrição do celular/navegador para receber notificações push (05/12/2026).

Quem recebe hoje: os administradores (perfil Administrador). Cada aparelho que tocar "Ativar notificações" na
tela Início fica inscrito. Inscrição que o navegador recusar (404/410) é apagada ao enviar.
"""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import webpush
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..security import usuario_atual

router = APIRouter(prefix="/push", tags=["notificações push"])
log = logging.getLogger(__name__)


class Chaves(BaseModel):
    p256dh: str
    auth: str


class Inscricao(BaseModel):
    endpoint: str
    keys: Chaves


class Saida(BaseModel):
    endpoint: str


@router.get("/chave")
async def chave(_: dict = Depends(usuario_atual)):
    return {"chave_publica": webpush.settings.vapid_publica or None, "configurado": webpush.configurado()}


@router.post("/inscricao", status_code=201)
async def inscrever(dados: Inscricao, usuario: dict = Depends(usuario_atual)):
    if not dados.endpoint.startswith("https://"):
        raise HTTPException(422, "Endereço de notificação inválido.")
    db = get_db()
    await db.push_inscricoes.update_one({"endpoint": dados.endpoint}, {
        "$set": {"keys": dados.keys.model_dump(), "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"],
                 "atualizado_em": datetime.now(timezone.utc)},
        "$setOnInsert": marca_teste({"_id": str(uuid.uuid4())})}, upsert=True)
    return {"ok": True}


@router.delete("/inscricao")
async def sair(dados: Saida, usuario: dict = Depends(usuario_atual)):
    await get_db().push_inscricoes.delete_one({"endpoint": dados.endpoint, "funcionario_id": usuario["_id"]})
    return {"ok": True}


async def avisar_administradores(titulo: str, texto: str, link: str = "/") -> int:
    """Manda push para os aparelhos inscritos dos administradores ativos. Devolve quantos receberam."""
    if not webpush.configurado():
        return 0
    db = get_db()
    admins = [f["_id"] async for f in db.funcionarios.find({"perfil_id": PERFIL_ADMIN, "ativo": {"$ne": False}}, {"_id": 1})]
    enviados = 0
    async for i in db.push_inscricoes.find({"funcionario_id": {"$in": admins}}):
        try:
            status = await webpush.enviar(i, {"titulo": titulo, "texto": texto, "link": link})
        except Exception as e:  # rede fora do ar não pode derrubar a rotina
            log.warning("push falhou: %s", e)
            continue
        if status in (404, 410):
            await db.push_inscricoes.delete_one({"_id": i["_id"]})
        elif status < 300:
            enviados += 1
    return enviados
