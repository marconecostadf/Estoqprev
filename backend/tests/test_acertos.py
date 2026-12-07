"""Levantamento de quebras do estoque central (antes Acerto de estoque): abas Todos/Menor/Maior, salva vários de uma vez,
saldo muda só ao concluir."""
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
    return await salvar_varios(client, h, aid, {codigo: q})


async def salvar_varios(client, h, aid, quantidades):
    r = await client.put(f"/api/acertos/{aid}/itens", headers=h,
                         json={"itens": [{"produto_codigo": c, "quantidade": q} for c, q in quantidades.items()]})
    assert r.status_code == 200, r.text
    return r.json()


def abas(res):
    return {p["produto_codigo"]: (p["aba"], p["quantidade"], p["saldo"]) for p in res["produtos"]}


async def test_abas_salvar_varios_e_saldo_so_muda_ao_concluir(client, admin, base, db):
    res = await novo(client, admin)
    aid = res["acerto"]["id"]
    assert abas(res) == {"1001": ("todos", 20, 20), "2001": ("todos", 4, 4), "2002": ("todos", 0, 0)}
    assert res["ultima_contagem"] is None and res["resumo"]["todos"] == 3

    # ao sair da tela, salva tudo de uma vez
    res = await salvar_varios(client, admin, aid, {"1001": 17, "2001": 6, "2002": 5})
    assert abas(res) == {"1001": ("menor", 17, 20), "2001": ("maior", 6, 4), "2002": ("maior", 5, 0)}
    assert res["resumo"] == {"salvos": 3, "todos": 0, "menor": 1, "maior": 2, "para_menos": 3, "para_mais": 7,
                             "achado_ocorrencia": 0}
    coca = next(p for p in res["produtos"] if p["produto_codigo"] == "1001")
    assert coca["diferenca"] == -3 and coca["conferido_por_nome"] == "Admin Teste" and coca["salvo"] is True
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 20  # nada mudou ainda
    assert await db.movimentacoes_central.count_documents({}) == 0

    # voltar ao saldo leva de volta para "Todos os produtos"; corrigir muda a diferença
    res = await salvar_varios(client, admin, aid, {"2001": 4, "1001": 18})
    assert abas(res)["2001"] == ("todos", 4, 4) and abas(res)["1001"] == ("menor", 18, 20)
    res = (await client.delete(f"/api/acertos/{aid}/itens/2002", headers=admin)).json()
    assert abas(res)["2002"] == ("todos", 0, 0)
    await salvar(client, admin, aid, "2002", 5)

    r = await client.post(f"/api/acertos/{aid}/fechar", headers=admin)
    assert r.status_code == 200, r.text
    a = r.json()["acerto"]
    assert a["situacao"] == "fechado" and a["ajustes"] == 2 and a["unidades_para_mais"] == 5 and a["unidades_para_menos"] == 2
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 18
    assert (await db.lotes_central.find_one({"_id": "lote-2001"}))["quantidade"] == 4
    natural = await db.lotes_central.find_one({"produto_codigo": "2002"})
    assert natural["quantidade"] == 5 and natural["custo_unitario"] == 1.8 and natural["is_test"] is True
    saida_ = await db.movimentacoes_central.find_one({"tipo": "acerto_saida"})
    assert saida_["quantidade"] == 2 and saida_["motivo"] == f"Levantamento de quebras nº {a['numero']}" and saida_["acerto_id"] == aid
    hist = (await client.get("/api/central/historico", headers=admin)).json()
    assert hist["tipos"]["acerto_saida"] == "Levantamento: para menos"
    # concluído: só os salvos, não aceita mudanças e vira a "última contagem" do próximo
    r = await client.put(f"/api/acertos/{aid}/itens", headers=admin, json={"itens": [{"produto_codigo": "1001", "quantidade": 1}]})
    assert r.status_code == 409
    lista = (await client.get("/api/acertos", headers=admin)).json()
    central = lista["locais"][0]
    assert central["nome"] == "Estoque central" and central["ultima_contagem"] == lista["fechados"][0]["fechado_em"]
    prox = await novo(client, admin)
    assert prox["ultima_contagem"] == central["ultima_contagem"] and prox["acerto"]["numero"] == a["numero"] + 1
    assert await db.conferencia_itens.count_documents({}) == 0
    acoes = {x["acao"] async for x in db.auditoria.find({})}
    assert {"acerto_aberto", "acerto_fechado"} <= acoes


async def test_salvar_varios_valida_tudo_antes(client, admin, base, db):
    """Um código errado no meio não grava nenhum dos outros."""
    aid = (await novo(client, admin))["acerto"]["id"]
    r = await client.put(f"/api/acertos/{aid}/itens", headers=admin,
                         json={"itens": [{"produto_codigo": "1001", "quantidade": 3}, {"produto_codigo": "9999", "quantidade": 1}]})
    assert r.status_code == 422 and "9999" in r.json()["detail"]
    assert await db.acerto_itens.count_documents({}) == 0
    assert (await client.put(f"/api/acertos/{aid}/itens", headers=admin, json={"itens": []})).status_code == 422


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
    assert (await client.get("/api/acertos", headers=admin)).json()["locais"][0]["aberto"]["id"] == aid
    assert (await client.post(f"/api/acertos/{aid}/fechar", headers=admin)).status_code == 422  # nada salvo
    achados = (await client.get(f"/api/acertos/{aid}/buscar?busca=Água", headers=admin)).json()
    assert [p["produto_codigo"] for p in achados] == ["3001"] and achados[0]["saldo"] == 0
    res = await salvar(client, admin, aid, "3001", 2)
    assert abas(res)["3001"] == ("maior", 2, 0)
    assert (await client.put(f"/api/acertos/{aid}/itens", headers=admin,
                             json={"itens": [{"produto_codigo": "1001", "quantidade": -1}]})).status_code == 422
    assert (await client.post(f"/api/acertos/{aid}/cancelar", headers=admin)).status_code == 200
    assert await db.lotes_central.count_documents({"produto_codigo": "3001"}) == 0
    assert (await client.get("/api/acertos", headers=admin)).json()["locais"][0]["aberto"] is None
    await novo(client, admin)  # depois de cancelar pode abrir outro

    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/acertos", headers=h)).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["acerto_estoque"]}})
    assert (await client.get("/api/acertos", headers=h)).status_code == 200


async def dif(client, h, aid, difs, esperado=200):
    r = await client.put(f"/api/acertos/{aid}/itens", headers=h,
                         json={"itens": [{"produto_codigo": c, "diferenca": d} for c, d in difs.items()]})
    assert r.status_code == esperado, r.text
    return r.json()


async def test_quebra_digitada_com_menos_e_mais(client, admin, base, db):
    """04/12/2026: o campo vem vazio; digita a quebra e marca − (Menor) ou + (Maior). Ex.: estoque 20, achou 17 -> 3 e −."""
    aid = (await novo(client, admin))["acerto"]["id"]
    res = await dif(client, admin, aid, {"1001": -3, "2001": 2})
    assert abas(res)["1001"] == ("menor", 17, 20) and abas(res)["2001"] == ("maior", 6, 4)
    # quebra maior que o estoque é barrada, sem gravar nada
    r = await dif(client, admin, aid, {"1001": -1, "2001": -5}, esperado=422)
    assert r["detail"] == "TESTE Pipoca Bacon: a quebra (5) é maior que o estoque (4)."
    assert abas((await client.get(f"/api/acertos/{aid}", headers=admin)).json())["1001"] == ("menor", 17, 20)
    # 0 desfaz: volta para Todos os produtos
    res = await dif(client, admin, aid, {"2001": 0})
    assert abas(res)["2001"] == ("todos", 4, 4) and res["resumo"]["salvos"] == 1
    assert (await client.put(f"/api/acertos/{aid}/itens", headers=admin, json={"itens": [{"produto_codigo": "1001"}]})).status_code == 422
    r = await client.post(f"/api/acertos/{aid}/fechar", headers=admin)
    assert r.json()["acerto"]["unidades_para_menos"] == 3
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 17


async def test_quebra_no_central_baixa_pelo_que_vence_primeiro_comecando_pelos_vencidos(client, admin, db):
    """07/12/2026: com vários lotes (um por validade) a quebra (−) sai do vencido, depois do que vence antes."""
    from datetime import timedelta
    from app.routers.central import hoje
    d = lambda n: (hoje() + timedelta(days=n)).isoformat()  # noqa: E731
    await db.produtos.insert_one({"_id": "pf", "codigo": "7001", "nome": "TESTE Fefo", "preco_venda": 5.0, "is_test": True})
    await db.lotes_central.insert_many([
        {"_id": "f1", "produto_codigo": "7001", "produto_nome": "TESTE Fefo", "numero": 1, "validade": d(50), "quantidade": 5, "custo_unitario": 3.0, "is_test": True},
        {"_id": "f2", "produto_codigo": "7001", "produto_nome": "TESTE Fefo", "numero": 2, "validade": d(-3), "quantidade": 2, "custo_unitario": 3.0, "is_test": True},
        {"_id": "f3", "produto_codigo": "7001", "produto_nome": "TESTE Fefo", "numero": 3, "validade": d(5), "quantidade": 2, "custo_unitario": 3.0, "is_test": True}])
    from app.routers.central import sair_por_validade
    usuario = await db.funcionarios.find_one({})
    baixado = await sair_por_validade({"_id": usuario["_id"], "nome": usuario["nome"]}, "7001", 5, "acerto_saida", None, "Levantamento de quebras")
    assert baixado == 5
    assert {l["_id"]: l["quantidade"] async for l in db.lotes_central.find({"produto_codigo": "7001"})} == {"f1": 4, "f2": 0, "f3": 0}
    assert await sair_por_validade({"_id": usuario["_id"], "nome": usuario["nome"]}, "7001", 99, "acerto_saida", None, "x") == 4
