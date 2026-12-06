"""Login por e-mail, criar minha conta, aprovação de acesso e esqueci a senha."""
from datetime import date


async def nova_conta(client, email="ana.teste@exemplo.com", nasc="1990-05-17", senha="x"):
    return await client.post("/api/auth/criar-conta", json={"nome": "Ana Teste", "email": email,
                                                            "data_nascimento": nasc, "senha": senha})


async def test_admin_cadastra_por_email_e_entra_pelo_email(client, admin, db):
    r = await client.post("/api/funcionarios", headers=admin, json={
        "nome": "Bia Teste", "email": " Bia.Teste@Exemplo.com ", "data_nascimento": "1985-02-03", "senha": "1",
        "perfil_id": "operador_mercadinho"})
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "bia.teste@exemplo.com" and r.json()["data_nascimento"] == "1985-02-03"
    r = await client.post("/api/auth/login", json={"login": "BIA.TESTE@exemplo.com", "senha": "1"})
    assert r.status_code == 200 and r.json()["usuario"]["email"] == "bia.teste@exemplo.com"
    r = await client.post("/api/funcionarios", headers=admin, json={
        "nome": "Outra", "email": "bia.teste@exemplo.com", "senha": "1", "perfil_id": "operador_mercadinho"})
    assert r.status_code == 409
    r = await client.post("/api/funcionarios", headers=admin, json={"nome": "X", "email": "sem-arroba", "senha": "1", "perfil_id": "operador_mercadinho"})
    assert r.status_code == 422


async def test_usuario_antigo_ainda_entra_e_ganha_email(client, admin, criar_funcionario):
    f, _ = await criar_funcionario("operador_mercadinho", login="velho.teste")
    assert (await client.post("/api/auth/login", json={"login": "velho.teste", "senha": "senha123"})).status_code == 200
    r = await client.put(f"/api/funcionarios/{f['id']}", headers=admin, json={"email": "velho@exemplo.com", "data_nascimento": "1970-01-01"})
    assert r.status_code == 200 and r.json()["email"] == "velho@exemplo.com"
    assert (await client.post("/api/auth/login", json={"login": "velho@exemplo.com", "senha": "senha123"})).status_code == 200


async def test_criar_minha_conta_fica_aguardando_aprovacao(client, admin, db):
    r = await nova_conta(client)
    assert r.status_code == 201 and "aprovação" in r.json()["mensagem"]
    f = await db.funcionarios.find_one({"email": "ana.teste@exemplo.com"})
    assert f["acesso"] == "pendente" and f["ativo"] is False and f["perfil_id"] is None and f["is_test"] is True
    r = await client.post("/api/auth/login", json={"login": "ana.teste@exemplo.com", "senha": "x"})
    assert r.status_code == 403 and "aguardando" in r.json()["detail"]
    assert (await nova_conta(client)).status_code == 409  # e-mail já usado
    assert (await nova_conta(client, email="b@exemplo.com", nasc="2999-01-01")).status_code == 422
    assert (await nova_conta(client, email="c@exemplo.com", senha="")).status_code == 422
    assert await db.auditoria.find_one({"acao": "conta_criada"})


async def test_aprovar_com_perfil_e_recusar(client, admin, criar_funcionario, db):
    await nova_conta(client)
    await nova_conta(client, email="caio.teste@exemplo.com")
    pend = (await client.get("/api/funcionarios/pendentes", headers=admin)).json()
    assert [p["email"] for p in pend] == ["ana.teste@exemplo.com", "caio.teste@exemplo.com"]
    assert "senha_hash" not in pend[0]
    r = await client.post(f"/api/funcionarios/{pend[0]['id']}/aprovar", headers=admin, json={"perfil_id": "operador_mercadinho"})
    assert r.status_code == 200 and r.json()["acesso"] == "aprovado" and r.json()["perfil_id"] == "operador_mercadinho"
    r = await client.post("/api/auth/login", json={"login": "ana.teste@exemplo.com", "senha": "x"})
    assert r.status_code == 200 and r.json()["usuario"]["perfil_nome"] == "Operador de mercadinho"
    r = await client.post(f"/api/funcionarios/{pend[1]['id']}/recusar", headers=admin)
    assert r.json()["acesso"] == "recusado"
    r = await client.post("/api/auth/login", json={"login": "caio.teste@exemplo.com", "senha": "x"})
    assert r.status_code == 403 and "não foi aprovado" in r.json()["detail"]
    assert (await client.get("/api/funcionarios/pendentes", headers=admin)).json() == []
    assert await db.auditoria.find_one({"acao": "acesso_aprovado"}) and await db.auditoria.find_one({"acao": "acesso_recusado"})
    # só quem tem a permissão vê a tela
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/funcionarios/pendentes", headers=h)).status_code == 403
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["acessos"]})
    assert (await client.get("/api/funcionarios/pendentes", headers=h)).status_code == 200


async def test_esqueci_a_senha(client, db):
    await nova_conta(client, email="marcone.teste@gmail.com", nasc="1980-12-25", senha="antiga")
    await db.funcionarios.update_one({"email": "marcone.teste@gmail.com"}, {"$set": {"acesso": "aprovado", "ativo": True,
                                                                                    "perfil_id": "operador_mercadinho"}})
    r = await client.post("/api/auth/esqueci-senha", json={"email": "Marcone.Teste@gmail.com"})
    assert r.status_code == 200 and r.json()["email_protegido"] == "ma***********@g****.com"
    assert "antiga" not in r.text and "senha" not in r.json()
    assert (await client.post("/api/auth/esqueci-senha", json={"email": "ninguem@x.com"})).status_code == 404
    r = await client.post("/api/auth/redefinir-senha", json={"email": "marcone.teste@gmail.com", "confirmacao_email": "marcone.teste@gmail.com", "data_nascimento": "1980-12-24",
                                                             "nova_senha": "nova"})
    assert r.status_code == 422 and "data de nascimento não confere" in r.json()["detail"]
    r = await client.post("/api/auth/redefinir-senha", json={"email": "marcone.teste@gmail.com", "confirmacao_email": "outro@gmail.com",
                                                             "data_nascimento": "1980-12-25", "nova_senha": "n"})
    assert r.status_code == 422 and "e-mail digitado não confere" in r.json()["detail"]
    r = await client.post("/api/auth/redefinir-senha", json={"email": "marcone.teste@gmail.com", "confirmacao_email": "Marcone.Teste@gmail.com ",
                                                             "data_nascimento": "1980-12-25", "nova_senha": "n"})
    assert r.status_code == 200
    assert (await client.post("/api/auth/login", json={"login": "marcone.teste@gmail.com", "senha": "antiga"})).status_code == 401
    assert (await client.post("/api/auth/login", json={"login": "marcone.teste@gmail.com", "senha": "n"})).status_code == 200
    assert await db.auditoria.find_one({"acao": "senha_redefinida"})


async def test_redefinir_bloqueia_depois_de_5_erros(client, db):
    await nova_conta(client, nasc="1990-05-17")
    for _ in range(5):
        r = await client.post("/api/auth/redefinir-senha", json={"email": "ana.teste@exemplo.com", "confirmacao_email": "ana.teste@exemplo.com", "data_nascimento": "2000-01-01",
                                                                 "nova_senha": "z"})
        assert r.status_code == 422
    r = await client.post("/api/auth/redefinir-senha", json={"email": "ana.teste@exemplo.com", "confirmacao_email": "ana.teste@exemplo.com", "data_nascimento": "1990-05-17",
                                                             "nova_senha": "z"})
    assert r.status_code == 429


async def test_sem_data_de_nascimento_manda_falar_com_o_admin(client, criar_funcionario, admin):
    f, _ = await criar_funcionario("operador_mercadinho")
    await client.put(f"/api/funcionarios/{f['id']}", headers=admin, json={"email": "semdata@exemplo.com"})
    r = await client.post("/api/auth/esqueci-senha", json={"email": "semdata@exemplo.com"})
    assert r.json()["tem_data_nascimento"] is False
    r = await client.post("/api/auth/redefinir-senha", json={"email": "semdata@exemplo.com", "confirmacao_email": "semdata@exemplo.com", "data_nascimento": "1990-01-01",
                                                             "nova_senha": "z"})
    assert r.status_code == 422 and "administrador" in r.json()["detail"]


def test_mascara():
    from app.routers.auth import mascara_email
    assert mascara_email("ab@x.com.br") == "ab*@x*.com.br"
    assert date  # noqa
