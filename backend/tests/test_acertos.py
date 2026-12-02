"""Acerto de estoque do estoque central (lista com A conferir / Conferido; saldo muda só ao fechar)."""
import pytest

from .test_lista_compra import dia


@pytest.fixture
async def base(db):
    """Central: Coca 20 a 6,00; Pipoca Bacon 4 a 2,50; Pipoca Natural no cadastro do central com saldo 0 (custo 1,80)."""
    await db.produtos.insert_many([
        {"_id": "p1", "codigo": "1001", "nome": "TESTE Coca", "is_test": True},
        {"_id": "p2", "codigo": "2001", "nome": "TESTE Pipoca Bacon", "is_test": True},
        {"_id": "p3", "codigo": "2002", "nome": "TESTE Pipoca Natural", "preco_compra": 1.8, "is_test": True},
        {"_id": "p4", "codigo": "3001", "nome": "TESTE Água", "is_test": True},
    ])
    await db.lotes_central.insert_many([
        {"_id": "lote-1001", "produto_codigo": "1001", "produto_nome": "TESTE Coca", "validade": dia(90),
         "quantidade": 20, "custo_unitario": 6.0, "is_test": True},
        {"_id": "lote-2001", "produto_codigo": "2001", "produto_nome": "TESTE Pipoca Bacon", "validade": dia(30),
         "quantidade": 4, "custo_unitario": 2.5, "is_test": True},
    ])
    await db.produtos_central.insert_one({"_id": "pc3", "produto_codigo": "2002", "nome": "TESTE Pipoca Natural",
                                          "ativo": True, "is_test": True})


async def novo(client, h):
    r = await client.post("/api/acertos", headers=h)
    assert r.status_code == 201, r.text
    return r.json()


async def salvar(client, h, aid, codigo, q):
    r = await client.put(f"/api/acertos/{aid}/itens", headers=h, json={"produto_codigo": codigo, "quantidade": q})
    assert r.status_code == 200, r.text
    return r.json()


async def test_lista_abas_e_saldo_so_muda_ao_fechar(client, admin, base, db):
    res = await novo(client, admin)
    aid = res["acerto"]["id"]
    assert {p["produto_codigo"]: p["saldo"] for p in res["a_conferir"]} == {"1001": 20, "2001": 4, "2002": 0}
    assert res["conferidos"] == []

    res = await salvar(client, admin, aid, "1001", 17)  # para menos
    assert [p["produto_codigo"] for p in res["a_conferir"]] == ["2001", "2002"]
    coca = res["conferidos"][0]
    assert coca["saldo_ao_salvar"] == 20 and coca["diferenca"] == -3 and coca["conferido_por_nome"] == "Admin Teste"
    await salvar(client, admin, aid, "2001", 6)  # para mais
    res = await salvar(client, admin, aid, "2002", 5)  # produto sem saldo
    assert res["a_conferir"] == [] and res["resumo"] == {"conferidos": 3, "a_conferir": 0, "para_mais": 7, "para_menos": 3}
    # nada mudou ainda
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 20
    assert await db.movimentacoes_central.count_documents({}) == 0

    # corrigir e voltar para "A conferir"
    res = await salvar(client, admin, aid, "1001", 18)
    assert next(i for i in res["conferidos"] if i["produto_codigo"] == "1001")["diferenca"] == -2
    res = (await client.delete(f"/api/acertos/{aid}/itens/2002", headers=admin)).json()
    assert [p["produto_codigo"] for p in res["a_conferir"]] == ["2002"]
    await salvar(client, admin, aid, "2002", 5)

    r = await client.post(f"/api/acertos/{aid}/fechar", headers=admin)
    assert r.status_code == 200, r.text
    a = r.json()["acerto"]
    assert a["situacao"] == "fechado" and a["ajustes"] == 3 and a["unidades_para_mais"] == 7 and a["unidades_para_menos"] == 2
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 18
    assert (await db.lotes_central.find_one({"_id": "lote-2001"}))["quantidade"] == 6
    natural = await db.lotes_central.find_one({"produto_codigo": "2002"})
    assert natural["quantidade"] == 5 and natural["custo_unitario"] == 1.8 and natural["is_test"] is True
    saida_ = await db.movimentacoes_central.find_one({"tipo": "acerto_saida"})
    assert saida_["quantidade"] == 2 and saida_["motivo"] == f"Acerto de estoque nº {a['numero']}" and saida_["acerto_id"] == aid
    assert await db.movimentacoes_central.count_documents({"tipo": "acerto_entrada"}) == 2
    hist = (await client.get("/api/central/historico", headers=admin)).json()
    assert hist["tipos"]["acerto_saida"] == "Acerto: para menos"
    # fechado não aceita mudanças e não entra na crítica de perdas
    r = await client.put(f"/api/acertos/{aid}/itens", headers=admin, json={"produto_codigo": "1001", "quantidade": 1})
    assert r.status_code == 409
    assert await db.conferencia_itens.count_documents({}) == 0
    acoes = {x["acao"] async for x in db.auditoria.find({})}
    assert {"acerto_aberto", "acerto_fechado"} <= acoes


async def test_diferenca_conta_do_saldo_ao_salvar(client, admin, base, db):
    """Um envio entre salvar e fechar não é apagado: aplica-se só a diferença."""
    aid = (await novo(client, admin))["acerto"]["id"]
    await salvar(client, admin, aid, "1001", 15)  # 20 -> 15: −5
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$inc": {"quantidade": -10}})  # saiu um envio de 10
    await client.post(f"/api/acertos/{aid}/fechar", headers=admin)
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 5


async def test_um_aberto_por_vez_buscar_cancelar_e_permissao(client, admin, base, criar_funcionario, db):
    aid = (await novo(client, admin))["acerto"]["id"]
    assert (await client.post("/api/acertos", headers=admin)).status_code == 409
    assert (await client.get("/api/acertos", headers=admin)).json()["aberto"]["id"] == aid
    assert (await client.post(f"/api/acertos/{aid}/fechar", headers=admin)).status_code == 422  # nada salvo
    achados = (await client.get(f"/api/acertos/{aid}/buscar?busca=Água", headers=admin)).json()
    assert [p["produto_codigo"] for p in achados] == ["3001"] and achados[0]["saldo"] == 0
    res = await salvar(client, admin, aid, "3001", 2)
    assert any(i["produto_codigo"] == "3001" for i in res["conferidos"])
    assert (await client.put(f"/api/acertos/{aid}/itens", headers=admin,
                             json={"produto_codigo": "9999", "quantidade": 1})).status_code == 422
    assert (await client.put(f"/api/acertos/{aid}/itens", headers=admin,
                             json={"produto_codigo": "1001", "quantidade": -1})).status_code == 422
    assert (await client.post(f"/api/acertos/{aid}/cancelar", headers=admin)).status_code == 200
    assert await db.lotes_central.count_documents({"produto_codigo": "3001"}) == 0
    assert (await client.get("/api/acertos", headers=admin)).json()["aberto"] is None
    await novo(client, admin)  # depois de cancelar pode abrir outro

    _, h = await criar_funcionario("operador_central")
    assert (await client.get("/api/acertos", headers=h)).status_code == 403
    await db.perfis.update_one({"_id": "operador_central"}, {"$set": {"permissoes": ["acerto_estoque"]}})
    assert (await client.get("/api/acertos", headers=h)).status_code == 200
