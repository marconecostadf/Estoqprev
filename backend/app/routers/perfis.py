from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..db import get_db
from ..permissoes import PERFIL_ADMIN, PERMISSOES
from ..security import exige, usuario_atual
from ..util import saida

router = APIRouter(prefix="/perfis", tags=["perfis"])


class PerfilEdicao(BaseModel):
    permissoes: list[str]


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
    return {"perfis": perfis, "catalogo": [{"chave": k, "nome": v} for k, v in PERMISSOES.items()]}


@router.put("/{perfil_id}")
async def editar(perfil_id: str, dados: PerfilEdicao, usuario: dict = Depends(exige("perfis"))):
    db = get_db()
    perfil = await db.perfis.find_one({"_id": perfil_id})
    if not perfil:
        raise HTTPException(404, "Perfil não encontrado.")
    if perfil_id == PERFIL_ADMIN:
        raise HTTPException(422, "O perfil Administrador tem sempre todas as permissões e não pode ser alterado.")
    invalidas = [p for p in dados.permissoes if p not in PERMISSOES]
    if invalidas:
        raise HTTPException(422, f"Permissões desconhecidas: {', '.join(invalidas)}")
    novas = sorted(set(dados.permissoes))
    await db.perfis.update_one({"_id": perfil_id}, {"$set": {"permissoes": novas}})
    await registrar("perfil_alterado", usuario, "perfil", perfil_id,
                    {"antes": perfil.get("permissoes", []), "depois": novas})
    return saida(await db.perfis.find_one({"_id": perfil_id}))
