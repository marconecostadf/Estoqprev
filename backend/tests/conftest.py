import os

import httpx
import pytest

from app import db as dbmod
from app.config import settings
from app.main import criar_app
from app.seed import garantir_dados_iniciais

DB_TESTE = os.getenv("DB_NAME_TESTE", "estoqprev_pytest")
ADMIN = {"login": "admin.teste", "senha": "senha-admin-123"}


@pytest.fixture
async def db():
    settings.jwt_secret = "chave-somente-para-testes-automatizados-0123456789"
    settings.modo_teste = True  # tudo criado nos testes recebe is_test: true
    settings.admin_login, settings.admin_senha, settings.admin_nome = ADMIN["login"], ADMIN["senha"], "Admin Teste"
    banco = await dbmod.conectar(settings.mongo_url, DB_TESTE)
    await banco.client.drop_database(DB_TESTE)
    banco = await dbmod.conectar(settings.mongo_url, DB_TESTE)
    await garantir_dados_iniciais()
    yield banco
    await banco.client.drop_database(DB_TESTE)
    await dbmod.desconectar()


@pytest.fixture
async def client(db):
    app = criar_app(com_lifespan=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://teste") as c:
        yield c


async def entrar(client, login, senha):
    r = await client.post("/api/auth/login", json={"login": login, "senha": senha})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
async def admin(client):
    return await entrar(client, ADMIN["login"], ADMIN["senha"])


@pytest.fixture
async def criar_funcionario(client, admin):
    async def _criar(perfil_id, login=None, senha="senha123", nome=None):
        login = login or f"func.{perfil_id}"
        r = await client.post("/api/funcionarios", headers=admin,
                              json={"nome": nome or f"Teste {perfil_id}", "login": login, "senha": senha, "perfil_id": perfil_id})
        assert r.status_code == 201, r.text
        return r.json(), await entrar(client, login, senha)
    return _criar
