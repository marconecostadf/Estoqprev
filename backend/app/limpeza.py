"""Limpeza dos dados de teste: apaga só o que tem is_test: true.

Nunca mexe em parâmetros, perfis, mapeamentos de colunas nem em registro sem a marca.
Fotos e vídeos (GridFS "midias") de teste são apagados junto com os pedaços (chunks).
"""
from motor.motor_asyncio import AsyncIOMotorDatabase

PROTEGIDAS = {"parametros", "perfis", "mapeamentos", "mapeamentos_colunas"}
MIDIAS_ARQUIVOS, MIDIAS_PEDACOS = "midias.files", "midias.chunks"
MARCA = {"is_test": True}


async def _colecoes(db: AsyncIOMotorDatabase) -> list[str]:
    nomes = await db.list_collection_names()
    return sorted(n for n in nomes if n not in PROTEGIDAS and not n.startswith("system.")
                  and n not in (MIDIAS_ARQUIVOS, MIDIAS_PEDACOS))


async def _ids_midias_teste(db: AsyncIOMotorDatabase) -> list:
    return [d["_id"] async for d in db[MIDIAS_ARQUIVOS].find({"metadata.is_test": True}, {"_id": 1})]


async def contar(db: AsyncIOMotorDatabase) -> dict[str, dict[str, int]]:
    """{colecao: {"teste": n, "reais": m}} para cada coleção que tem algo a apagar ou dados reais."""
    res: dict[str, dict[str, int]] = {}
    for nome in await _colecoes(db):
        teste = await db[nome].count_documents(MARCA)
        total = await db[nome].count_documents({})
        res[nome] = {"teste": teste, "reais": total - teste}
    ids = await _ids_midias_teste(db)
    for nome, filtro in ((MIDIAS_ARQUIVOS, {"_id": {"$in": ids}}), (MIDIAS_PEDACOS, {"files_id": {"$in": ids}})):
        teste = await db[nome].count_documents(filtro) if ids else 0
        res[nome] = {"teste": teste, "reais": await db[nome].count_documents({}) - teste}
    return res


async def apagar(db: AsyncIOMotorDatabase) -> dict[str, int]:
    """Apaga os registros de teste e devolve {colecao: apagados}."""
    apagados: dict[str, int] = {}
    ids = await _ids_midias_teste(db)
    if ids:
        apagados[MIDIAS_PEDACOS] = (await db[MIDIAS_PEDACOS].delete_many({"files_id": {"$in": ids}})).deleted_count
        apagados[MIDIAS_ARQUIVOS] = (await db[MIDIAS_ARQUIVOS].delete_many({"_id": {"$in": ids}})).deleted_count
    for nome in await _colecoes(db):
        n = (await db[nome].delete_many(MARCA)).deleted_count
        if n:
            apagados[nome] = n
    return apagados
