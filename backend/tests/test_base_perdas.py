"""Base de perdas das ocorrências (05/12/2026): entra ao concluir, sai só com a dívida quitada, cancelado fica
como perda definitiva."""
from .test_cobranca import PNG, base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401
from .test_ocorrencias import CAFE, nova_ocorrencia


async def ocorrencia_concluida(client, h, itens):
    d = await nova_ocorrencia(client, h, ("cafe.jpg", CAFE, "image/jpeg"))
    oid = d["ocorrencia"]["id"]
    d = (await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=h, json={})).json()
    orc = d["orcamento"]["id"]
    r = await client.put(f"/api/orcamentos/{orc}/itens", headers=h, json={"itens": itens})
    assert r.status_code == 200, r.text
    d = await client.post(f"/api/ocorrencias/{oid}/concluir", headers=h)
    assert d.status_code == 200, d.text
    return oid, orc, d.json()["orcamento"]


async def perdas(client, h, **q):
    r = await client.get("/api/perdas", headers=h, params=q)
    assert r.status_code == 200, r.text
    return r.json()


async def test_entra_ao_concluir_e_sai_so_quitado(client, admin, base):
    # ocorrência aberta não entra
    await nova_ocorrencia(client, admin, ("cafe.jpg", CAFE, "image/jpeg"))
    assert (await perdas(client, admin))["linhas"] == []
    oid, orc, o = await ocorrencia_concluida(client, admin, [{"produto_codigo": "2001", "quantidade": 2},
                                                             {"produto_codigo": "1001", "quantidade": 1, "tipo": "pago"}])
    d = await perdas(client, admin)
    assert [(l["produto_nome"], l["quantidade"], l["valor"]) for l in d["linhas"]] == [("TESTE Pipoca Bacon", 2, 10.0)]
    assert d["totais"]["base"] == {"unidades": 2, "valor": 10.0} and d["linhas"][0]["ocorrencia_id"] == oid
    # pagamento parcial não tira da base
    r = await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": 1, "forma": "dinheiro"})
    assert r.status_code == 201, r.text
    assert (await perdas(client, admin))["totais"]["base"]["unidades"] == 2
    # quitado: sai da base
    r = await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": r.json()["saldo"], "forma": "pix"})
    assert r.json()["situacao"] == "pago"
    d = await perdas(client, admin)
    assert d["linhas"] == [] and d["totais"]["saiu"] == {"unidades": 2, "valor": 10.0}
    saiu = await perdas(client, admin, situacao="saiu")
    assert len(saiu["linhas"]) == 1 and saiu["linhas"][0]["saiu_em"]


async def test_cancelado_vira_perda_definitiva_e_filtros(client, admin, base):
    _, orc, _ = await ocorrencia_concluida(client, admin, [{"produto_codigo": "2001", "quantidade": 3}])
    await ocorrencia_concluida(client, admin, [{"produto_codigo": "1001", "quantidade": 1}])
    assert (await client.post(f"/api/orcamentos/{orc}/cancelar", headers=admin)).status_code == 200
    d = await perdas(client, admin)
    assert [l["produto_codigo"] for l in d["linhas"]] == ["1001"]
    assert d["totais"]["definitiva"] == {"unidades": 3, "valor": 15.0}
    defi = await perdas(client, admin, situacao="definitiva")
    assert [(p["produto_codigo"], p["quantidade"]) for p in defi["produtos"]] == [("2001", 3)]
    assert (await perdas(client, admin, busca="coca"))["linhas"][0]["produto_codigo"] == "1001"
    assert (await perdas(client, admin, mercadinho_id="A"))["linhas"] == []


async def test_permissao(client, admin, base, criar_funcionario, db):
    _, h = await criar_funcionario("operador_mercadinho")
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    assert (await client.get("/api/perdas", headers=h)).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["base_perdas"]}})
    assert (await client.get("/api/perdas", headers=h)).status_code == 200


async def test_pagar_produto_da_lista_total_ou_parcial(client, admin, base, db):
    """05/12/2026: na ocorrência, cada produto da lista pode ser marcado como pago (total ou parcial) e abate do total."""
    oid, orc, o = await ocorrencia_concluida(client, admin, [{"produto_codigo": "2001", "quantidade": 3},
                                                             {"produto_codigo": "1001", "quantidade": 1}])
    total = o["total"]  # 3 x 5,50 + 1 x 6,60 = 23,10 (10% de acréscimo)
    assert total == 23.1
    url = f"/api/cobranca/orcamentos/{orc}/itens/pagamento"
    # parcial: 1 de 3 pipocas
    r = await client.post(url, headers=admin, json={"produto_codigo": "2001", "quantidade": 1, "forma": "pix"})
    assert r.status_code == 201, r.text
    d = r.json()
    pip = next(i for i in d["itens"] if i["produto_codigo"] == "2001")
    assert pip["quantidade_paga"] == 1 and d["pago"] == 5.5 and d["saldo"] == 17.6 and d["situacao"] == "pendente"
    # não passa do que falta
    r = await client.post(url, headers=admin, json={"produto_codigo": "2001", "quantidade": 3})
    assert r.status_code == 422 and "Falta pagar só 2" in r.json()["detail"]
    assert (await client.post(url, headers=admin, json={"produto_codigo": "9999", "quantidade": 1})).status_code == 404
    # ainda na base de perdas (parcial não tira nada)
    assert (await perdas(client, admin))["totais"]["base"]["unidades"] == 4
    # o pagamento aparece na Cobrança com o produto
    pags = (await client.get(f"/api/cobranca/orcamentos/{orc}", headers=admin)).json()["pagamentos"]
    assert pags[0]["observacao"] == "1x TESTE Pipoca Bacon" and pags[0]["forma"] == "pix"
    # alterar o orçamento mantém as unidades já pagas
    r = await client.put(f"/api/orcamentos/{orc}/itens", headers=admin,
                         json={"itens": [{"produto_codigo": "2001", "quantidade": 3}, {"produto_codigo": "1001", "quantidade": 2}]})
    assert r.status_code == 200, r.text
    assert next(i for i in r.json()["itens"] if i["produto_codigo"] == "2001")["quantidade_paga"] == 1
    # total do resto: quita e sai da base
    await client.post(url, headers=admin, json={"produto_codigo": "2001", "quantidade": 2})
    r = await client.post(url, headers=admin, json={"produto_codigo": "1001", "quantidade": 2})
    d = r.json()
    assert d["situacao"] == "pago" and d["saldo"] == 0
    assert (await perdas(client, admin))["linhas"] == []
    assert (await client.post(url, headers=admin, json={"produto_codigo": "1001", "quantidade": 1})).status_code == 409
    assert await db.auditoria.count_documents({"acao": "pagamento_item"}) == 3


async def test_pagar_produto_nunca_passa_do_saldo_e_permissao(client, admin, base, criar_funcionario, db):
    _, orc, o = await ocorrencia_concluida(client, admin, [{"produto_codigo": "2001", "quantidade": 2}])  # 11,00
    r = await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": 10, "forma": "dinheiro"})
    assert r.json()["saldo"] == 1.0
    _, oc = await criar_funcionario("operador_mercadinho")
    url = f"/api/cobranca/orcamentos/{orc}/itens/pagamento"
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["compras"]}})
    assert (await client.post(url, headers=oc, json={"produto_codigo": "2001", "quantidade": 1})).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    r = await client.post(url, headers=oc, json={"produto_codigo": "2001", "quantidade": 1})
    assert r.status_code == 201, r.text
    assert r.json()["situacao"] == "pago" and r.json()["pago"] == 11.0  # abateu só o 1,00 que faltava
