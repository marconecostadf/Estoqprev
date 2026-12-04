"""Validade dos produtos nos mercadinhos: base única (04/12/2026).

A data e a quantidade com aquela data ficam no registro de cada produto da lista do mercadinho
(coleção produtos_mercadinho, campos validade e quantidade_validade), gravadas pelo quadro "Datas de validade"
de Importar planograma. Validade e transferências, painel, conferência, acerto e lista de compra leem daqui.
"""
from .db import get_db


def _registro(d: dict) -> dict:
    return {"_id": d["_id"], "mercadinho_id": d["mercadinho_id"], "produto_codigo": d["produto_codigo"],
            "nome": d.get("nome"), "categoria": d.get("categoria"), "validade": d.get("validade"),
            "quantidade": d.get("quantidade_validade") or 0}


async def registros_validade(mercadinho_id=None, produto_codigo: str | None = None, so_com_quantidade: bool = False):
    """Produtos ativos das listas dos mercadinhos que têm validade. mercadinho_id pode ser um id ou uma lista."""
    filtro: dict = {"ativo": True, "validade": {"$nin": [None, ""]}}
    if isinstance(mercadinho_id, (list, tuple, set)):
        filtro["mercadinho_id"] = {"$in": list(mercadinho_id)}
    elif mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if produto_codigo:
        filtro["produto_codigo"] = produto_codigo
    if so_com_quantidade:
        filtro["quantidade_validade"] = {"$gt": 0}
    async for d in get_db().produtos_mercadinho.find(filtro):
        yield _registro(d)


async def registro_por_id(registro_id: str) -> dict | None:
    d = await get_db().produtos_mercadinho.find_one({"_id": registro_id, "ativo": True, "validade": {"$nin": [None, ""]}})
    return _registro(d) if d else None


async def baixar_quantidade(registro_id: str, quantidade: int, agora) -> bool:
    """Desconta a quantidade com validade (transferência). Falso se não houver o suficiente."""
    r = await get_db().produtos_mercadinho.update_one(
        {"_id": registro_id, "quantidade_validade": {"$gte": quantidade}},
        {"$inc": {"quantidade_validade": -quantidade}, "$set": {"validade_em": agora}})
    return r.modified_count > 0
