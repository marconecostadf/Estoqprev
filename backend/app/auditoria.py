import uuid
from datetime import datetime, timezone

from .db import get_db, marca_teste


async def registrar(acao: str, funcionario: dict | None, entidade: str | None = None,
                    entidade_id: str | None = None, detalhes: dict | None = None) -> None:
    doc = {
        "_id": str(uuid.uuid4()),
        "acao": acao,
        "entidade": entidade,
        "entidade_id": entidade_id,
        "funcionario_id": funcionario.get("_id") if funcionario else None,
        "funcionario_nome": funcionario.get("nome") if funcionario else None,
        "data": datetime.now(timezone.utc),
        "detalhes": detalhes or {},
    }
    await get_db().auditoria.insert_one(marca_teste(doc))
