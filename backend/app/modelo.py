"""Modelo da prevenção de perdas (27/12/2026): "novo" (Câmeras, Pessoas e cobrança, Resultados) ou "anterior".

É o ponto de restauração pedido pelo Marcone: os dois modelos usam os mesmos dados. Trocar em Parâmetros muda o menu,
as telas e quem pode o quê, sem apagar nem converter nada.
"""
from .db import get_db

NOVO, ANTERIOR = "novo", "anterior"
MODELOS = (NOVO, ANTERIOR)


async def modelo_prevencao() -> str:
    doc = await get_db().parametros.find_one({"_id": "geral"}, {"modelo_prevencao": 1})
    return (doc or {}).get("modelo_prevencao") or NOVO
