"""Tela Estoque central › Estoque crítico: crítico e ideal de cada produto, com a sugestão dos mercadinhos."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..auditoria import registrar
from ..db import get_db
from ..niveis_central import necessidade_central, saldos_disponiveis, sugestoes
from ..security import exige

router = APIRouter(prefix="/central/niveis", tags=["estoque crítico do central"])
pode = exige("estoque_central")


class Niveis(BaseModel):
    estoque_critico: int = Field(ge=0)
    estoque_ideal: int = Field(ge=0)

    @model_validator(mode="after")
    def _ideal_maior(self):
        if self.estoque_critico > 0 and self.estoque_ideal <= self.estoque_critico:
            raise ValueError("O estoque ideal precisa ser maior que o estoque crítico.")
        return self


@router.get("")
async def listar(_: dict = Depends(pode)):
    db = get_db()
    sug = await sugestoes(db)
    saldos = await saldos_disponiveis(db)
    abaixo = {n["produto_codigo"] for n in await necessidade_central(db)}
    itens = []
    async for p in db.produtos_central.find({"ativo": {"$ne": False}}).sort("nome", 1):
        c = p["produto_codigo"]
        s = sug.get(c, {})
        itens.append({"produto_codigo": c, "nome": p.get("nome"), "categoria": p.get("categoria"), "saldo": saldos.get(c, 0),
                      "estoque_critico": p.get("estoque_critico") or 0, "estoque_ideal": p.get("estoque_ideal") or 0,
                      "sugestao_critico": s.get("minimo_critico", 0),
                      "sugestao_ideal": s.get("capacidade_mola") or s.get("nivel_par", 0),
                      "mercadinhos": s.get("mercadinhos", 0), "abaixo": c in abaixo})
    return itens


@router.get("/necessidade")
async def necessidade(_: dict = Depends(pode)):
    return await necessidade_central(get_db())


@router.put("/{codigo}")
async def salvar(codigo: str, dados: Niveis, usuario: dict = Depends(pode)):
    db = get_db()
    r = await db.produtos_central.update_one({"produto_codigo": codigo, "ativo": {"$ne": False}}, {"$set": {
        **dados.model_dump(), "niveis_atualizados_em": datetime.now(timezone.utc), "niveis_atualizados_por": usuario["nome"]}})
    if r.matched_count == 0:
        raise HTTPException(404, "Produto não está no estoque central.")
    await registrar("niveis_central_alterados", usuario, "produto_central", codigo, dados.model_dump())
    return {"ok": True, **dados.model_dump()}
