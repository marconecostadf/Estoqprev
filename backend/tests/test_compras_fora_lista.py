"""Comprar no mercado (13/12/2026): botão Fora da lista e Finalizar compra de outro operador (só administrador)."""
from .test_compras import duas_pessoas, lista  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401

URL = "/api/compras/fora-da-lista"


def corpo(destinos, quantidade=10, valor=7.5):
    return {"produto_codigo": "1001", "quantidade": quantidade, "valor_unitario": valor, "destinos": destinos}


async def test_um_destino_recebe_tudo(client, admin, cenario, db):  # noqa: F811
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "A"}]))
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["situacao"] == "comprado" and item["fora_da_lista"] and item["quantidade_comprada"] == 10
    assert item["comprado_por_nome"] == "Admin Teste" and item["custo_real_unitario"] == 7.5
    entregas = [e async for e in db.separacoes.find({"item_compra_id": item["id"]})]
    assert [(e["mercadinho_id"], e["quantidade"], e["situacao"]) for e in entregas] == [("A", 10, "enviada")]
    assert await db.recebimentos_central.count_documents({"item_compra_id": item["id"]}) == 0
    # aparece na lista do Comprar no mercado, em Comprados
    assert [(i["produto_codigo"], i["situacao"]) for i in await lista(client, admin)] == [("1001", "comprado")]


async def test_varios_destinos_com_central(client, admin, cenario, db):  # noqa: F811
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "P", "quantidade": 4}, {"destino": "B", "quantidade": 2},
                                                          {"destino": "central", "quantidade": 4}]))
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["excedente_central"] == 4
    entregas = sorted([(e["mercadinho_id"], e["quantidade"]) async for e in db.separacoes.find({"item_compra_id": item["id"]})])
    assert entregas == [("B", 2), ("P", 4)]
    rec = await db.recebimentos_central.find_one({"item_compra_id": item["id"]})
    assert rec["quantidade"] == 4 and rec["situacao"] == "pendente" and rec["origem"] == "compra_fora_lista"
    r = await client.get("/api/recebimento-central", headers=admin)
    assert r.status_code == 200 and r.json()[0]["origem_nome"] == "Compra fora da lista"


async def test_soma_dos_destinos_criticada(client, admin, cenario, db):  # noqa: F811
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "P", "quantidade": 8}, {"destino": "A", "quantidade": 3}]))
    assert r.status_code == 422 and "não pode ser maior" in r.json()["detail"]
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "P", "quantidade": 5}, {"destino": "A", "quantidade": 3}]))
    assert r.status_code == 422 and "Faltam 2 un" in r.json()["detail"]
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "P", "quantidade": 5}, {"destino": "A"}]))
    assert r.status_code == 422 and "quantidade de cada um" in r.json()["detail"]
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "P", "quantidade": 5}, {"destino": "P", "quantidade": 5}]))
    assert r.status_code == 422 and "duas vezes" in r.json()["detail"]
    r = await client.post(URL, headers=admin, json=corpo([]))
    assert r.status_code == 422
    assert await db.itens_compra.count_documents({}) == 0 and await db.separacoes.count_documents({}) == 0


async def test_valor_acima_do_previsto_vai_para_acertar_preco(client, admin, cenario, db):  # noqa: F811
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "A"}], valor=99.0))
    assert r.status_code == 201
    assert await db.acertos_preco.count_documents({"item_compra_id": r.json()["id"]}) == 1


async def test_voltar_desfaz_e_tira_da_lista(client, admin, cenario, db):  # noqa: F811
    r = await client.post(URL, headers=admin, json=corpo([{"destino": "A", "quantidade": 6}, {"destino": "central", "quantidade": 4}], valor=99.0))
    item = r.json()
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["ativa"] is False
    assert await lista(client, admin) == []
    assert await db.separacoes.count_documents({"item_compra_id": item["id"]}) == 0
    assert await db.recebimentos_central.count_documents({"item_compra_id": item["id"]}) == 0
    assert await db.acertos_preco.count_documents({"item_compra_id": item["id"]}) == 0


async def test_finalizar_leva_fora_da_lista_para_o_historico(client, admin, cenario):  # noqa: F811
    await client.post(URL, headers=admin, json=corpo([{"destino": "A", "quantidade": 6}, {"destino": "central", "quantidade": 4}]))
    r = await client.post("/api/compras/finalizar", headers=admin, json={})
    assert r.status_code == 201, r.text
    it = r.json()["itens"][0]
    assert it["fora_da_lista"] and it["estoque_central"] == 4 and it["entregas"][0]["quantidade"] == 6
    assert await lista(client, admin) == []


async def test_admin_finaliza_compra_de_outro_com_justificativa(client, admin, cenario, duas_pessoas, db):  # noqa: F811
    ana, bia = duas_pessoas
    await client.post(URL, headers=ana, json=corpo([{"destino": "A"}]))
    await client.post("/api/compras/abastecimento", headers=ana, json={"produto_codigo": "1001", "quantidade": 3, "valor_unitario": 8.0})
    # só o administrador vê e finaliza
    assert (await client.get("/api/compras/compras-abertas", headers=bia)).status_code == 403
    aberta = (await client.get("/api/compras/compras-abertas", headers=admin)).json()
    assert [(a["operador_nome"], a["comprados"], a["abastecimentos"]) for a in aberta] == [("Ana Teste", 1, 1)]
    oid = aberta[0]["operador_id"]
    r = await client.post("/api/compras/finalizar-outro", headers=bia, json={"operador_id": oid, "justificativa": "esqueceu de finalizar"})
    assert r.status_code == 403
    r = await client.post("/api/compras/finalizar-outro", headers=admin, json={"operador_id": oid, "justificativa": "   "})
    assert r.status_code == 422 and "justificativa" in r.json()["detail"]
    r = await client.post("/api/compras/finalizar-outro", headers=admin, json={"operador_id": oid, "justificativa": "Ana esqueceu de finalizar"})
    assert r.status_code == 201, r.text
    fim = r.json()
    assert fim["operador_nome"] == "Ana Teste" and fim["finalizada_por_nome"] == "Admin Teste"
    assert fim["justificativa"] == "Ana esqueceu de finalizar" and len(fim["itens"]) == 1 and len(fim["abastecimentos"]) == 1
    assert await lista(client, admin) == []
    assert (await client.get("/api/compras/compras-abertas", headers=admin)).json() == []
    hist = (await client.get("/api/compras/historico", headers=admin)).json()
    assert hist[0]["justificativa"] == "Ana esqueceu de finalizar"
    assert await db.auditoria.count_documents({"acao": "compra_finalizada_por_outro"}) == 1
    # de novo: já não tem compra em aberto
    r = await client.post("/api/compras/finalizar-outro", headers=admin, json={"operador_id": oid, "justificativa": "de novo aqui"})
    assert r.status_code == 422


async def test_admin_nao_usa_finalizar_outro_para_si(client, admin, cenario):  # noqa: F811
    await client.post(URL, headers=admin, json=corpo([{"destino": "A"}]))
    assert (await client.get("/api/compras/compras-abertas", headers=admin)).json() == []
    me = (await client.get("/api/auth/eu", headers=admin)).json()
    r = await client.post("/api/compras/finalizar-outro", headers=admin, json={"operador_id": me["id"], "justificativa": "teste meu"})
    assert r.status_code == 422
