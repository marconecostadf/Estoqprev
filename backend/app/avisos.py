"""Avisos automáticos (05/12/2026): toda segunda-feira, a partir das 7h (fuso do app), avisa os administradores
da necessidade de abastecer o estoque central (cartão no Início e push) e coloca os produtos na lista de compra
atual como "Direto para o estoque central". Um aviso por semana; sem nada abaixo do crítico, não avisa.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .calculos import custo_de_compra
from .config import settings
from .db import get_db, marca_teste
from .niveis_central import necessidade_central

log = logging.getLogger(__name__)
HORA = 7


async def itens_central_na_lista(db, necessidade: list[dict], geracao_id: str | None, agora) -> int:
    """Põe na lista ativa o que o central precisa e ainda não está nela (item direto para o central)."""
    if not necessidade:
        return 0
    ja = {i["produto_codigo"] async for i in db.itens_compra.find(
        {"ativa": True, "destino": "central", "situacao": {"$ne": "comprado"}}, {"produto_codigo": 1})}
    from .routers.parametros import ler_parametros
    percentual = (await ler_parametros())["percentual_custo"]
    novos = []
    for n in necessidade:
        if n["produto_codigo"] in ja:
            continue
        prod = await db.produtos.find_one({"codigo": n["produto_codigo"]}) or {}
        novos.append(marca_teste({
            "_id": str(uuid.uuid4()), "geracao_id": geracao_id, "ativa": True, "situacao": "a_comprar", "destino": "central",
            "origem": "estoque_critico", "produto_codigo": n["produto_codigo"], "produto_nome": n["produto_nome"],
            "codigo_barras": prod.get("codigo_barras") or n["produto_codigo"], "categoria": n.get("categoria") or prod.get("categoria"),
            "preco_compra": custo_de_compra(prod.get("preco_compra"), prod.get("preco_venda"), percentual)[0],
            "preco_venda": prod.get("preco_venda"),
            "quantidade": n["comprar"], "destinos": [], "criado_em": agora}))
    if novos:
        await db.itens_compra.insert_many(novos)
    return len(novos)


async def aviso_semanal(agora: datetime | None = None) -> dict | None:
    """Roda o aviso da semana se for segunda depois das 7h e ainda não rodou. Devolve o aviso criado."""
    from .routers.push import avisar_administradores  # evita import circular
    db = get_db()
    agora = agora or datetime.now(timezone.utc)
    local = agora.astimezone(ZoneInfo(settings.fuso))
    if local.weekday() != 0 or local.hour < HORA:
        return None
    ano, semana, _ = local.isocalendar()
    chave = f"abastecer_central:{ano}-S{semana:02d}"
    if await db.avisos.find_one({"_id": chave}):
        return None
    nec = await necessidade_central(db)
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    na_lista = await itens_central_na_lista(db, nec, g["_id"] if g else None, agora)
    unidades = sum(n["comprar"] for n in nec)
    aviso = marca_teste({
        "_id": chave, "tipo": "abastecer_central", "criado_em": agora, "produtos": len(nec), "unidades": unidades,
        "itens": nec, "colocados_na_lista": na_lista,
        "titulo": "Abastecer o estoque central",
        "texto": f"{len(nec)} produto(s) no estoque crítico ou abaixo: comprar {unidades} un até o estoque ideal."
        if nec else "Nenhum produto do estoque central está no estoque crítico.",
    })
    aviso["push_enviados"] = await avisar_administradores(aviso["titulo"], aviso["texto"], "/compras") if nec else 0
    await db.avisos.insert_one(aviso)
    return aviso


async def rotina_avisos() -> None:
    while True:
        try:
            await aviso_semanal()
        except Exception as e:
            log.warning("aviso semanal falhou: %s", e)
        await asyncio.sleep(30 * 60)
