"""Levantamento de quebras no mercadinho (03/12/2026): escolha do local, só registra (não mexe em estoque) e a falta
("Menor") é abatida pelos produtos que entram nas ocorrências do mesmo mercadinho, do levantamento mais recente
para o mais antigo.

Mercadinho P (fixture base): Coca (1001) com 10 no picklist e Pipoca (2001) com 8 aqui.
"""
from datetime import datetime, timedelta, timezone

from .test_cobranca import base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401
from .test_orcamento_ocorrencia import COCA, PIPOCA, it, itens, ocorrencia_com_pessoa


async def pipoca_no_picklist(db):
    await db.estoque_mercadinho.insert_one({"_id": "P-2001", "mercadinho_id": "P", "produto_codigo": PIPOCA,
                                            "nome": "TESTE Pipoca Bacon", "estoque_local": 8, "ativo": True, "is_test": True})


async def novo(client, h, mercadinho="P", esperado=201):
    r = await client.post("/api/acertos", headers=h, json={"local": "mercadinho", "mercadinho_id": mercadinho})
    assert r.status_code == esperado, r.text
    return r.json()


async def salvar(client, h, aid, quantidades):
    r = await client.put(f"/api/acertos/{aid}/itens", headers=h,
                         json={"itens": [{"produto_codigo": c, "quantidade": q} for c, q in quantidades.items()]})
    assert r.status_code == 200, r.text
    return r.json()


def item(res, codigo):
    return next(p for p in res["produtos"] if p["produto_codigo"] == codigo)


async def test_locais_e_levantamento_do_mercadinho_so_registra(client, admin, base, db):
    await pipoca_no_picklist(db)
    lista = (await client.get("/api/acertos", headers=admin)).json()
    assert [l["nome"] for l in lista["locais"]] == ["Estoque central", "Mercadinho A", "Mercadinho B", "Mercadinho P"]
    assert all(l["aberto"] is None and l["ultima_contagem"] is None for l in lista["locais"])

    res = await novo(client, admin)
    aid = res["acerto"]["id"]
    assert res["acerto"]["local_nome"] == "Mercadinho P" and res["acerto"]["local"] == "mercadinho"
    assert {p["produto_codigo"]: (p["aba"], p["saldo"]) for p in res["produtos"]} == {COCA: ("todos", 10), PIPOCA: ("todos", 8)}
    # um aberto por local: P de novo não, mas A e o central sim
    assert (await novo(client, admin, esperado=409))
    await novo(client, admin, mercadinho="A")
    assert (await client.post("/api/acertos", headers=admin)).status_code == 201
    assert (await client.post("/api/acertos", headers=admin, json={"local": "mercadinho", "mercadinho_id": "X"})).status_code == 422

    res = await salvar(client, admin, aid, {COCA: 7, PIPOCA: 9})
    assert (item(res, COCA)["aba"], item(res, COCA)["diferenca"]) == ("menor", -3)
    assert item(res, PIPOCA)["aba"] == "maior"
    r = await client.post(f"/api/acertos/{aid}/fechar", headers=admin)
    assert r.status_code == 200, r.text
    a = r.json()["acerto"]
    assert a["situacao"] == "fechado" and a["unidades_para_menos"] == 3 and a["unidades_para_mais"] == 1
    # mercadinho: nada muda no estoque dele nem no central
    assert (await db.estoque_mercadinho.find_one({"_id": "P-1001"}))["estoque_local"] == 10
    assert await db.movimentacoes_central.count_documents({}) == 0
    lista = (await client.get("/api/acertos", headers=admin)).json()
    p = next(l for l in lista["locais"] if l["nome"] == "Mercadinho P")
    assert p["ultima_contagem"] == a["fechado_em"] and p["aberto"] is None
    assert next(l for l in lista["locais"] if l["nome"] == "Estoque central")["ultima_contagem"] is None
    assert lista["fechados"][0]["local_nome"] == "Mercadinho P"
    # o próximo de P mostra a data do anterior no cabeçalho
    assert (await novo(client, admin))["ultima_contagem"] == a["fechado_em"]


async def test_ocorrencia_abate_a_falta_do_levantamento_mais_recente(client, admin, base, db):
    await pipoca_no_picklist(db)
    # levantamento antigo (concluído): faltaram 2 Cocas
    antigo = (await novo(client, admin))["acerto"]["id"]
    await salvar(client, admin, antigo, {COCA: 8})
    await client.post(f"/api/acertos/{antigo}/fechar", headers=admin)
    # levantamento novo (aberto): faltaram 3 Cocas e 1 Pipoca
    recente = (await novo(client, admin))["acerto"]["id"]
    res = await salvar(client, admin, recente, {COCA: 7, PIPOCA: 7})
    assert item(res, COCA)["achado_ocorrencia"] == 0 and item(res, COCA)["quebra_restante"] == 3

    # ocorrência no mesmo mercadinho: levou 4 Cocas e 1 Pipoca; pagou 1 Pipoca no caixa (não conta)
    # (07/12/2026) a contagem acha o que aconteceu antes dela: antigo concluído ontem, ocorrência há 1 hora
    agora = datetime.now(timezone.utc)
    await db.acertos.update_one({"_id": antigo}, {"$set": {"fechado_em": agora - timedelta(days=1)}})
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"data_hora": agora - timedelta(hours=1)}})
    await itens(client, admin, orc, [it(COCA, 4), it(PIPOCA, 1), it(PIPOCA, 1, "pago")])
    res = (await client.get(f"/api/acertos/{recente}", headers=admin)).json()
    assert (item(res, COCA)["achado_ocorrencia"], item(res, COCA)["quebra_restante"]) == (3, 0)
    assert (item(res, PIPOCA)["achado_ocorrencia"], item(res, PIPOCA)["quebra_restante"]) == (1, 0)
    assert res["resumo"]["achado_ocorrencia"] == 4
    # a Coca que sobrou (4 - 3) NÃO abate do levantamento anterior: a ocorrência é depois daquela contagem
    res = (await client.get(f"/api/acertos/{antigo}", headers=admin)).json()
    assert (item(res, COCA)["achado_ocorrencia"], item(res, COCA)["quebra_restante"]) == (0, 2)
    # ocorrência antes do levantamento antigo: ele acha primeiro (2) e o recente fica com o resto (2 de 3)
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"data_hora": agora - timedelta(days=2)}})
    assert item((await client.get(f"/api/acertos/{antigo}", headers=admin)).json(), COCA)["achado_ocorrencia"] == 2
    res = (await client.get(f"/api/acertos/{recente}", headers=admin)).json()
    assert (item(res, COCA)["achado_ocorrencia"], item(res, COCA)["quebra_restante"]) == (2, 1)
    # na ocorrência: as 2 Cocas achadas pelo levantamento CONCLUÍDO ficam verificadas (o aberto ainda não verifica)
    d = (await client.get(f"/api/ocorrencias/{oc}", headers=admin)).json()
    coca = next(i for i in d["orcamento"]["itens"] if i["produto_codigo"] == COCA)
    assert (coca["verificado"], coca["verificacao"]) == (2, "parcial") and d["orcamento"]["verificacao"] == "parcial"
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"data_hora": agora - timedelta(hours=1)}})

    # alterar a ocorrência muda o abatimento na hora
    await itens(client, admin, orc, [it(COCA, 1)])
    res = (await client.get(f"/api/acertos/{recente}", headers=admin)).json()
    assert (item(res, COCA)["achado_ocorrencia"], item(res, COCA)["quebra_restante"]) == (1, 2)
    assert item(res, PIPOCA)["achado_ocorrencia"] == 0
    assert item((await client.get(f"/api/acertos/{antigo}", headers=admin)).json(), COCA)["achado_ocorrencia"] == 0

    # ocorrência de outro mercadinho não abate; descartar a ocorrência desfaz o abatimento
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"mercadinho_id": "A"}})
    assert item((await client.get(f"/api/acertos/{recente}", headers=admin)).json(), COCA)["achado_ocorrencia"] == 0
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"mercadinho_id": "P"}})
    assert (await client.delete(f"/api/ocorrencias/{oc}", headers=admin)).status_code == 200
    assert item((await client.get(f"/api/acertos/{recente}", headers=admin)).json(), COCA)["achado_ocorrencia"] == 0
