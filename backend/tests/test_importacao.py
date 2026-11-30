"""Importação dos 3 arquivos do TouchPay: Picklist, Tabela de preços e Produtos a vencer."""
import json
from datetime import date, timedelta

import pytest

from app.routers.central import hoje

from . import touchpay

MERIDIAN = "144480 - TESTE MERIDIAN VALPARAISO"
LAGO = "155555 - TESTE LAGO SUL"
COCA = (4413, "7894900701517", "TESTE COCA ZERO 2L", "Bebidas")
NUTELLA = (694, "7898024395232 ", "TESTE NUTELLA 140G", "Doces e Guloseimas")  # código com espaço no fim (vem assim)


@pytest.fixture
async def mercs(client, admin):
    ids = {}
    for nome in ("TESTE Meridian", "TESTE Lago"):
        r = await client.post("/api/mercadinhos", headers=admin, json={"nome": nome})
        ids[nome] = r.json()["id"]
    return ids


async def enviar(client, h, etapa, tipo, conteudo, nome="arquivo.xlsx", **form):
    dados = {"tipo": tipo, **{k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in form.items()}}
    return await client.post(f"/api/importacao/{etapa}", headers=h, data=dados,
                             files={"arquivo": (nome, conteudo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


def pick(*itens, ponto=MERIDIAN):
    return touchpay.picklist({ponto: list(itens)})


async def test_sem_permissao(client, criar_funcionario):
    _, h = await criar_funcionario("comprador")
    r = await enviar(client, h, "previa", "picklist", pick((*COCA, 0, 3)))
    assert r.status_code == 403


async def test_tipos_dizem_de_onde_extrair(client, admin):
    t = (await client.get("/api/importacao/tipos", headers=admin)).json()
    assert t["picklist"]["onde"] == "TouchPay › Estoque › Picklist"
    assert t["precos"]["onde"] == "TouchPay › Vendas › Tabela de preço"
    assert t["validades"]["onde"] == "TouchPay › Estoque › Relatórios operacionais › Produtos a vencer"


async def test_picklist_pede_para_ligar_o_ponto_e_depois_reconhece_sozinho(client, admin, mercs, db):
    arq = pick((*COCA, 0, 3), (*NUTELLA, 2, 6))
    r = (await enviar(client, admin, "previa", "picklist", arq)).json()
    assert r["ok"] is False and "144480 - TESTE MERIDIAN VALPARAISO" in r["erros"][0]
    assert r["pontos"] == [{"codigo": "144480", "nome": "TESTE MERIDIAN VALPARAISO", "mercadinho_id": None,
                            "mercadinho_nome": None, "produtos": 2}]
    vinc = {"144480": mercs["TESTE Meridian"]}
    r = (await enviar(client, admin, "previa", "picklist", arq, vinculos=vinc)).json()
    assert r["ok"] is True
    assert r["pontos"][0]["resumo"] == {"produtos": 2, "novos_no_cadastro": 2, "unidades": 7, "com_necessidade": 2, "sairam": 0}
    assert await db.estoque_mercadinho.count_documents({}) == 0  # prévia não grava
    r = await enviar(client, admin, "confirmar", "picklist", arq, vinculos=vinc)
    assert r.status_code == 200, r.text
    m = await db.mercadinhos.find_one({"_id": mercs["TESTE Meridian"]})
    assert m["codigo_touchpay"] == "144480" and m["ultima_importacao_em"] and m["data_picklist"]
    e = await db.estoque_mercadinho.find_one({"produto_codigo": "7898024395232"})
    assert e["quantidade_pedida"] == 4 and e["estoque_local"] == 2 and e["estoque_desejado"] == 6
    assert e["categoria"] == "Doces e Guloseimas" and e["touchpay_id"] == "694" and e["is_test"] is True
    p = await db.produtos.find_one({"codigo": "7894900701517"})
    assert p["nome"] == "TESTE COCA ZERO 2L" and "preco_venda" not in p  # preço é de cada mercadinho
    aud = await db.auditoria.find_one({"acao": "importacao_confirmada"})
    assert aud["detalhes"]["tipo"] == "Picklist" and aud["detalhes"]["mercadinho"] == "TESTE Meridian"
    # da segunda vez, o ponto já está ligado
    r = (await enviar(client, admin, "previa", "picklist", pick((*COCA, 1, 3)))).json()
    assert r["ok"] and r["pontos"][0]["mercadinho_nome"] == "TESTE Meridian" and r["pontos"][0]["resumo"]["sairam"] == 1


async def test_novo_picklist_substitui_o_anterior(client, admin, mercs, db):
    vinc = {"144480": mercs["TESTE Meridian"]}
    await enviar(client, admin, "confirmar", "picklist", pick((*COCA, 0, 3), (*NUTELLA, 2, 6)), vinculos=vinc)
    await enviar(client, admin, "confirmar", "picklist", pick((*COCA, 1, 3)))
    nut = await db.estoque_mercadinho.find_one({"produto_codigo": "7898024395232"})
    assert nut["ativo"] is False and nut["quantidade_pedida"] == 0
    assert (await db.estoque_mercadinho.find_one({"produto_codigo": "7894900701517"}))["quantidade_pedida"] == 2


async def test_picklist_com_dois_pontos_ignora_o_consolidado(client, admin, mercs, db):
    await client.put(f"/api/mercadinhos/{mercs['TESTE Meridian']}", headers=admin, json={"codigo_touchpay": "144480"})
    await client.put(f"/api/mercadinhos/{mercs['TESTE Lago']}", headers=admin, json={"codigo_touchpay": "155555"})
    arq = touchpay.picklist({MERIDIAN: [(*COCA, 0, 3)], LAGO: [(*COCA, 1, 6)]})
    r = await enviar(client, admin, "confirmar", "picklist", arq)
    assert [p["mercadinho_nome"] for p in r.json()["pontos"]] == ["TESTE Meridian", "TESTE Lago"]
    q = {e["mercadinho_id"]: e["quantidade_pedida"] async for e in db.estoque_mercadinho.find()}
    assert q == {mercs["TESTE Meridian"]: 3, mercs["TESTE Lago"]: 5}
    assert await db.importacoes.count_documents({"tipo": "picklist"}) == 2


async def test_arquivo_errado_e_valor_invalido(client, admin, mercs):
    r = (await enviar(client, admin, "previa", "precos", pick((*COCA, 0, 3)))).json()
    assert r["ok"] is False and 'não parece ser "Tabela de preços"' in r["erros"][0] and "Preço" in r["erros"][0]
    arq = touchpay.precos([("789", "TESTE X", "Bebidas", "abc")])
    r = (await enviar(client, admin, "previa", "precos", arq, mercadinho_id=mercs["TESTE Lago"])).json()
    assert r["ok"] is False and 'linha 2: valor inválido em "Preço"' in r["erros"][0]
    r = await enviar(client, admin, "confirmar", "precos", arq, mercadinho_id=mercs["TESTE Lago"])
    assert r.status_code == 422 and "Nada foi importado" in r.json()["detail"]["mensagem"]


async def test_tabela_de_precos_e_de_cada_mercadinho(client, admin, mercs, db):
    r = (await enviar(client, admin, "previa", "precos", touchpay.precos([("7894900701517", "TESTE COCA", "Bebidas", 12.0)]))).json()
    assert r["ok"] is False and "Escolha de qual mercadinho" in r["erros"][0]
    for nome, preco in (("TESTE Meridian", 12.0), ("TESTE Lago", 13.5)):
        arq = touchpay.precos([("7894900701517", "TESTE COCA", "Bebidas", preco), ("7898024395232 ", "TESTE NUTELLA", "Doces", 25.9)])
        r = await enviar(client, admin, "confirmar", "precos", arq, mercadinho_id=mercs[nome])
        assert r.status_code == 200, r.text
    precos = {(p["mercadinho_id"], p["produto_codigo"]): p["preco_venda"] async for p in db.precos_mercadinho.find()}
    assert precos[(mercs["TESTE Meridian"], "7894900701517")] == 12.0
    assert precos[(mercs["TESTE Lago"], "7894900701517")] == 13.5
    assert (mercs["TESTE Lago"], "7898024395232") in precos  # espaço no fim do código é removido
    # nova tabela substitui a anterior daquele mercadinho
    await enviar(client, admin, "confirmar", "precos", touchpay.precos([("7894900701517", "TESTE COCA", "Bebidas", 14.0)]),
                 mercadinho_id=mercs["TESTE Lago"])
    assert await db.precos_mercadinho.count_documents({"mercadinho_id": mercs["TESTE Lago"]}) == 1
    assert await db.precos_mercadinho.count_documents({"mercadinho_id": mercs["TESTE Meridian"]}) == 2
    assert (await db.mercadinhos.find_one({"_id": mercs["TESTE Lago"]}))["ultima_tabela_precos_em"]


async def test_produtos_a_vencer(client, admin, mercs, db):
    await client.put(f"/api/mercadinhos/{mercs['TESTE Meridian']}", headers=admin, json={"codigo_touchpay": "144480"})
    d = lambda n: hoje() + timedelta(days=n)  # noqa: E731
    arq = touchpay.validades([(MERIDIAN, 4413, "7894900701517", "TESTE COCA", "Bebidas", 3, d(-2)),
                              (MERIDIAN, 694, "7898024395232", "TESTE NUTELLA", "Doces", 6, d(10)),
                              (MERIDIAN, 694, "7898024395232", "TESTE NUTELLA", "Doces", 2, d(200))])
    r = (await enviar(client, admin, "previa", "validades", arq)).json()
    assert r["ok"], r
    assert r["pontos"][0]["resumo"] == {"produtos": 2, "novos_no_cadastro": 2, "linhas": 3, "vencidos": 1, "vencendo": 1}
    await enviar(client, admin, "confirmar", "validades", arq)
    vals = [v async for v in db.validades_mercadinho.find().sort("validade", 1)]
    assert [v["quantidade"] for v in vals] == [3, 6, 2] and vals[0]["validade"] == d(-2).isoformat()
    assert all(v["mercadinho_id"] == mercs["TESTE Meridian"] for v in vals)


async def test_lista_de_compra_usa_picklist_e_tabela_de_precos(client, admin, mercs, db):
    vinc = {"144480": mercs["TESTE Meridian"]}
    await enviar(client, admin, "confirmar", "picklist", pick((*COCA, 0, 3), (*NUTELLA, 6, 6)), vinculos=vinc)
    await enviar(client, admin, "confirmar", "precos", touchpay.precos([("7894900701517", "TESTE COCA", "Bebidas", 12.0)]),
                 mercadinho_id=mercs["TESTE Meridian"])
    res = (await client.post("/api/lista-compra/gerar", headers=admin)).json()
    assert len(res["itens_compra"]) == 1  # Nutella: quantidade 0 no picklist
    item = res["itens_compra"][0]
    assert item["produto_codigo"] == "7894900701517" and item["quantidade"] == 3
    assert item["preco_venda"] == 12.0 and item["preco_compra"] == 7.2  # 12 / 100 * 60


async def test_codigo_touchpay_no_cadastro_de_mercadinho(client, admin, mercs):
    r = await client.put(f"/api/mercadinhos/{mercs['TESTE Meridian']}", headers=admin, json={"codigo_touchpay": "144480"})
    assert r.json()["codigo_touchpay"] == "144480"
    r = await client.put(f"/api/mercadinhos/{mercs['TESTE Lago']}", headers=admin, json={"codigo_touchpay": "144480"})
    assert r.status_code == 409
    r = await client.put(f"/api/mercadinhos/{mercs['TESTE Lago']}", headers=admin, json={"codigo_touchpay": "abc"})
    assert r.status_code == 422
    r = await client.post("/api/importacao/previa", headers=admin, data={"tipo": "picklist", "vinculos": "{}"},
                          files={"arquivo": ("x.xlsx", pick((*COCA, 0, 3), ponto=MERIDIAN), "application/octet-stream")})
    assert r.json()["pontos"][0]["mercadinho_nome"] == "TESTE Meridian"
    lista = (await client.get("/api/importacao/mercadinhos", headers=admin)).json()
    assert {m["nome"]: m.get("codigo_touchpay") for m in lista}["TESTE Meridian"] == "144480"


async def test_nao_liga_mercadinho_que_ja_tem_outro_ponto(client, admin, mercs):
    await client.put(f"/api/mercadinhos/{mercs['TESTE Lago']}", headers=admin, json={"codigo_touchpay": "155555"})
    r = (await enviar(client, admin, "previa", "picklist", pick((*COCA, 0, 3)), vinculos={"144480": mercs["TESTE Lago"]})).json()
    assert r["ok"] is False and "já está ligado ao ponto 155555" in r["erros"][0]


def test_ponto_de_venda():
    from app.routers.importacao import ponto_de_venda
    assert ponto_de_venda("144480 - MERIDIAN VALPARAISO 26069") == {"codigo": "144480", "nome": "MERIDIAN VALPARAISO 26069"}
    assert ponto_de_venda(None) is None
    assert date  # noqa
