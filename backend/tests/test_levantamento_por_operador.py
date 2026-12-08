"""08/12/2026: cada operador abre o seu levantamento de quebras; aparece em andamento para todos; só o dono mexe."""
from .test_acertos import base, novo  # noqa: F401


async def dif(client, h, aid, difs):
    return await client.put(f"/api/acertos/{aid}/itens", headers=h,
                            json={"itens": [{"produto_codigo": c, "diferenca": d} for c, d in difs.items()]})


async def test_cada_operador_abre_o_seu(client, admin, base, criar_funcionario, db):  # noqa: F811
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["acerto_estoque"]}})
    _, op1 = await criar_funcionario("operador_mercadinho", login="op.um", nome="TESTE Ana Maria Souza")
    _, op2 = await criar_funcionario("operador_mercadinho", login="op.dois", nome="TESTE Bruno Lima")

    a1 = (await novo(client, op1))["acerto"]
    assert a1["meu"] is True and a1["situacao"] == "aberto"
    # o mesmo operador não abre dois no mesmo local
    r = await client.post("/api/acertos", headers=op1)
    assert r.status_code == 409 and "Você já tem" in r.json()["detail"]
    # outro operador abre o dele no mesmo local
    a2 = (await novo(client, op2))["acerto"]
    assert a2["id"] != a1["id"] and a2["numero"] == a1["numero"] + 1

    # aparece em andamento para todos, com quem abriu; "aberto" do local é o de quem pede
    lst = (await client.get("/api/acertos", headers=op1)).json()
    assert [(a["numero"], a["criado_por_nome"], a["meu"]) for a in lst["em_andamento"]] == [
        (a1["numero"], "TESTE Ana Maria Souza", True), (a2["numero"], "TESTE Bruno Lima", False)]
    assert lst["em_andamento"][0]["local_nome"] == "Estoque central"
    assert lst["locais"][0]["aberto"]["id"] == a1["id"]
    assert (await client.get("/api/acertos", headers=op2)).json()["locais"][0]["aberto"]["id"] == a2["id"]
    assert (await client.get("/api/acertos", headers=admin)).json()["locais"][0]["aberto"] is None

    # o outro só vê: não salva, não conclui, não cancela
    assert (await client.get(f"/api/acertos/{a1['id']}", headers=op2)).json()["acerto"]["meu"] is False
    assert (await dif(client, op2, a1["id"], {"1001": -1})).status_code == 403
    assert (await client.post(f"/api/acertos/{a1['id']}/fechar", headers=op2)).status_code == 403
    assert (await client.post(f"/api/acertos/{a1['id']}/cancelar", headers=op2)).status_code == 403

    # produto já lançado no levantamento do outro não pode ser lançado de novo
    assert (await dif(client, op1, a1["id"], {"1001": -2})).status_code == 200
    r = await dif(client, op2, a2["id"], {"1001": -1, "2001": -1})
    assert r.status_code == 409 and "TESTE Ana Maria Souza" in r.json()["detail"]
    assert await db.acerto_itens.count_documents({"acerto_id": a2["id"]}) == 0  # nada foi salvo
    res = (await client.get(f"/api/acertos/{a2['id']}", headers=op2)).json()
    coca = next(p for p in res["produtos"] if p["produto_codigo"] == "1001")
    assert coca["em_outro"] == {"numero": a1["numero"], "criado_por_nome": "TESTE Ana Maria Souza"}
    assert (await dif(client, op2, a2["id"], {"2001": -1})).status_code == 200

    # cada um conclui o seu; o saldo do central soma as duas quebras
    assert (await client.post(f"/api/acertos/{a1['id']}/fechar", headers=op1)).status_code == 200
    assert (await client.post(f"/api/acertos/{a2['id']}/fechar", headers=op2)).status_code == 200
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 18
    assert (await db.lotes_central.find_one({"_id": "lote-2001"}))["quantidade"] == 3
    assert (await client.get("/api/acertos", headers=op1)).json()["em_andamento"] == []


async def test_admin_cancela_o_esquecido(client, admin, base, criar_funcionario, db):  # noqa: F811
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["acerto_estoque"]}})
    _, op1 = await criar_funcionario("operador_mercadinho", login="op.um")
    a1 = (await novo(client, op1))["acerto"]
    assert (await client.post(f"/api/acertos/{a1['id']}/cancelar", headers=admin)).status_code == 200
    assert (await db.acertos.find_one({"_id": a1["id"]}))["situacao"] == "cancelado"
