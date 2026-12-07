"""Desempenho na pesquisa: tempo de conferência por funcionário (pedido 07/12/2026)."""
from datetime import datetime, timedelta, timezone

from .test_cobranca import base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401
from .test_pesquisa import acao, pegar

UTC = timezone.utc


def em(dia: int, hora: int, minuto: int = 0) -> datetime:
    """Horário de Brasília (UTC-3) em dezembro/2026, gravado em UTC como o Mongo guarda."""
    return datetime(2026, 12, dia, hora + 3, minuto, tzinfo=UTC).replace(tzinfo=None)


def ev(tipo, quando, por="op1", nome="Ana"):
    return {"tipo": tipo, "nome": tipo, "em": quando, "por_id": por, "por_nome": nome}


async def dia(db, pid, eventos, situacao="terminado", merc="Primavera", conferido="2026-12-01", ocorrencias=0):
    await db.pesquisa_dias.insert_one({
        "_id": pid, "mercadinho_id": merc[0], "mercadinho_nome": merc, "dia": conferido, "situacao": situacao,
        "eventos": eventos, "termino": eventos[-1]["em"], "is_test": True})
    for i in range(ocorrencias):
        await db.ocorrencias.insert_one({"_id": f"{pid}-oc{i}", "pesquisa_id": pid, "situacao": "aberta", "is_test": True})


async def montar(db):
    # Ana, 08/12: 2 h de trabalho, 4 ocorrências (30 min cada), almoço de 1h30 (longo), pausa de expediente não conta
    await dia(db, "c1", [ev("pegou", em(8, 8)), ev("saiu_almoco", em(8, 9)), ev("voltou_almoco", em(8, 10, 30)),
                         ev("fim_expediente", em(8, 11)), ev("inicio_expediente", em(8, 14)), ev("terminou", em(8, 14, 30))],
              ocorrencias=4)
    # Ana, 09/12: 1 h, 1 ocorrência (60 min cada), almoço de 40 min
    await dia(db, "c2", [ev("pegou", em(9, 8)), ev("saiu_almoco", em(9, 8, 30)), ev("voltou_almoco", em(9, 9, 10)),
                         ev("terminou", em(9, 9, 40))], merc="Bosque", ocorrencias=1)
    # Bruno, 08/12: 50 min, 10 ocorrências (5 min cada)
    await dia(db, "c3", [ev("pegou", em(8, 13, 0), "op2", "Bruno"), ev("terminou", em(8, 13, 50), "op2", "Bruno")],
              conferido="2026-12-02", ocorrencias=10)
    # Bruno, 08/12: pegou e não houve quebra (20 min, sem ocorrência): fica fora do ranking
    await dia(db, "c4", [ev("pegou", em(8, 14), "op2", "Bruno"), ev("sem_quebra", em(8, 14, 20), "op2", "Bruno")],
              situacao="sem_quebra", conferido="2026-12-03")
    # Bruno: "Não houve quebra" direto, sem pegar
    await dia(db, "c5", [ev("sem_quebra", em(9, 7), "op2", "Bruno")], situacao="sem_quebra", conferido="2026-12-04")
    # antes de 07/12 não entra (mesmo com o dia conferido depois)
    await dia(db, "c6", [ev("pegou", em(6, 8)), ev("terminou", em(6, 9))], conferido="2026-12-05", ocorrencias=1)
    # ainda em andamento não entra
    await db.pesquisa_dias.insert_one({"_id": "c7", "mercadinho_id": "P", "mercadinho_nome": "Primavera", "dia": "2026-12-06",
                                       "situacao": "em_andamento", "eventos": [ev("pegou", em(9, 10))], "termino": None})


async def test_metricas_ranking_e_almoco(client, admin, db):
    await montar(db)
    r = await client.get("/api/pesquisa-desempenho", headers=admin)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["desde"] == "2026-12-07"
    conf = {c["id"]: c for c in d["conferencias"]}
    assert set(conf) == {"c1", "c2", "c3", "c4", "c5"}

    c1 = conf["c1"]
    assert c1["minutos"] == 120 and c1["ocorrencias"] == 4 and c1["minutos_por_ocorrencia"] == 30
    assert c1["almoco_minutos_no_dia"] == 90 and c1["almoco_longo"] is True
    assert c1["data"] == "2026-12-08" and c1["dia_conferido"] == "2026-12-01"
    assert conf["c2"]["almoco_minutos_no_dia"] == 40 and conf["c2"]["almoco_longo"] is False
    assert conf["c4"]["minutos"] == 20 and conf["c4"]["minutos_por_ocorrencia"] is None
    assert conf["c5"]["minutos"] is None and conf["c5"]["direto"] is True

    # ranking só com ocorrência, pelo tempo por ocorrência
    assert [c["id"] for c in d["mais_rapidas"]] == ["c3", "c1", "c2"]
    assert [c["id"] for c in d["mais_demoradas"]] == ["c2", "c1", "c3"]

    f = {x["operador_nome"]: x for x in d["funcionarios"]}
    assert f["Ana"] == {"operador_id": "op1", "operador_nome": "Ana", "conferencias": 2, "ocorrencias": 5, "minutos": 180,
                        "dias_trabalhados": 2, "dias_almoco_longo": 1, "media_por_conferencia": 90,
                        "media_por_dia": 90, "media_por_ocorrencia": 36.0}
    # Bruno: 70 min em 2 conferências medidas no mesmo dia; por ocorrência só conta a que teve ocorrência
    assert f["Bruno"]["conferencias"] == 3 and f["Bruno"]["minutos"] == 70 and f["Bruno"]["dias_trabalhados"] == 1
    assert f["Bruno"]["media_por_conferencia"] == 35 and f["Bruno"]["media_por_dia"] == 70
    assert f["Bruno"]["media_por_ocorrencia"] == 5.0
    assert [x["operador_nome"] for x in d["funcionarios"]] == ["Bruno", "Ana"]  # mais rápido primeiro


async def test_filtros(client, admin, db):
    await montar(db)
    d = (await client.get("/api/pesquisa-desempenho?de=2026-12-09&ate=2026-12-09", headers=admin)).json()
    assert {c["id"] for c in d["conferencias"]} == {"c2", "c5"}
    d = (await client.get("/api/pesquisa-desempenho?operador_id=op1", headers=admin)).json()
    assert {c["id"] for c in d["conferencias"]} == {"c1", "c2"}
    assert {o["nome"] for o in d["operadores"]} == {"Ana", "Bruno"}  # a lista de funcionários continua completa
    # antes de 07/12 não dá para medir: o filtro começa em 07/12
    d = (await client.get("/api/pesquisa-desempenho?de=2026-12-01", headers=admin)).json()
    assert d["de"] == "2026-12-07" and "c6" not in {c["id"] for c in d["conferencias"]}


async def test_almoco_somado_no_dia(client, admin, db):
    # duas conferências no mesmo dia, 35 + 30 min de almoço = 65 min: passa de 1 hora
    await dia(db, "a1", [ev("pegou", em(8, 8)), ev("saiu_almoco", em(8, 9)), ev("voltou_almoco", em(8, 9, 35)),
                         ev("terminou", em(8, 10))], ocorrencias=1)
    await dia(db, "a2", [ev("pegou", em(8, 10, 5)), ev("saiu_almoco", em(8, 11)), ev("voltou_almoco", em(8, 11, 30)),
                         ev("terminou", em(8, 12))], merc="Bosque", ocorrencias=1)
    d = (await client.get("/api/pesquisa-desempenho", headers=admin)).json()
    assert all(c["almoco_minutos_no_dia"] == 65 and c["almoco_longo"] for c in d["conferencias"])
    assert d["funcionarios"][0]["dias_almoco_longo"] == 1


async def test_reaberto_conta_so_a_ultima_vez(client, admin, db):
    await dia(db, "r1", [ev("pegou", em(8, 8)), ev("terminou", em(8, 9)), ev("reaberto", em(8, 10), "adm", "Admin"),
                         ev("pegou", em(8, 11), "op2", "Bruno"), ev("terminou", em(8, 11, 15), "op2", "Bruno")], ocorrencias=3)
    c = (await client.get("/api/pesquisa-desempenho", headers=admin)).json()["conferencias"][0]
    assert c["operador_nome"] == "Bruno" and c["minutos"] == 15 and c["minutos_por_ocorrencia"] == 5


async def test_fluxo_real_entra_na_metrica(client, admin, base):
    p = await pegar(client, admin)
    await acao(client, admin, p["id"], "terminar")
    d = (await client.get("/api/pesquisa-desempenho", headers=admin)).json()
    c = next(c for c in d["conferencias"] if c["id"] == p["id"])
    assert c["operador_nome"] == "Admin Teste" and c["minutos"] == 0 and c["ocorrencias"] == 0


async def test_so_administrador(client, db, criar_funcionario):
    todas = list((await db.perfis.find_one({"_id": "administrador"}))["permissoes"])
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": todas}})
    _, h = await criar_funcionario("operador_mercadinho")
    r = await client.get("/api/pesquisa-desempenho", headers=h)
    assert r.status_code == 403 and "administrador" in r.json()["detail"]
