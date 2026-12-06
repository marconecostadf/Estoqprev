from .conftest import ADMIN


async def test_login_ok_retorna_token_e_permissoes(client):
    r = await client.post("/api/auth/login", json={"login": ADMIN["login"], "senha": ADMIN["senha"]})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["token"]
    assert corpo["usuario"]["perfil_id"] == "administrador"
    assert set(corpo["usuario"]["permissoes"]) >= {"funcionarios", "perfis", "mercadinhos", "parametros", "auditoria"}


async def test_login_nao_diferencia_maiusculas_no_usuario(client):
    r = await client.post("/api/auth/login", json={"login": "  ADMIN.Teste ", "senha": ADMIN["senha"]})
    assert r.status_code == 200


async def test_login_senha_errada(client):
    r = await client.post("/api/auth/login", json={"login": ADMIN["login"], "senha": "errada"})
    assert r.status_code == 401
    assert r.json()["detail"] == "E-mail ou senha incorretos."


async def test_login_usuario_inexistente(client):
    r = await client.post("/api/auth/login", json={"login": "ninguem", "senha": "x"})
    assert r.status_code == 401


async def test_sem_token_e_token_invalido(client):
    assert (await client.get("/api/auth/eu")).status_code == 401
    r = await client.get("/api/auth/eu", headers={"Authorization": "Bearer abc"})
    assert r.status_code == 401


async def test_funcionario_inativo_nao_entra(client, admin, criar_funcionario):
    func, _ = await criar_funcionario("operador_mercadinho", login="comprador.inativo")
    r = await client.put(f"/api/funcionarios/{func['id']}", headers=admin, json={"ativo": False})
    assert r.status_code == 200
    r = await client.post("/api/auth/login", json={"login": "comprador.inativo", "senha": "senha123"})
    assert r.status_code == 403
    assert "inativo" in r.json()["detail"]


async def test_token_de_funcionario_inativado_deixa_de_valer(client, admin, criar_funcionario):
    func, token = await criar_funcionario("operador_mercadinho", login="comprador.x")
    assert (await client.get("/api/auth/eu", headers=token)).status_code == 200
    await client.put(f"/api/funcionarios/{func['id']}", headers=admin, json={"ativo": False})
    assert (await client.get("/api/auth/eu", headers=token)).status_code == 401


async def test_login_grava_auditoria(client, db):
    await client.post("/api/auth/login", json={"login": ADMIN["login"], "senha": ADMIN["senha"]})
    await client.post("/api/auth/login", json={"login": ADMIN["login"], "senha": "errada"})
    acoes = [a["acao"] async for a in db.auditoria.find({})]
    assert "login" in acoes and "login_falhou" in acoes
    ok = await db.auditoria.find_one({"acao": "login"})
    assert ok["funcionario_nome"] == "Admin Teste" and ok["data"] is not None
