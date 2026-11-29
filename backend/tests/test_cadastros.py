async def test_criar_funcionario_marca_is_test_e_nao_expoe_senha(client, admin, db):
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "Maria", "login": "Maria.Silva", "senha": "senha123", "perfil_id": "comprador"})
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["login"] == "maria.silva"
    assert "senha_hash" not in corpo and "senha" not in corpo
    doc = await db.funcionarios.find_one({"_id": corpo["id"]})
    assert doc["is_test"] is True
    assert doc["senha_hash"] != "senha123"


async def test_login_duplicado(client, admin, criar_funcionario):
    await criar_funcionario("comprador", login="joao")
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "Outro", "login": "JOAO", "senha": "senha123", "perfil_id": "comprador"})
    assert r.status_code == 409


async def test_senha_curta_e_perfil_inexistente(client, admin):
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "A", "login": "aaa", "senha": "123", "perfil_id": "comprador"})
    assert r.status_code == 422
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "A", "login": "aaa", "senha": "senha123", "perfil_id": "gerente"})
    assert r.status_code == 422


async def test_trocar_senha_de_funcionario(client, admin, criar_funcionario):
    func, _ = await criar_funcionario("comprador", login="ana")
    r = await client.put(f"/api/funcionarios/{func['id']}", headers=admin, json={"senha": "nova-senha"})
    assert r.status_code == 200
    assert (await client.post("/api/auth/login", json={"login": "ana", "senha": "senha123"})).status_code == 401
    assert (await client.post("/api/auth/login", json={"login": "ana", "senha": "nova-senha"})).status_code == 200


async def test_nao_pode_ficar_sem_administrador_ativo(client, admin):
    eu = (await client.get("/api/auth/eu", headers=admin)).json()
    r = await client.put(f"/api/funcionarios/{eu['id']}", headers=admin, json={"ativo": False})
    assert r.status_code == 422


async def test_nao_pode_inativar_ultimo_admin_por_outro_admin(client, admin, criar_funcionario):
    eu = (await client.get("/api/auth/eu", headers=admin)).json()
    _, token2 = await criar_funcionario("administrador", login="admin2")
    r = await client.put(f"/api/funcionarios/{eu['id']}", headers=token2, json={"ativo": False})
    assert r.status_code == 200  # ainda resta o admin2
    func2 = (await client.get("/api/auth/eu", headers=token2)).json()
    r = await client.put(f"/api/funcionarios/{func2['id']}", headers=token2, json={"perfil_id": "comprador"})
    assert r.status_code == 422


async def test_cadastro_de_mercadinhos_com_prioritario(client, admin, db):
    ids = []
    for i, nome in enumerate(["Condomínio A", "Condomínio B", "Condomínio C", "Condomínio D"]):
        r = await client.post("/api/mercadinhos", headers=admin, json={"nome": nome, "prioritario": i == 0})
        assert r.status_code == 201
        ids.append(r.json()["id"])
    lista = (await client.get("/api/mercadinhos", headers=admin)).json()
    assert len(lista) == 4
    assert [m["nome"] for m in lista if m["prioritario"]] == ["Condomínio A"]
    r = await client.put(f"/api/mercadinhos/{ids[1]}", headers=admin, json={"prioritario": True})
    assert r.json()["prioritario"] is True
    assert await db.mercadinhos.count_documents({"is_test": True}) == 4
    a = await db.auditoria.find_one({"acao": "mercadinho_alterado"})
    assert a["detalhes"] == {"antes": {"prioritario": False}, "depois": {"prioritario": True}}


async def test_mercadinho_nome_obrigatorio_e_unico(client, admin):
    assert (await client.post("/api/mercadinhos", headers=admin, json={"nome": "  "})).status_code == 422
    await client.post("/api/mercadinhos", headers=admin, json={"nome": "Alfa"})
    assert (await client.post("/api/mercadinhos", headers=admin, json={"nome": "Alfa"})).status_code == 409


async def test_auditoria_lista_quem_fez_e_quando(client, admin):
    await client.post("/api/mercadinhos", headers=admin, json={"nome": "Beta"})
    r = await client.get("/api/auditoria", headers=admin, params={"acao": "mercadinho_criado"})
    item = r.json()["itens"][0]
    assert item["funcionario_nome"] == "Admin Teste" and item["data"]
    assert r.json()["total"] == 1


async def test_todo_registro_de_teste_tem_is_test(client, admin, criar_funcionario, db):
    await criar_funcionario("comprador")
    await client.post("/api/mercadinhos", headers=admin, json={"nome": "Gama"})
    for col in ("funcionarios", "mercadinhos", "auditoria"):
        assert await db[col].count_documents({"is_test": {"$ne": True}}) == 0, col
