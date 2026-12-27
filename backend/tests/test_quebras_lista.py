"""Finalizar compra por mercadinho, quebras somadas na lista e aviso de produto acabando (05/12/2026)."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.config import settings
from app.quebras import corte, pendentes_de_reposicao

from .test_lista_compra import cenario, gerar  # noqa: F401

FUSO = ZoneInfo(settings.fuso)


async def levantamento(db, merc, fechado_em, faltas, aid=None):
    aid = aid or f"lev-{merc}-{fechado_em.isoformat()}"
    await db.acertos.insert_one({"_id": aid, "local": "mercadinho", "mercadinho_id": merc, "situacao": "fechado",
                                 "fechado_em": fechado_em, "numero": 1, "is_test": True})
    for codigo, q in faltas.items():
        await db.acerto_itens.insert_one({"_id": f"{aid}-{codigo}", "acerto_id": aid, "produto_codigo": codigo,
                                          "diferenca": -q, "is_test": True})


async def marca_fim(db, merc, quando=None):
    """Marca de compra finalizada do mercadinho (o Finalizar compra do operador grava uma para cada mercadinho que
    recebeu algo na compra; ver test_compras)."""
    fid = f"fim-{merc}-{datetime.now(timezone.utc).timestamp()}"
    await db.finalizacoes_compra.insert_one({"_id": fid, "mercadinho_id": merc, "mercadinho_nome": f"Mercadinho {merc}",
                                             "finalizada_em": quando or datetime.now(timezone.utc),
                                             "finalizada_por_nome": "Admin Teste", "is_test": True})
    return fid


def test_corte_e_o_dia_seguinte_as_zero_hora():
    fim = datetime(2026, 12, 4, 21, 10, tzinfo=FUSO)
    assert corte(fim) == datetime(2026, 12, 5, 0, 0, tzinfo=FUSO)
    assert corte(None) is None


async def test_finalizar_compra_e_quebras_somam_na_lista(client, admin, cenario, db, criar_funcionario):  # noqa: F811
    estoque, _ = cenario
    await estoque("P", minimo=10, local=5)   # planograma pede 5
    agora = datetime.now(timezone.utc)
    # antes da primeira finalização nenhuma quebra conta
    await levantamento(db, "P", agora, {"1001": 3}, aid="lev-antes")
    res = await gerar(client, admin)
    assert res["itens_compra"][0]["destinos"][0]["quantidade"] == 5
    # finaliza a compra do mercadinho P ontem às 21:10 (hora local): contam as quebras de hoje 00:00 em diante
    ontem = (datetime.now(FUSO) - timedelta(days=1)).replace(hour=21, minute=10, second=0, microsecond=0)
    await marca_fim(db, "P", ontem.astimezone(timezone.utc))
    hoje_cedo = datetime.now(FUSO).replace(hour=0, minute=0, second=1, microsecond=0)
    await levantamento(db, "P", ontem.astimezone(timezone.utc) + timedelta(minutes=10), {"1001": 7}, aid="lev-ontem")  # antes do corte
    await db.acertos.update_one({"_id": "lev-antes"}, {"$set": {"fechado_em": hoje_cedo.astimezone(timezone.utc)}})
    res = await gerar(client, admin)
    d = res["itens_compra"][0]["destinos"][0]
    # 07/12/2026: as faltas do levantamento não somam mais na lista (só as ocorrências)
    assert d["quantidade"] == 5 and d["quebra"] == 0
    assert res["geracao"]["resumo"]["unidades_quebra"] == 0
    fins = (await client.get("/api/compras/finalizacoes", headers=admin)).json()
    p = next(f for f in fins if f["mercadinho_id"] == "P")
    assert p["finalizada_por_nome"] and p["quebras_desde"]
    assert next(f for f in fins if f["mercadinho_id"] == "A")["finalizada_em"] is None
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.post("/api/compras/finalizar", headers=h, json={})).status_code == 403


async def test_quebra_sem_pedido_do_planograma_tambem_entra(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    await estoque("A", minimo=6, local=6)    # planograma não pede nada
    agora = datetime.now(timezone.utc)
    await levantamento(db, "A", agora - timedelta(hours=3), {"1001": 5})   # falta do levantamento não soma
    await ocorrencia(db, "A", agora - timedelta(hours=1), [("1001", 2, "levou")])
    res = await gerar(client, admin)
    assert res["itens_compra"][0]["quantidade"] == 2 and res["itens_compra"][0]["destinos"][0]["quebra"] == 2


async def test_aviso_de_produto_acabando_com_80_por_cento(client, admin, cenario, db):  # noqa: F811
    agora = datetime.now(timezone.utc)
    await db.finalizacoes_compra.insert_many([
        {"_id": "f1", "mercadinho_id": "P", "finalizada_em": agora - timedelta(days=10), "is_test": True},
        {"_id": "f2", "mercadinho_id": "P", "finalizada_em": agora - timedelta(days=3), "is_test": True}])
    # mandado ao P na última compra (entre f1 e f2): 10 Coca e 10 Pepsi; uma entrega antes de f1 não conta
    for sid, cod, q, quando in [("s1", "1001", 10, 5), ("s2", "2002", 10, 5), ("s0", "1001", 50, 12)]:
        await db.separacoes.insert_one({"_id": sid, "mercadinho_id": "P", "produto_codigo": cod, "produto_nome": f"TESTE {cod}",
                                        "quantidade": q, "situacao": "recebida", "enviado_em": agora - timedelta(days=quando), "is_test": True})
    await levantamento(db, "P", agora, {"1001": 8, "2002": 7})
    cards = (await client.get("/api/dashboard", headers=admin)).json()
    assert [(a["produto_codigo"], a["comprado"], a["quebras"], a["percentual"]) for a in cards["produtos_acabando"]] == [("1001", 10, 8, 80)]


async def envio(db, merc, quantidade, quando=None, codigo="1001"):
    quando = quando or datetime.now(timezone.utc)
    await db.separacoes.insert_one({"_id": f"env-{merc}-{codigo}-{quando.isoformat()}", "mercadinho_id": merc,
                                    "produto_codigo": codigo, "lote_id": None, "quantidade": quantidade,
                                    "situacao": "enviada", "enviado_em": quando, "is_test": True})


async def ocorrencia(db, merc, data_hora, itens, criado_em=None, situacao_orc="pendente", oid=None):
    oid = oid or f"oc-{merc}-{data_hora.isoformat()}"
    await db.ocorrencias.insert_one({"_id": oid, "mercadinho_id": merc, "data_hora": data_hora, "situacao": "concluida",
                                     "criado_em": criado_em or datetime.now(timezone.utc), "is_test": True})
    await db.orcamentos.insert_one({"_id": f"orc-{oid}", "ocorrencia_id": oid, "mercadinho_id": merc, "situacao": situacao_orc,
                                    "itens": [{"produto_codigo": c, "quantidade": q, "tipo": t} for c, q, t in itens],
                                    "is_test": True})
    return oid


async def test_ocorrencias_depois_do_ultimo_levantamento_entram_na_lista(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    await estoque("P", minimo=10, local=10)   # planograma não pede nada (13/12: vale o maior entre pedido e quebras)
    agora = datetime.now(timezone.utc)
    # sem levantamento concluído no mercadinho: ocorrência não conta (não há marco)
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 2, "levou")], oid="oc-sem-marco")
    assert (await gerar(client, admin))["itens_compra"] == []
    # último levantamento 06/12 18:30 (aqui: 3 h atrás); o mais antigo não é o marco
    await levantamento(db, "P", agora - timedelta(days=5), {}, aid="lev-velho")
    await levantamento(db, "P", agora - timedelta(hours=3), {}, aid="lev-ultimo")
    await db.ocorrencias.delete_many({})
    await db.orcamentos.delete_many({})
    # depois do levantamento: 2 levadas sem pagar + 1 paga no caixa (não conta) -> entram 2
    await ocorrencia(db, "P", agora - timedelta(hours=2), [("1001", 2, "levou"), ("1001", 1, "pago")])
    # antes do levantamento: já contada no levantamento, não entra
    await ocorrencia(db, "P", agora - timedelta(hours=4), [("1001", 5, "levou")])
    # orçamento cancelado não conta; outro mercadinho não soma no P
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 7, "levou")], situacao_orc="cancelado")
    await ocorrencia(db, "A", agora - timedelta(hours=1), [("1001", 9, "levou")])
    res = await gerar(client, admin)
    d = next(x for x in res["itens_compra"][0]["destinos"] if x["mercadinho_id"] == "P")
    assert (d["quantidade"], d["quebra"], d["quebra_ocorrencia"]) == (2, 2, 2)
    assert res["geracao"]["resumo"]["unidades_quebra_ocorrencia"] == 2
    # as 2 foram mandadas ao P: já repostas, não entram de novo
    await envio(db, "P", 2)
    res = await gerar(client, admin)
    assert all(x["mercadinho_id"] != "P" for i in res["itens_compra"] for x in i["destinos"])
    # registrada depois do envio (mesmo com data anterior, achada nas câmeras depois): entra
    await ocorrencia(db, "P", agora - timedelta(minutes=90), [("1001", 1, "levou")],
                     criado_em=datetime.now(timezone.utc) + timedelta(seconds=1))
    d = next(x for x in (await gerar(client, admin))["itens_compra"][0]["destinos"] if x["mercadinho_id"] == "P")
    assert (d["quantidade"], d["quebra_ocorrencia"]) == (1, 1)


async def test_quebras_mais_pedido_nao_passam_da_quantidade_desejada(client, admin, cenario, db):  # noqa: F811
    """13/12/2026 (Marcone): as quebras mostram que o estoque do planograma está a mais. Estoque considerado = menor
    entre o do planograma e (desejada − quebras); quantidade = maior entre pedido e quebras, até a desejada."""
    estoque, _ = cenario
    await estoque("P", minimo=10, local=5)   # desejada 10, planograma pede 5
    agora = datetime.now(timezone.utc)
    await levantamento(db, "P", agora - timedelta(hours=3), {})
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 7, "levou")])   # estoque real 3 -> 7
    res = await gerar(client, admin)
    d = res["itens_compra"][0]["destinos"][0]
    assert (d["quantidade"], d["quebra"], d["quebra_ocorrencia"]) == (7, 2, 2)
    assert res["geracao"]["resumo"]["unidades_quebra_ocorrencia"] == 2
    # pedido maior que as quebras: vale o pedido
    await db.estoque_mercadinho.update_one({"_id": "P-1001"}, {"$set": {"estoque_local": 1, "quantidade_pedida": 9}})
    d = (await gerar(client, admin))["itens_compra"][0]["destinos"][0]
    assert (d["quantidade"], d["quebra"]) == (9, 0)
    # quebras acima da desejada: para na desejada
    await ocorrencia(db, "P", agora - timedelta(minutes=30), [("1001", 6, "levou")])   # 13 quebras
    d = (await gerar(client, admin))["itens_compra"][0]["destinos"][0]
    assert (d["quantidade"], d["quebra"]) == (10, 1)


def test_pendentes_de_reposicao():
    d = lambda h: datetime(2026, 12, 20, h, tzinfo=timezone.utc)  # noqa: E731
    assert pendentes_de_reposicao([(d(8), 3)], []) == 3
    assert pendentes_de_reposicao([(d(8), 3)], [(d(7), 5)]) == 3            # envio antes da quebra não repõe
    assert pendentes_de_reposicao([(d(8), 3)], [(d(9), 2)]) == 1
    assert pendentes_de_reposicao([(d(8), 3), (d(10), 2)], [(d(9), 9)]) == 2  # a sobra não vale para a próxima
    assert pendentes_de_reposicao([(d(8), 13)], [(d(9), 10)], 10) == 0      # limitada à desejada


def destino(res, merc, codigo="1001"):
    return next((x["quantidade"] for i in res["itens_compra"] if i["produto_codigo"] == codigo
                 for x in i["destinos"] if x["mercadinho_id"] == merc), 0)


async def test_levado_depois_do_abastecimento_entra(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    agora = datetime.now(timezone.utc)
    await estoque("P", minimo=10, local=5)
    await levantamento(db, "P", agora - timedelta(hours=20), {})
    await envio(db, "P", 5, agora - timedelta(hours=10))
    assert destino(await gerar(client, admin), "P") == 0
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 3, "levou")])
    res = await gerar(client, admin)
    assert destino(res, "P") == 3 and res["geracao"]["resumo"]["unidades_quebra_ocorrencia"] == 3


async def test_finalizar_compra_nao_perde_quebra_que_nao_foi_comprada(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    agora = datetime.now(timezone.utc)
    for cod, local in (("1001", 5), ("2002", 10), ("3003", 10)):
        await estoque("P", minimo=10, local=local, codigo=cod)
    await levantamento(db, "P", agora - timedelta(hours=3), {})
    await ocorrencia(db, "P", agora - timedelta(hours=2), [("2002", 3, "levou")])
    res = await gerar(client, admin)
    assert destino(res, "P", "2002") == 3
    # outra ocorrência registrada com a lista já gerada; só o 1001 é comprado
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("3003", 4, "levou")])
    item = next(i for i in res["itens_compra"] if i["produto_codigo"] == "1001")
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin,
                          json={"quantidade_comprada": 5, "valor_real_unitario": 5, "sem_validade": True})
    assert r.status_code == 200, r.text
    assert (await client.post("/api/compras/finalizar", headers=admin, json={})).status_code == 201
    res = await gerar(client, admin)
    assert [destino(res, "P", c) for c in ("1001", "2002", "3003")] == [0, 3, 4]


async def test_reposta_pelo_central_nao_repete_com_planograma_novo(client, admin, cenario, db):  # noqa: F811
    estoque, central = cenario
    agora = datetime.now(timezone.utc)
    await estoque("P", minimo=10, local=10)
    await central(20)
    await levantamento(db, "P", agora - timedelta(hours=3), {})
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 2, "levou")])
    res = await gerar(client, admin)
    sep = res["separacoes"][0]["itens"][0]
    assert sep["quantidade"] == 2 and res["itens_compra"] == []
    await db.separacoes.update_one({"_id": sep["id"]}, {"$set": {"situacao": "separada"}})
    assert (await gerar(client, admin))["separacoes"] == []   # separada, ainda não enviada
    await db.separacoes.update_one({"_id": sep["id"]}, {"$set": {"situacao": "enviada", "enviado_em": datetime.now(timezone.utc)}})
    novo = datetime.now(timezone.utc)
    await db.mercadinhos.update_one({"_id": "P"}, {"$set": {"ultima_importacao_em": novo, "data_picklist": novo}})
    assert (await gerar(client, admin))["separacoes"] == []


async def test_lista_mostra_o_que_ficou_de_fora_e_o_motivo(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    agora = datetime.now(timezone.utc)
    await estoque("P", minimo=10, local=10)
    await estoque("P", minimo=0, local=0, codigo="2002")
    await db.estoque_mercadinho.update_one({"_id": "P-1001"}, {"$set": {"minimo_critico": 3}})
    await levantamento(db, "P", agora - timedelta(hours=5), {})
    await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 2, "levou"), ("2002", 1, "levou"), ("9999", 4, "levou")])
    await ocorrencia(db, "P", agora - timedelta(hours=6), [("1001", 5, "levou")])   # registrada agora, fato antes
    await ocorrencia(db, "P", agora - timedelta(hours=9), [("1001", 7, "levou")], criado_em=agora - timedelta(hours=8))
    await ocorrencia(db, "A", agora - timedelta(hours=1), [("1001", 6, "levou")])   # A sem levantamento
    await db.orcamentos.update_many({"itens.produto_codigo": "9999"}, {"$set": {"itens.2.produto_nome": "TESTE Bala"}})
    res = await gerar(client, admin)
    assert next(f for f in res["geracao"]["ocorrencias_fora"] if f["produto_codigo"] == "9999")["produto_nome"] == "TESTE Bala"
    fora = {(f["mercadinho_id"], f["produto_codigo"], f["motivo"], f["quantidade"]) for f in res["geracao"]["ocorrencias_fora"]}
    comuns = {("P", "2002", "par_zero", 1), ("P", "9999", "fora_planograma", 4),
              ("P", "1001", "antes_levantamento", 5), ("A", "1001", "sem_levantamento", 6)}
    assert fora == comuns and destino(res, "P") == 2
    assert res["geracao"]["resumo"]["unidades_ocorrencia_fora"] == 16
    assert {f["mercadinho_nome"] for f in res["geracao"]["ocorrencias_fora"]} == {"Mercadinho P", "Mercadinho A"}
    r = await client.post("/api/lista-compra/gerar", headers=admin, json={"modo": "critico"})
    fora = {(f["mercadinho_id"], f["produto_codigo"], f["motivo"], f["quantidade"]) for f in r.json()["geracao"]["ocorrencias_fora"]}
    assert ("P", "1001", "critico", 2) in fora


async def test_incluir_na_lista_o_que_ficou_de_fora(client, admin, cenario, db, criar_funcionario):  # noqa: F811
    estoque, central = cenario
    agora = datetime.now(timezone.utc)
    await estoque("P", minimo=10, local=6)                       # planograma pede 4 para o P
    await estoque("A", minimo=10, local=10)                      # A sem levantamento
    await levantamento(db, "P", agora - timedelta(hours=5), {})
    await ocorrencia(db, "A", agora - timedelta(hours=1), [("1001", 3, "levou"), ("9999", 2, "levou")])
    res = await gerar(client, admin)
    gid = res["geracao"]["id"]
    assert destino(res, "P") == 4 and destino(res, "A") == 0

    async def incluir(codigo, h=admin, **k):
        return await client.post("/api/lista-compra/ocorrencias-fora/incluir", headers=h, json={
            "geracao_id": gid, "mercadinho_id": "A", "produto_codigo": codigo, "motivo": "sem_levantamento", **k})
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await incluir("1001", h)).status_code == 403
    await central(1)                                             # 1 no central: o resto vai para a compra
    r = await incluir("1001")
    assert r.status_code == 200, r.text
    res = r.json()
    itens = [i for i in res["itens_compra"] if i["produto_codigo"] == "1001"]
    assert len(itens) == 1 and itens[0]["quantidade"] == 6       # soma no mesmo item: 4 do P + 2 do A
    assert destino(res, "P") == 4 and destino(res, "A") == 2
    assert [(m["mercadinho_id"], s["quantidade"]) for m in res["separacoes"] for s in m["itens"]] == [("A", 1)]
    f = next(x for x in res["geracao"]["ocorrencias_fora"] if x["produto_codigo"] == "1001")
    assert f["incluida_em"] and (f["do_central"], f["para_comprar"]) == (1, 2)
    assert (await incluir("1001")).status_code == 409            # não inclui duas vezes
    assert (await incluir("1001", motivo="critico")).status_code == 404
    # produto fora do planograma vira item novo e aparece no Comprar no mercado
    assert destino((await incluir("9999")).json(), "A", "9999") == 2
    assert "9999" in (await client.get("/api/compras/lista", headers=admin)).text
    # lista nova: o que não foi comprado nem separado volta para o aviso
    res = await gerar(client, admin)
    assert {(x["produto_codigo"], x["quantidade"]) for x in res["geracao"]["ocorrencias_fora"]} == {("1001", 3), ("9999", 2)}
    assert (await incluir("1001")).status_code == 409            # lista antiga
