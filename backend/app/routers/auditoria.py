from fastapi import APIRouter, Depends, Query

from ..db import get_db
from ..security import exige
from ..util import saida

router = APIRouter(prefix="/auditoria", tags=["auditoria"])


@router.get("")
async def listar(acao: str | None = None, funcionario_id: str | None = None,
                 pagina: int = Query(1, ge=1), por_pagina: int = Query(50, ge=1, le=200),
                 _: dict = Depends(exige("auditoria"))):
    filtro: dict = {}
    if acao:
        filtro["acao"] = acao
    if funcionario_id:
        filtro["funcionario_id"] = funcionario_id
    db = get_db()
    total = await db.auditoria.count_documents(filtro)
    cur = db.auditoria.find(filtro).sort("data", -1).skip((pagina - 1) * por_pagina).limit(por_pagina)
    return {"total": total, "itens": [saida(a) async for a in cur]}
