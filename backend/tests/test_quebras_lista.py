"""Finalizar compra por mercadinho, quebras somadas na lista e aviso de produto acabando (05/12/2026)."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.config import settings
from app.quebras import corte

from .test_lista_compra import cenario, gerar  # noqa: F401

FUSO = ZoneInfo(settings.fuso)


async def levantamento(db, merc, fechado_em, faltas, aid=None):
    aid = aid or f"lev-{merc}-{fechado_em.isoformat()}"
    await db.acertos.insert_one({"_id": aid, "local": "mercadinho", "mercadinho_id": merc, "situacao": "fechado",
                                 "fechado_em": fechado_em, "numero": 1, "is_test": True})
    for codigo, q in faltas.items():
        await db.acerto_itens.insert_one({"_id": f"{aid}-{codigo}", "acerto_id": aid, "produto_codigo": codigo,
                                          "diferenca": -q, "is_test": True})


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
    r = await client.post("/api/compras/finalizar", headers=admin, json={"mercadinho_id": "P"})
    assert r.status_code == 201, r.text
    await db.finalizacoes_compra.update_one({"_id": r.json()["id"]}, {"$set": {"finalizada_em": ontem.astimezone(timezone.utc)}})
    hoje_cedo = datetime.now(FUSO).replace(hour=0, minute=0, second=1, microsecond=0)
    await levantamento(db, "P", ontem.astimezone(timezone.utc) + timedelta(minutes=10), {"1001": 7}, aid="lev-ontem")  # antes do corte
    await db.acertos.update_one({"_id": "lev-antes"}, {"$set": {"fechado_em": hoje_cedo.astimezone(timezone.utc)}})
    res = await gerar(client, admin)
    d = res["itens_compra"][0]["destinos"][0]
    assert d["quantidade"] == 8 and d["quebra"] == 3   # 5 do planograma + 3 de quebra
    assert res["geracao"]["resumo"]["unidades_quebra"] == 3
    # levantamento ainda aberto não conta
    await db.acertos.insert_one({"_id": "lev-aberto", "local": "mercadinho", "mercadinho_id": "P", "situacao": "aberto", "is_test": True})
    await db.acerto_itens.insert_one({"_id": "x", "acerto_id": "lev-aberto", "produto_codigo": "1001", "diferenca": -4, "is_test": True})
    assert (await gerar(client, admin))["itens_compra"][0]["quantidade"] == 8
    fins = (await client.get("/api/compras/finalizacoes", headers=admin)).json()
    p = next(f for f in fins if f["mercadinho_id"] == "P")
    assert p["finalizada_por_nome"] and p["quebras_desde"]
    assert next(f for f in fins if f["mercadinho_id"] == "A")["finalizada_em"] is None
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.post("/api/compras/finalizar", headers=h, json={"mercadinho_id": "P"})).status_code == 403
    assert (await client.post("/api/compras/finalizar", headers=admin, json={"mercadinho_id": "nao"})).status_code == 404


async def test_quebra_sem_pedido_do_planograma_tambem_entra(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    await estoque("A", minimo=6, local=6)    # planograma não pede nada
    r = await client.post("/api/compras/finalizar", headers=admin, json={"mercadinho_id": "A"})
    await db.finalizacoes_compra.update_one({"_id": r.json()["id"]}, {"$set": {"finalizada_em": datetime.now(timezone.utc) - timedelta(days=2)}})
    await levantamento(db, "A", datetime.now(timezone.utc), {"1001": 2})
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
