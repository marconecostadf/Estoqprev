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
