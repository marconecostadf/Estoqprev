"""Grupos e ordem dos links do menu: uma arrumação só, igual para todos os usuários.

Guarda os grupos (nome + caminhos das telas, ex.: "/compras") na ordem escolhida.
Sem nada salvo, o app usa os grupos padrão. Telas que não estiverem em nenhum
grupo (telas novas) aparecem no grupo "Outros", no fim.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..security import exige, usuario_atual

router = APIRouter(prefix="/menu", tags=["menu"])
pode = exige("ordem_menu")

ID_DOC = "ordem"
MAX_GRUPOS = 20
MAX_LINKS = 100
MAX_NOME = 40


class Grupo(BaseModel):
    nome: str
    caminhos: list[str] = []


class OrdemMenu(BaseModel):
    grupos: list[Grupo]


async def ler_grupos() -> list[dict]:
    doc = await get_db().menu.find_one({"_id": ID_DOC})
    return [{"nome": g["nome"], "caminhos": list(g.get("caminhos", []))} for g in doc.get("grupos", [])] if doc else []


def validar(dados: OrdemMenu) -> list[dict]:
    if not dados.grupos:
        raise HTTPException(422, "Crie pelo menos um grupo.")
    if len(dados.grupos) > MAX_GRUPOS:
        raise HTTPException(422, f"No máximo {MAX_GRUPOS} grupos.")
    grupos, nomes, vistos = [], set(), set()
    for g in dados.grupos:
        nome = " ".join(g.nome.split())
        if not nome:
            raise HTTPException(422, "Todo grupo precisa de um nome.")
        if len(nome) > MAX_NOME:
            raise HTTPException(422, f"O nome do grupo deve ter no máximo {MAX_NOME} letras.")
        if nome.lower() in nomes:
            raise HTTPException(422, f"Já existe um grupo com o nome \"{nome}\".")
        nomes.add(nome.lower())
        caminhos = [c.strip() for c in g.caminhos]
        for c in caminhos:
            if not c.startswith("/") or len(c) > 100:
                raise HTTPException(422, "Link inválido na lista.")
            if c in vistos:
                raise HTTPException(422, "Um link não pode ficar em dois grupos.")
            vistos.add(c)
        grupos.append({"nome": nome, "caminhos": caminhos})
    if len(vistos) > MAX_LINKS:
        raise HTTPException(422, "Lista de links grande demais.")
    return grupos


@router.get("/ordem")
async def obter(_: dict = Depends(usuario_atual)):
    """Qualquer usuário logado lê a arrumação, para montar o próprio menu. Lista vazia = grupos padrão."""
    return {"grupos": await ler_grupos()}


@router.put("/ordem")
async def salvar(dados: OrdemMenu, usuario: dict = Depends(pode)):
    grupos = validar(dados)
    antes = await ler_grupos()
    doc = marca_teste({"_id": ID_DOC, "grupos": grupos, "alterado_em": datetime.now(timezone.utc),
                       "alterado_por": usuario.get("nome")})
    await get_db().menu.replace_one({"_id": ID_DOC}, doc, upsert=True)
    await registrar("ordem_menu_alterada", usuario, "menu", ID_DOC, {"antes": antes, "depois": grupos})
    return {"grupos": grupos}


@router.delete("/ordem")
async def voltar_padrao(usuario: dict = Depends(pode)):
    antes = await ler_grupos()
    await get_db().menu.delete_one({"_id": ID_DOC})
    await registrar("ordem_menu_padrao", usuario, "menu", ID_DOC, {"antes": antes})
    return {"grupos": []}
