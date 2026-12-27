from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from .config import settings

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def conectar(mongo_url: str | None = None, db_name: str | None = None) -> AsyncIOMotorDatabase:
    global _client, _db
    _client = AsyncIOMotorClient(mongo_url or settings.mongo_url, tz_aware=True)
    _db = _client[db_name or settings.db_name]
    await _db.funcionarios.create_index("login", unique=True)
    await _db.funcionarios.create_index("email", unique=True, partialFilterExpression={"email": {"$type": "string"}})
    await _db.auditoria.create_index([("data", -1)])
    await _db.produtos.create_index("codigo", unique=True)
    await _db.estoque_mercadinho.create_index([("mercadinho_id", 1), ("produto_codigo", 1)], unique=True)
    await _db.lotes_central.create_index([("produto_codigo", 1), ("validade", 1)])
    await _db.movimentacoes_central.create_index([("data", -1)])
    await _db.separacoes.create_index([("situacao", 1), ("mercadinho_id", 1), ("produto_codigo", 1)])
    await _db.itens_compra.create_index([("geracao_id", 1)])
    # Histórico de compras finalizadas fica só 90 dias: o MongoDB apaga sozinho depois disso (08/12/2026)
    await _db.compras_finalizadas.create_index([("finalizada_em", 1)], expireAfterSeconds=90 * 24 * 3600)
    await _db.importacoes.create_index([("mercadinho_id", 1), ("data", -1)])
    await _db.precos_mercadinho.create_index([("mercadinho_id", 1), ("produto_codigo", 1)])
    await _db.produtos_mercadinho.create_index([("mercadinho_id", 1), ("validade", 1)])
    await _db.conferencias.create_index([("local", 1), ("mercadinho_id", 1), ("situacao", 1)])
    await _db.conferencia_itens.create_index([("conferencia_id", 1), ("produto_codigo", 1)], unique=True)
    await _db.conferencia_itens.create_index([("finalizada_em", -1)])
    await _db.trocas.create_index([("conferencia_id", 1)])
    await _db.acertos.create_index([("situacao", 1)])
    await _db.acertos.create_index([("local", 1), ("mercadinho_id", 1), ("situacao", 1)])
    await _db.acerto_itens.create_index([("acerto_id", 1), ("produto_codigo", 1)], unique=True)
    await _db.pessoas.create_index([("mercadinho_id", 1), ("criado_em", -1)])
    await _db.pessoas.create_index("numero", unique=True, partialFilterExpression={"numero": {"$type": "int"}})
    await _db.rostos.create_index([("mercadinho_id", 1)])
    await _db.rostos.create_index([("pessoa_id", 1)])
    await _db.ocorrencias.create_index("numero", unique=True, partialFilterExpression={"numero": {"$type": "int"}})
    await _db.ocorrencias.create_index([("mercadinho_id", 1), ("data_hora", -1)])
    await _db.ocorrencias.create_index([("pessoa_id", 1)])
    await _db.envios_sindico.create_index([("situacao", 1), ("data", -1)])
    await _db.envios_sindico.create_index([("pessoa_id", 1)])
    await _db.contatos_cobranca.create_index([("pessoa_id", 1), ("data", -1)])
    await _db.contatos_cobranca.create_index([("orcamento_ids", 1)])
    await _db.orcamentos.create_index([("pessoa_id", 1), ("situacao", 1)])
    await _db.orcamentos.create_index([("situacao", 1), ("mercadinho_id", 1)])
    await _db.orcamentos.create_index("pix.grupo_id", sparse=True)
    await _db.cobrancas.create_index("asaas_id")
    await _db.cobrancas.create_index([("orcamento_id", 1)])
    await _db.pagamentos.create_index([("orcamento_id", 1)])
    await _db.pagamentos.create_index([("data", -1)])
    await _db.produtos_mercadinho.create_index([("mercadinho_id", 1), ("produto_codigo", 1)], unique=True)
    await _db.produtos_central.create_index("produto_codigo", unique=True)
    await _db.rodadas_central.create_index([("situacao", 1)])
    await _db.pesquisa_dias.create_index([("mercadinho_id", 1), ("dia", 1)], unique=True)
    await _db.pesquisa_dias.create_index("aberto_por", unique=True, partialFilterExpression={"aberto_por": {"$type": "string"}})
    await _db.pesquisa_dias.create_index([("dia", -1)])
    await _db.ocorrencias.create_index([("pesquisa_id", 1)])
    return _db


async def desconectar() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("Banco de dados não conectado")
    return _db


def marca_teste(doc: dict) -> dict:
    """Todo registro criado passa por aqui: recebe is_test conforme MODO_TESTE."""
    doc["is_test"] = bool(settings.modo_teste)
    return doc
