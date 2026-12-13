"""Verificado automático (ocorrência confirmada pelo levantamento) e aba Recebidos em Pessoas (07/12/2026)."""
from datetime import datetime, timedelta, timezone

from .test_cobranca import base, nova_pessoa, orcamento_fechado  # noqa: F401
from .test_levantamento_mercadinho import novo, salvar
from .test_lista_compra import cenario  # noqa: F401
from .test_orcamento_ocorrencia import COCA, PIPOCA, it, itens, ocorrencia_com_pessoa


async def test_levantamento_concluido_verifica_produtos_da_ocorrencia(client, admin, base, db):  # noqa: F811
    agora = datetime.now(timezone.utc)
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"data_hora": agora - timedelta(hours=2)}})
    await itens(client, admin, orc, [it(COCA, 2), it(PIPOCA, 1, "pago")])
    assert (await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)).status_code == 200
    # sem levantamento: a verificar
    lista = (await client.get("/api/ocorrencias", headers=admin)).json()["ocorrencias"]
    assert next(o for o in lista if o["id"] == oc)["verificacao"] == "a_verificar"
    # levantamento aberto acha, mas ainda não verifica
    lev = (await novo(client, admin))["acerto"]["id"]
    await salvar(client, admin, lev, {COCA: 7})   # faltaram 3 Cocas
    d = (await client.get(f"/api/ocorrencias/{oc}", headers=admin)).json()
    assert d["orcamento"]["verificacao"] == "a_verificar"
    # concluído: as 2 Cocas da ocorrência ficam verificadas (a Pipoca paga no caixa não entra)
    assert (await client.post(f"/api/acertos/{lev}/fechar", headers=admin)).status_code == 200
    d = (await client.get(f"/api/ocorrencias/{oc}", headers=admin)).json()
    coca = next(i for i in d["orcamento"]["itens"] if i["produto_codigo"] == COCA)
    assert (coca["verificado"], coca["verificacao"], d["orcamento"]["verificacao"]) == (2, "verificado", "verificado")
    assert "verificado" not in next(i for i in d["orcamento"]["itens"] if i["produto_codigo"] == PIPOCA)
    lista = (await client.get("/api/ocorrencias", headers=admin)).json()["ocorrencias"]
    assert next(o for o in lista if o["id"] == oc)["verificacao"] == "verificado"
    linha = (await client.get("/api/perdas", headers=admin)).json()["linhas"][0]
    assert (linha["verificado"], linha["verificacao"]) == (2, "verificado")
    # ocorrência com data depois da contagem: a contagem não confirma
    await db.ocorrencias.update_one({"_id": oc}, {"$set": {"data_hora": datetime.now(timezone.utc)}})
    d = (await client.get(f"/api/ocorrencias/{oc}", headers=admin)).json()
    assert d["orcamento"]["verificacao"] == "a_verificar"


async def test_quem_pagou_tudo_vai_para_recebidos_e_volta_como_reincidente(client, admin, base, db):  # noqa: F811
    pago = await nova_pessoa(client, admin, nome="TESTE Pagou")
    devendo = await nova_pessoa(client, admin, nome="TESTE Devendo")
    sem_orc = await nova_pessoa(client, admin, nome="TESTE Sem orçamento")
    o = await orcamento_fechado(client, admin, pago["id"], [{"produto_codigo": "2001", "quantidade": 1}])
    await orcamento_fechado(client, admin, devendo["id"], [{"produto_codigo": "2001", "quantidade": 1}])
    # pagamento parcial: continua devendo
    await client.post(f"/api/cobranca/orcamentos/{o['id']}/pagamentos", headers=admin, json={"valor": 1, "forma": "pix"})
    nomes = lambda r: {p["nome"] for p in r.json()["pessoas"]}  # noqa: E731
    assert nomes(await client.get("/api/pessoas", headers=admin)) == {"TESTE Pagou", "TESTE Devendo", "TESTE Sem orçamento"}
    # pagou na totalidade: sai de Pessoas e vai para Recebidos (e some da Cobrança)
    r = await client.post(f"/api/cobranca/orcamentos/{o['id']}/pagamentos", headers=admin, json={"valor": o["saldo"] - 1, "forma": "pix"})
    assert r.status_code == 201 and r.json()["situacao"] == "pago"
    assert nomes(await client.get("/api/pessoas", headers=admin)) == {"TESTE Devendo", "TESTE Sem orçamento"}
    rec = (await client.get("/api/pessoas?aba=recebidos", headers=admin)).json()["pessoas"]
    assert [p["nome"] for p in rec] == ["TESTE Pagou"] and rec[0]["recebido_em"] and rec[0]["tem_foto"]
    pend = (await client.get("/api/cobranca/pendencias", headers=admin)).json()
    assert all(x.get("pessoa_id") != pago["id"] for x in (pend["pendencias"] if isinstance(pend, dict) else pend))
    # apareceu de novo numa ocorrência: volta para Pessoas, com a foto, marcada como reincidente
    for n in (1, 2):
        await db.ocorrencias.insert_one({"_id": f"oc-{n}", "mercadinho_id": "P", "pessoa_id": pago["id"], "situacao": "concluida",
                                         "data_hora": datetime.now(timezone.utc), "is_test": True})
    await db.orcamentos.insert_one({"_id": "orc-novo", "pessoa_id": pago["id"], "ocorrencia_id": "oc-2", "mercadinho_id": "P",
                                    "situacao": "aberto", "itens": [], "is_test": True})
    ps = (await client.get("/api/pessoas", headers=admin)).json()["pessoas"]
    volta = next(p for p in ps if p["nome"] == "TESTE Pagou")
    assert volta["reincidente"] and volta["ocorrencias"] == 2 and volta["tem_foto"]
    assert not next(p for p in ps if p["nome"] == "TESTE Devendo")["reincidente"]
    assert (await client.get("/api/pessoas?aba=recebidos", headers=admin)).json()["pessoas"] == []
    assert sem_orc


async def test_base_perdas_filtra_por_verificacao(client, admin, base, db):  # noqa: F811
    # 13/12/2026: filtro Verificação na Base de perdas (vazio = todos)
    agora = datetime.now(timezone.utc)
    oc1, orc1 = await ocorrencia_com_pessoa(client, admin)
    await db.ocorrencias.update_one({"_id": oc1}, {"$set": {"data_hora": agora - timedelta(hours=3)}})
    await itens(client, admin, orc1, [it(COCA, 1)])
    assert (await client.post(f"/api/ocorrencias/{oc1}/concluir", headers=admin)).status_code == 200
    oc2, orc2 = await ocorrencia_com_pessoa(client, admin)
    await db.ocorrencias.update_one({"_id": oc2}, {"$set": {"data_hora": agora - timedelta(hours=2)}})
    await itens(client, admin, orc2, [it(COCA, 2), it(PIPOCA, 1)])
    assert (await client.post(f"/api/ocorrencias/{oc2}/concluir", headers=admin)).status_code == 200
    lev = (await novo(client, admin))["acerto"]["id"]
    await salvar(client, admin, lev, {COCA: 8})   # faltaram 2 Cocas: a 1 da oc1 e 1 das 2 da oc2
    assert (await client.post(f"/api/acertos/{lev}/fechar", headers=admin)).status_code == 200

    def chaves(d):
        return sorted((l["ocorrencia_id"] == oc1, l["produto_codigo"], l["verificacao"]) for l in d["linhas"])

    todos = (await client.get("/api/perdas", headers=admin)).json()
    assert chaves(todos) == sorted([(True, COCA, "verificado"), (False, COCA, "parcial"), (False, PIPOCA, "a_verificar")])
    for v, esperado in (("verificado", (True, COCA)), ("parcial", (False, COCA)), ("a_verificar", (False, PIPOCA))):
        d = (await client.get("/api/perdas", headers=admin, params={"verificacao": v})).json()
        assert [(a, b) for a, b, _ in chaves(d)] == [esperado], v
        assert d["totais"]["base"]["unidades"] == {"verificado": 1, "parcial": 2, "a_verificar": 1}[v]
    assert (await client.get("/api/perdas", headers=admin, params={"verificacao": "x"})).status_code == 422
