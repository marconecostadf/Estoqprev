async def test_criar_funcionario_marca_is_test_e_nao_expoe_senha(client, admin, db):
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "Maria", "login": "Maria.Silva", "senha": "senha123", "perfil_id": "operador_mercadinho"})
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["login"] == "maria.silva"
    assert "senha_hash" not in corpo and "senha" not in corpo
    doc = await db.funcionarios.find_one({"_id": corpo["id"]})
    assert doc["is_test"] is True
    assert doc["senha_hash"] != "senha123"


async def test_login_duplicado(client, admin, criar_funcionario):
    await criar_funcionario("operador_mercadinho", login="joao")
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "Outro", "login": "JOAO", "senha": "senha123", "perfil_id": "operador_mercadinho"})
    assert r.status_code == 409


async def test_senha_de_qualquer_tamanho_mas_nao_vazia_e_perfil_inexistente(client, admin):
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "A", "login": "aaa", "senha": "", "perfil_id": "operador_mercadinho"})
    assert r.status_code == 422
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "A", "email": "a@teste.com", "senha": "1", "perfil_id": "operador_mercadinho"})
    assert r.status_code == 201
    r = await client.post("/api/funcionarios", headers=admin,
                          json={"nome": "A", "login": "aaa", "senha": "senha123", "perfil_id": "gerente"})
    assert r.status_code == 422


async def test_trocar_senha_de_funcionario(client, admin, criar_funcionario):
    func, _ = await criar_funcionario("operador_mercadinho", login="ana")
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
    r = await client.put(f"/api/funcionarios/{func2['id']}", headers=token2, json={"perfil_id": "operador_mercadinho"})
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
    assert a["detalhes"] == {"antes": {"prioritario": False}, "depois": {"prioritario": True},
                             "prioritario_desmarcado_em": ["Condomínio A"]}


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
    await criar_funcionario("operador_mercadinho")
    await client.post("/api/mercadinhos", headers=admin, json={"nome": "Gama"})
    for col in ("funcionarios", "mercadinhos", "auditoria"):
        assert await db[col].count_documents({"is_test": {"$ne": True}}) == 0, col


async def test_so_um_mercadinho_prioritario(client, admin, db):
    a = (await client.post("/api/mercadinhos", headers=admin, json={"nome": "A", "prioritario": True})).json()
    b = (await client.post("/api/mercadinhos", headers=admin, json={"nome": "B"})).json()
    c = (await client.post("/api/mercadinhos", headers=admin, json={"nome": "C", "prioritario": True})).json()
    lista = (await client.get("/api/mercadinhos", headers=admin)).json()
    assert [m["nome"] for m in lista if m["prioritario"]] == ["C"]
    await client.put(f"/api/mercadinhos/{b['id']}", headers=admin, json={"prioritario": True})
    lista = (await client.get("/api/mercadinhos", headers=admin)).json()
    assert [m["nome"] for m in lista if m["prioritario"]] == ["B"]
    aud = await db.auditoria.find_one({"acao": "mercadinho_alterado", "entidade_id": b["id"]})
    assert aud["detalhes"]["prioritario_desmarcado_em"] == ["C"]
    assert a["id"]


async def test_desmarcar_prioritario_deixa_nenhum(client, admin):
    a = (await client.post("/api/mercadinhos", headers=admin, json={"nome": "A", "prioritario": True})).json()
    await client.put(f"/api/mercadinhos/{a['id']}", headers=admin, json={"prioritario": False})
    lista = (await client.get("/api/mercadinhos", headers=admin)).json()
    assert not any(m["prioritario"] for m in lista)


async def test_funcionario_troca_a_propria_senha(client, criar_funcionario, db):
    _, token = await criar_funcionario("operador_mercadinho", login="op1")
    r = await client.post("/api/auth/trocar-senha", headers=token, json={"senha_atual": "errada", "nova_senha": "nova123"})
    assert r.status_code == 422 and "atual" in r.json()["detail"]
    r = await client.post("/api/auth/trocar-senha", headers=token, json={"senha_atual": "senha123", "nova_senha": ""})
    assert r.status_code == 422
    r = await client.post("/api/auth/trocar-senha", headers=token, json={"senha_atual": "senha123", "nova_senha": "nova123"})
    assert r.status_code == 200
    assert (await client.post("/api/auth/login", json={"login": "op1", "senha": "senha123"})).status_code == 401
    assert (await client.post("/api/auth/login", json={"login": "op1", "senha": "nova123"})).status_code == 200
    assert await db.auditoria.find_one({"acao": "senha_trocada"})


async def test_trocar_senha_exige_login(client):
    r = await client.post("/api/auth/trocar-senha", json={"senha_atual": "a", "nova_senha": "bbbbbb"})
    assert r.status_code == 401
