"""Fase 3 — conferência física, vínculo de troca e tela de crítica."""
import pytest

from .test_lista_compra import cenario, dia  # noqa: F401


@pytest.fixture
async def base(db, cenario):  # noqa: F811
    """Mercadinho P: Coca (picklist, atual 10, venda 10,00) e Pipoca Bacon (só no Produtos a vencer, 5 un, venda 5,00);
    Pipoca Natural na tabela de preços (venda 4,00) sem quantidade no sistema. Central: Coca com 20 a 6,00."""
    estoque, central = cenario
    await estoque("P", minimo=12, local=10, preco_venda=10.0)
    await db.produtos.insert_many([
        {"_id": "p2", "codigo": "2001", "nome": "TESTE Pipoca Bacon", "is_test": True},
        {"_id": "p3", "codigo": "2002", "nome": "TESTE Pipoca Natural", "is_test": True},
    ])
    await db.produtos_mercadinho.insert_one({"_id": "v1", "mercadinho_id": "P", "produto_codigo": "2001",
                                              "nome": "TESTE Pipoca Bacon", "ativo": True, "quantidade_validade": 5, "validade": dia(60), "is_test": True})
    await db.precos_mercadinho.insert_many([
        {"_id": "pr2", "mercadinho_id": "P", "produto_codigo": "2001", "preco_venda": 5.0, "is_test": True},
        {"_id": "pr3", "mercadinho_id": "P", "produto_codigo": "2002", "preco_venda": 4.0, "is_test": True},
    ])
    await central(20, custo=6.0)


async def abrir(client, h, local="mercadinho", mercadinho_id="P"):
    r = await client.post("/api/conferencias", headers=h, json={"local": local, "mercadinho_id": mercadinho_id})
    assert r.status_code == 201, r.text
    return r.json()["conferencia"]["id"]


async def contar(client, h, cid, codigo, q):
    r = await client.put(f"/api/conferencias/{cid}/itens", headers=h, json={"produto_codigo": codigo, "quantidade_contada": q})
    assert r.status_code == 200, r.text
    return r.json()


def item(res, codigo):
    return next(i for i in res["itens"] if i["produto_codigo"] == codigo)


async def test_contagem_cega_e_divergencia_para_mais_e_para_menos(client, admin, base, db):
    cid = await abrir(client, admin)
    prods = (await client.get(f"/api/conferencias/{cid}/produtos", headers=admin)).json()
    assert {p["produto_codigo"] for p in prods} == {"1001", "2001"}
    assert all("quantidade_sistema" not in p for p in prods)
    c = await contar(client, admin, cid, "1001", 7)
    assert "quantidade_sistema" not in c and "diferenca" not in c and c["contado_por_nome"] == "Admin Teste"
    await contar(client, admin, cid, "2001", 6)
    busca = (await client.get(f"/api/conferencias/{cid}/produtos?busca=natural", headers=admin)).json()
    assert [p["produto_codigo"] for p in busca] == ["2002"]
    await contar(client, admin, cid, "2002", 2)
    aberta = (await client.get(f"/api/conferencias/{cid}", headers=admin)).json()
    assert "diferenca" not in aberta["itens"][0] and "resumo" not in aberta

    res = (await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=admin)).json()
    coca, bacon, natural = item(res, "1001"), item(res, "2001"), item(res, "2002")
    assert (coca["quantidade_sistema"], coca["origem_sistema"], coca["diferenca"]) == (10, "picklist", -3)
    assert coca["custo_unitario"] == 6.0 and coca["valor_perda"] == 18.0  # 10,00 x 60%
    assert (bacon["quantidade_sistema"], bacon["origem_sistema"], bacon["diferenca"], bacon["motivo"]) == (5, "produtos_a_vencer", 1, "sobra")
    assert natural["quantidade_sistema"] is None and natural["diferenca"] is None
    assert res["resumo"]["unidades_falta"] == 3 and res["resumo"]["sem_sistema"] == 1 and res["resumo"]["faltas_sem_motivo"] == 1
    r = await contar_falha(client, admin, cid)
    assert r.status_code == 409  # não reconta depois de ver a diferença


async def contar_falha(client, h, cid):
    return await client.put(f"/api/conferencias/{cid}/itens", headers=h, json={"produto_codigo": "1001", "quantidade_contada": 9})


async def test_motivo_obrigatorio_e_atribuido_a_quem_contou(client, admin, base, criar_funcionario, db):
    func, h = await criar_funcionario("operador_mercadinho")
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["conferencia"]}})
    cid = await abrir(client, h)
    await contar(client, h, cid, "1001", 8)
    res = (await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=h)).json()
    r = await client.post(f"/api/conferencias/{cid}/finalizar", headers=h)
    assert r.status_code == 422 and "TESTE Coca" in r.json()["detail"]
    coca = item(res, "1001")
    r = await client.put(f"/api/conferencias/{cid}/itens/{coca['id']}/motivo", headers=h, json={"motivo": "quebra"})
    assert r.status_code == 200
    r = await client.post(f"/api/conferencias/{cid}/finalizar", headers=h)
    assert r.status_code == 200, r.text
    i = await db.conferencia_itens.find_one({"conferencia_id": cid})
    assert i["motivo"] == "quebra" and i["contado_por_id"] == func["id"] and i["is_test"] is True
    # mercadinho: só registra, não mexe no picklist nem no central
    assert (await db.estoque_mercadinho.find_one({"_id": "P-1001"}))["estoque_local"] == 10
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 20
    assert await db.auditoria.find_one({"acao": "conferencia_finalizada"})
    r = await client.get("/api/critica", headers=h)
    assert r.status_code == 403  # crítica é outra permissão


async def test_troca_tira_da_perda_e_mostra_diferenca_de_valor(client, admin, base, db):
    await db.estoque_mercadinho.insert_one({"_id": "P-2002", "mercadinho_id": "P", "produto_codigo": "2002", "nome": "TESTE Pipoca Natural",
                                            "estoque_local": 2, "ativo": True, "is_test": True})
    cid = await abrir(client, admin)
    await contar(client, admin, cid, "2001", 2)   # bacon: faltaram 3 (sistema 5)
    await contar(client, admin, cid, "2002", 4)   # natural: sobraram 2
    res = (await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=admin)).json()
    bacon, natural = item(res, "2001"), item(res, "2002")
    r = await client.post(f"/api/conferencias/{cid}/trocas", headers=admin, json={"falta_item_id": natural["id"], "sobra_item_id": bacon["id"]})
    assert r.status_code == 422
    r = await client.post(f"/api/conferencias/{cid}/trocas", headers=admin, json={"falta_item_id": bacon["id"], "sobra_item_id": natural["id"]})
    assert r.status_code == 201, r.text
    res = r.json()
    t = res["trocas"][0]
    assert t["quantidade"] == 2 and t["valor_falta"] == 6.0 and t["valor_sobra"] == 4.8 and t["diferenca_valor"] == -1.2
    assert item(res, "2001")["quantidade_perda"] == 1 and item(res, "2002")["quantidade_sobra"] == 0
    r = await client.post(f"/api/conferencias/{cid}/trocas", headers=admin, json={"falta_item_id": bacon["id"], "sobra_item_id": natural["id"]})
    assert r.status_code == 422  # a sobra já foi toda trocada
    await client.put(f"/api/conferencias/{cid}/itens/{bacon['id']}/motivo", headers=admin, json={"motivo": "furto"})
    assert (await client.post(f"/api/conferencias/{cid}/finalizar", headers=admin)).status_code == 200

    crit = (await client.get("/api/critica", headers=admin)).json()
    por = {(l["produto_codigo"], l["motivo"]): l for l in crit["linhas"]}
    assert por[("2001", "furto")]["quantidade"] == -1 and por[("2001", "furto")]["valor"] == -3.0
    assert por[("2001", "troca")]["quantidade"] == -2 and por[("2002", "troca")]["quantidade"] == 2
    assert crit["resumo"]["unidades_perdidas"] == 1 and crit["resumo"]["valor_perdido"] == 3.0
    assert crit["resumo"]["diferenca_trocas"] == -1.2 and crit["totais"]["troca"]["unidades"] == 4
    # desfazer a troca depois de finalizada: volta a ser perda
    res = (await client.delete(f"/api/conferencias/{cid}/trocas/{t['id']}", headers=admin)).json()
    assert item(res, "2001")["quantidade_perda"] == 3 and item(res, "2001")["motivo"] == "furto"
    assert item(res, "2002")["quantidade_sobra"] == 2


async def test_conferencia_do_central_ajusta_o_saldo(client, admin, base, db):
    await db.lotes_central.insert_one({"_id": "lote-2001", "produto_codigo": "2001", "produto_nome": "TESTE Pipoca Bacon",
                                       "validade": dia(30), "quantidade": 4, "custo_unitario": 2.5, "is_test": True})
    cid = await abrir(client, admin, local="central", mercadinho_id=None)
    prods = {p["produto_codigo"] for p in (await client.get(f"/api/conferencias/{cid}/produtos", headers=admin)).json()}
    assert prods == {"1001", "2001"}
    await contar(client, admin, cid, "1001", 17)
    await contar(client, admin, cid, "2001", 6)
    res = (await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=admin)).json()
    coca = item(res, "1001")
    assert coca["diferenca"] == -3 and coca["valor_perda"] == 18.0
    await client.put(f"/api/conferencias/{cid}/itens/{coca['id']}/motivo", headers=admin, json={"motivo": "perda"})
    r = await client.post(f"/api/conferencias/{cid}/finalizar", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["conferencia"]["ajustes_central"] == 2
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 17
    assert (await db.lotes_central.find_one({"_id": "lote-2001"}))["quantidade"] == 6
    saida_ = await db.movimentacoes_central.find_one({"tipo": "conferencia_saida"})
    assert saida_["quantidade"] == 3 and saida_["motivo"] == "Conferência física: Perda" and saida_["conferencia_id"] == cid
    entrada = await db.movimentacoes_central.find_one({"tipo": "conferencia_entrada"})
    assert entrada["quantidade"] == 2 and entrada["motivo"] == "Conferência física: Sobra"
    crit = (await client.get("/api/critica?local=central&motivo=perda", headers=admin)).json()
    assert [l["produto_codigo"] for l in crit["linhas"]] == ["1001"]


async def test_uma_conferencia_aberta_por_local_e_cancelar(client, admin, base, db):
    cid = await abrir(client, admin)
    r = await client.post("/api/conferencias", headers=admin, json={"local": "mercadinho", "mercadinho_id": "P"})
    assert r.status_code == 409
    await abrir(client, admin, mercadinho_id="A")  # outro mercadinho pode
    r = await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=admin)
    assert r.status_code == 422  # nada contado
    assert (await client.post(f"/api/conferencias/{cid}/cancelar", headers=admin)).status_code == 200
    await abrir(client, admin)
    r = await client.post("/api/conferencias", headers=admin, json={"local": "mercadinho"})
    assert r.status_code == 422


async def test_filtros_da_critica(client, admin, base, criar_funcionario, db):
    func, h = await criar_funcionario("operador_mercadinho")
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["conferencia", "critica_perdas"]}})
    cid = await abrir(client, h)
    await contar(client, h, cid, "1001", 9)
    await contar(client, admin, cid, "2001", 6)
    res = (await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=h)).json()
    await client.put(f"/api/conferencias/{cid}/itens/{item(res, '1001')['id']}/motivo", headers=h, json={"motivo": "furto"})
    await client.post(f"/api/conferencias/{cid}/finalizar", headers=h)
    crit = (await client.get(f"/api/critica?funcionario_id={func['id']}", headers=h)).json()
    assert [(l["produto_codigo"], l["motivo"], l["contado_por_nome"]) for l in crit["linhas"]] == [("1001", "furto", "Teste operador_mercadinho")]
    assert {f["nome"] for f in crit["funcionarios"]} == {"Teste operador_mercadinho", "Admin Teste"}
    assert [l["motivo"] for l in (await client.get("/api/critica?direcao=sobra", headers=h)).json()["linhas"]] == ["sobra"]
    assert (await client.get("/api/critica?mercadinho_id=A", headers=h)).json()["linhas"] == []
    hoje_ = dia(0)
    assert len((await client.get(f"/api/critica?de={hoje_}&ate={hoje_}", headers=h)).json()["linhas"]) == 2
    assert (await client.get(f"/api/critica?de={dia(1)}", headers=h)).json()["linhas"] == []


async def test_conferencia_do_central_lista_o_cadastro_do_central_sem_saldo(client, admin, base, db):
    """04/12/2026: produtos do cadastro do central (planograma) sem lote também aparecem para contar."""
    await db.produtos_central.insert_one({"_id": "pc3", "produto_codigo": "2002", "nome": "TESTE Pipoca Natural",
                                          "ativo": True, "is_test": True})
    await db.produtos_central.insert_one({"_id": "pc4", "produto_codigo": "2001", "nome": "TESTE Pipoca Bacon",
                                          "ativo": False, "is_test": True})
    cid = await abrir(client, admin, local="central", mercadinho_id=None)
    prods = {p["produto_codigo"] for p in (await client.get(f"/api/conferencias/{cid}/produtos", headers=admin)).json()}
    assert prods == {"1001", "2002"}  # Coca pelo lote; Pipoca Natural pelo cadastro do central; inativo fica fora
    await contar(client, admin, cid, "2002", 3)
    res = (await client.post(f"/api/conferencias/{cid}/terminar-contagem", headers=admin)).json()
    natural = next(i for i in res["itens"] if i["produto_codigo"] == "2002")
    assert natural["quantidade_sistema"] == 0 and natural["diferenca"] == 3
