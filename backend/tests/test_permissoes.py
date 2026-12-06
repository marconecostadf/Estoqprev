import pytest

TELAS = {
    "funcionarios": ("GET", "/api/funcionarios"),
    "mercadinhos": ("GET", "/api/mercadinhos"),
    "parametros": ("GET", "/api/parametros"),
    "auditoria": ("GET", "/api/auditoria"),
}
PERFIS_NAO_ADMIN = ["operador_mercadinho"]


async def test_admin_acessa_todas_as_telas(client, admin):
    for metodo, url in TELAS.values():
        assert (await client.request(metodo, url, headers=admin)).status_code == 200, url


@pytest.mark.parametrize("perfil", PERFIS_NAO_ADMIN)
async def test_perfis_padrao_nao_acessam_telas_de_administracao(client, criar_funcionario, perfil):
    _, token = await criar_funcionario(perfil)
    for chave, (metodo, url) in TELAS.items():
        r = await client.request(metodo, url, headers=token)
        assert r.status_code == 403, f"{perfil} acessou {chave}"
        assert r.json()["detail"] == "Seu perfil não tem acesso a esta tela."
    assert (await client.get("/api/perfis", headers=token)).status_code == 403


async def test_permissao_concedida_libera_so_aquela_tela(client, admin, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    r = await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["mercadinhos"]})
    assert r.status_code == 200
    assert (await client.get("/api/mercadinhos", headers=token)).status_code == 200
    assert (await client.get("/api/parametros", headers=token)).status_code == 403
    assert (await client.get("/api/funcionarios", headers=token)).status_code == 403
    eu = (await client.get("/api/auth/eu", headers=token)).json()
    assert eu["permissoes"] == ["mercadinhos"]


async def test_permissao_retirada_bloqueia_na_hora(client, admin, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["parametros"]})
    assert (await client.get("/api/parametros", headers=token)).status_code == 200
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": []})
    assert (await client.get("/api/parametros", headers=token)).status_code == 403


async def test_nao_admin_nao_altera_permissoes_nem_cria_funcionario(client, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    r = await client.put("/api/perfis/operador_mercadinho", headers=token, json={"permissoes": ["perfis"]})
    assert r.status_code == 403
    r = await client.post("/api/funcionarios", headers=token,
                          json={"nome": "X", "login": "xxx", "senha": "senha123", "perfil_id": "administrador"})
    assert r.status_code == 403


async def test_perfil_administrador_nao_pode_ser_alterado(client, admin):
    r = await client.put("/api/perfis/administrador", headers=admin, json={"permissoes": []})
    assert r.status_code == 422


async def test_permissao_desconhecida_rejeitada(client, admin):
    r = await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["nao_existe"]})
    assert r.status_code == 422


async def test_alteracao_de_perfil_grava_auditoria(client, admin, db):
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["auditoria"]})
    a = await db.auditoria.find_one({"acao": "perfil_alterado"})
    assert a["entidade_id"] == "operador_mercadinho"
    assert a["detalhes"] == {"antes": {"permissoes": []}, "depois": {"permissoes": ["auditoria"]}}
    assert a["funcionario_nome"] == "Admin Teste"


async def test_admin_cria_perfil_novo_e_funcionario_usa(client, admin, criar_funcionario, db):
    r = await client.post("/api/perfis", headers=admin, json={"nome": "Conferente", "permissoes": ["mercadinhos"]})
    assert r.status_code == 201
    perfil = r.json()
    assert perfil["fixo"] is False
    assert (await db.perfis.find_one({"_id": perfil["id"]}))["is_test"] is True
    _, token = await criar_funcionario(perfil["id"], login="conf1")
    assert (await client.get("/api/mercadinhos", headers=token)).status_code == 200
    assert (await client.get("/api/parametros", headers=token)).status_code == 403
    nomes = [p["nome"] for p in (await client.get("/api/perfis", headers=admin)).json()["perfis"]]
    assert "Conferente" in nomes
    assert await db.auditoria.find_one({"acao": "perfil_criado"})


async def test_perfil_novo_nome_obrigatorio_e_unico(client, admin):
    assert (await client.post("/api/perfis", headers=admin, json={"nome": " "})).status_code == 422
    assert (await client.post("/api/perfis", headers=admin, json={"nome": "operador de MERCADINHO"})).status_code == 409
    assert (await client.post("/api/perfis", headers=admin, json={"nome": "X", "permissoes": ["nada"]})).status_code == 422


async def test_renomear_perfil(client, admin):
    p = (await client.post("/api/perfis", headers=admin, json={"nome": "Temp"})).json()
    r = await client.put(f"/api/perfis/{p['id']}", headers=admin, json={"nome": "Temporário"})
    assert r.status_code == 200 and r.json()["nome"] == "Temporário"


async def test_sem_permissao_nao_cria_perfil(client, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    assert (await client.post("/api/perfis", headers=token, json={"nome": "Hack"})).status_code == 403


async def test_perfis_comprador_e_operador_central_nao_existem(client, admin, db):
    """06/12/2026: os perfis Comprador e Operador do estoque central saíram. Quem estava neles vai para
    Operador de mercadinho ao iniciar o backend."""
    from app.seed import garantir_dados_iniciais
    ids = [p["id"] for p in (await client.get("/api/perfis", headers=admin)).json()["perfis"]]
    assert ids.count("administrador") == 1 and "operador_mercadinho" in ids
    assert "comprador" not in ids and "operador_central" not in ids
    # banco antigo, com os dois perfis e um funcionário em cada
    await db.perfis.insert_many([{"_id": "comprador", "nome": "Comprador", "permissoes": ["compras"], "fixo": False},
                                 {"_id": "operador_central", "nome": "Operador do estoque central", "permissoes": [], "fixo": False}])
    await db.funcionarios.insert_many([{"_id": "f-comp", "nome": "Comp", "login": "comp.teste", "perfil_id": "comprador", "is_test": True},
                                       {"_id": "f-cent", "nome": "Cent", "login": "cent.teste", "perfil_id": "operador_central", "is_test": True}])
    await garantir_dados_iniciais()
    assert await db.perfis.count_documents({"_id": {"$in": ["comprador", "operador_central"]}}) == 0
    assert {f["perfil_id"] async for f in db.funcionarios.find({"_id": {"$in": ["f-comp", "f-cent"]}})} == {"operador_mercadinho"}
