"""Transferência do central pela Separação e envio (27/12/2026): fica ativa até o envio de fato."""
from .test_lista_compra import cenario, compra_de, dia, gerar, sep_de  # noqa: F401

L = "lote-1001"


async def pedir(client, h, merc="A", q=5):
    r = await client.post("/api/validade/transferir", headers=h, json={
        "origem": {"tipo": "central", "lote_id": L}, "destino": {"tipo": "mercadinho", "mercadinho_id": merc}, "quantidade": q})
    return r


async def acao(client, h, nome, sid):
    r = (await client.post(f"/api/separacao/{nome}", headers=h, json={"ids": [sid]})).json()
    assert r["erros"] == [], r
    return r["feitos"][0]


async def saldo(db):
    return (await db.lotes_central.find_one({"_id": L}))["quantidade"]


async def test_entra_na_separacao_sem_lista_e_so_conta_no_envio(client, admin, cenario, db):  # noqa: F811
    _, central = cenario
    await central(20)
    r = await pedir(client, admin)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["pendente"] and s["destino_nome"] == "Mercadinho A"
    tela = (await client.get("/api/separacao?situacao=reservada", headers=admin)).json()
    [item] = tela["mercadinhos"][0]["itens"]
    assert item["id"] == s["id"] and item["origem"] == "transferencia" and item["quantidade"] == 5
    assert await saldo(db) == 20 and await db.transferencias.count_documents({}) == 0
    assert [p["id"] for p in (await client.get("/api/validade/transferencias/pendentes", headers=admin)).json()] == [s["id"]]
    lote = (await client.get("/api/central/saldo", headers=admin)).json()["produtos"][0]["lotes"][0]
    assert lote["quantidade"] == 20 and lote["em_transferencia"] == 5

    await acao(client, admin, "separar", s["id"])
    assert await saldo(db) == 20 and await db.transferencias.count_documents({}) == 0
    await acao(client, admin, "enviar", s["id"])
    assert await saldo(db) == 15
    [t] = (await client.get("/api/validade/transferencias", headers=admin)).json()
    assert t["quantidade"] == 5 and t["origem_nome"] == "Estoque central" and t["destino_nome"] == "Mercadinho A"
    assert t["separacao_id"] == s["id"] and t["valor"] == 40.0
    mov = await db.movimentacoes_central.find_one({"tipo": "transferencia_saida"})
    assert mov["quantidade"] == 5 and mov["destino"] == "Mercadinho A"
    assert (await client.get("/api/validade/transferencias/pendentes", headers=admin)).json() == []


async def test_gerar_excluir_e_limpar_nao_cancelam_nem_concluem(client, admin, cenario, db):  # noqa: F811
    estoque, central = cenario
    await central(20)
    await estoque("A", minimo=9, local=0)
    s = (await pedir(client, admin)).json()

    async def ativa():
        d = await db.separacoes.find_one({"_id": s["id"]})
        assert d["situacao"] == "reservada" and d["quantidade"] == 5
        assert await db.transferencias.count_documents({}) == 0 and await saldo(db) == 20

    for _ in range(2):
        res = await gerar(client, admin)
        assert sep_de(res, "A") == 4 and compra_de(res, "A") == 0  # precisa de 9: 5 da transferência + 4 da lista
        await ativa()
    r = await client.delete("/api/lista-compra/atual", headers=admin)
    assert r.status_code == 200 and r.json()["separacoes_canceladas"] == 1
    await ativa()
    # transferência separada não trava o Excluir lista nem é desfeita por ele
    await gerar(client, admin)
    await acao(client, admin, "separar", s["id"])
    assert (await client.delete("/api/lista-compra/atual", headers=admin)).status_code == 200
    assert (await db.separacoes.find_one({"_id": s["id"]}))["situacao"] == "separada"
    await client.post(f"/api/separacao/{s['id']}/desfazer-separacao", headers=admin)
    r = await client.post("/api/planograma/limpar-base", headers=admin, json={"confirmacao": "LIMPAR"})
    assert r.status_code == 200, r.text
    await ativa()


async def test_enviada_desconta_uma_vez_so_na_lista(client, admin, cenario):  # noqa: F811
    estoque, central = cenario
    await central(5)
    await estoque("A", minimo=9, local=0)
    s = (await pedir(client, admin)).json()
    await acao(client, admin, "separar", s["id"])
    await acao(client, admin, "enviar", s["id"])
    assert compra_de(await gerar(client, admin), "A") == 4


async def test_nao_transfere_nem_retira_o_que_ja_esta_em_transferencia(client, admin, cenario, db):  # noqa: F811
    _, central = cenario
    await central(6, validade=dia(-2))
    s = (await pedir(client, admin, q=5)).json()
    r = await pedir(client, admin, "B", 2)
    assert r.status_code == 422 and "só 1" in r.json()["detail"]
    r = await client.post(f"/api/central/lotes/{L}/retirar", headers=admin, json={})
    assert r.status_code == 422 and "transferência" in r.json()["detail"]
    r = await client.post(f"/api/central/lotes/{L}/retirar", headers=admin, json={"quantidade": 1})
    assert r.status_code == 200
    # vencido escolhido pela pessoa vai mesmo com "Usar produtos vencidos" desmarcado
    await db.parametros.update_many({}, {"$set": {"usar_vencidos_central": False}})
    await acao(client, admin, "separar", s["id"])
    await acao(client, admin, "enviar", s["id"])
    assert await saldo(db) == 0


async def test_cancelar_libera_o_saldo(client, admin, cenario, db, criar_funcionario):  # noqa: F811
    _, central = cenario
    await central(5)
    s = (await pedir(client, admin)).json()
    url = f"/api/separacao/{s['id']}/cancelar-transferencia"
    await acao(client, admin, "separar", s["id"])
    assert (await client.post(url, headers=admin)).status_code == 422
    await client.post(f"/api/separacao/{s['id']}/desfazer-separacao", headers=admin)
    assert (await client.post(url, headers=admin)).status_code == 200
    assert (await client.post(url, headers=admin)).status_code == 404
    assert await saldo(db) == 5 and (await pedir(client, admin, "B")).status_code == 201


async def test_depois_da_lista_gerada_substitui_a_reserva(client, admin, cenario, db):  # noqa: F811
    """Lote todo reservado pela lista: a do mesmo mercadinho é trocada pela transferência; a de outro vai para a compra."""
    estoque, central = cenario
    await central(10)
    await estoque("A", minimo=6, local=0)
    await estoque("B", minimo=4, local=0)
    await gerar(client, admin)
    r = (await pedir(client, admin, "A", 8)).json()
    muda = {m["mercadinho_nome"]: (m["de"], m["para"], m["para_compra"]) for m in r["separacao_ajustada"]}
    assert muda == {"Mercadinho A": (6, 0, 0), "Mercadinho B": (4, 2, 2)}
    res = (await client.get("/api/lista-compra/atual", headers=admin)).json()
    assert compra_de(res, "B") == 2 and compra_de(res, "A") == 0
    ativas = [s async for s in db.separacoes.find({"situacao": "reservada"})]
    assert sum(s["quantidade"] for s in ativas) == 10


async def test_ajuste_do_central_corta_a_lista_antes_e_nao_compra_pela_transferencia(client, admin, cenario, db):  # noqa: F811
    estoque, central = cenario
    await central(10)
    s = (await pedir(client, admin, "A", 5)).json()
    await estoque("B", minimo=5, local=0)
    await gerar(client, admin)
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": L, "quantidade_final": 3})
    muda = {m["mercadinho_nome"]: (m["de"], m["para"], m["para_compra"]) for m in r.json()["separacao_ajustada"]}
    assert muda == {"Mercadinho B": (5, 0, 5), "Mercadinho A": (5, 3, 0)}
    assert (await db.separacoes.find_one({"_id": s["id"]}))["quantidade"] == 3
