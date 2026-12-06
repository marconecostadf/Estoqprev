"""Ordem do menu: grupos e ordem iguais para todos; só quem tem a permissão ordem_menu altera."""

GRUPOS = [{"nome": "Compras", "caminhos": ["/compras", "/lista-compra"]},
          {"nome": "Perdas", "caminhos": ["/ocorrencias"]}]


async def test_comeca_vazio_e_todos_leem(client, admin, criar_funcionario):
    _, comprador = await criar_funcionario("operador_mercadinho")
    r = await client.get("/api/menu/ordem", headers=comprador)
    assert r.status_code == 200 and r.json() == {"grupos": []}


async def test_admin_salva_e_todos_veem_os_mesmos_grupos(client, admin, criar_funcionario, db):
    r = await client.put("/api/menu/ordem", headers=admin, json={"grupos": GRUPOS})
    assert r.status_code == 200 and r.json()["grupos"] == GRUPOS
    _, comprador = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/menu/ordem", headers=comprador)).json()["grupos"] == GRUPOS
    doc = await db.menu.find_one({"_id": "ordem"})
    assert doc["is_test"] is True
    assert await db.auditoria.find_one({"acao": "ordem_menu_alterada"})


async def test_grupo_vazio_e_nome_com_espacos(client, admin):
    r = await client.put("/api/menu/ordem", headers=admin, json={"grupos": [{"nome": "  Novo   grupo ", "caminhos": []}]})
    assert r.status_code == 200 and r.json()["grupos"] == [{"nome": "Novo grupo", "caminhos": []}]


async def test_sem_permissao_nao_altera(client, admin, criar_funcionario):
    _, comprador = await criar_funcionario("operador_mercadinho")
    assert (await client.put("/api/menu/ordem", headers=comprador, json={"grupos": GRUPOS})).status_code == 403
    assert (await client.delete("/api/menu/ordem", headers=comprador)).status_code == 403


async def test_perfil_com_permissao_altera(client, admin, criar_funcionario):
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["ordem_menu"]})
    _, comprador = await criar_funcionario("operador_mercadinho")
    assert (await client.put("/api/menu/ordem", headers=comprador, json={"grupos": GRUPOS})).status_code == 200


async def test_validacoes(client, admin):
    async def erro(grupos):
        r = await client.put("/api/menu/ordem", headers=admin, json={"grupos": grupos})
        assert r.status_code == 422, r.text
        return r.json()["detail"]
    assert "dois grupos" in await erro([{"nome": "A", "caminhos": ["/compras"]}, {"nome": "B", "caminhos": ["/compras"]}])
    assert "dois grupos" in await erro([{"nome": "A", "caminhos": ["/compras", "/compras"]}])
    assert "nome" in await erro([{"nome": "   ", "caminhos": []}])
    assert "Já existe" in await erro([{"nome": "Compras", "caminhos": []}, {"nome": "compras", "caminhos": []}])
    assert "inválido" in await erro([{"nome": "A", "caminhos": ["compras"]}])
    assert "pelo menos" in await erro([])
    assert "máximo" in await erro([{"nome": "x" * 41, "caminhos": []}])


async def test_voltar_ao_padrao(client, admin, db):
    await client.put("/api/menu/ordem", headers=admin, json={"grupos": GRUPOS})
    r = await client.delete("/api/menu/ordem", headers=admin)
    assert r.status_code == 200 and r.json() == {"grupos": []}
    assert (await client.get("/api/menu/ordem", headers=admin)).json() == {"grupos": []}
    assert await db.auditoria.find_one({"acao": "ordem_menu_padrao"})


async def test_permissao_aparece_no_catalogo(client, admin):
    r = await client.get("/api/perfis", headers=admin)
    assert "ordem_menu" in [c["chave"] for c in r.json()["catalogo"]]
