from datetime import date, timedelta

import pytest

from app.calculos import custo_de_compra, custo_medio, valor
from app.routers.central import hoje, situacao_validade


@pytest.fixture
async def produtos(db):
    await db.produtos.insert_many([
        {"_id": "p1", "codigo": "1001", "nome": "TESTE Coca 350ml", "codigo_barras": "789001", "preco_venda": 15.99,
         "preco_compra": None, "is_test": True},
        {"_id": "p2", "codigo": "1002", "nome": "TESTE Pipoca", "codigo_barras": "789002", "preco_venda": 4.5,
         "preco_compra": 2.1, "is_test": True},
    ])


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


async def entrar(client, h, codigo="1001", qtd=10, validade=None, custo=9.59, motivo="Saldo inicial"):
    corpo = {"produto_codigo": codigo, "quantidade": qtd, "custo_unitario": custo, "motivo": motivo}
    if validade:
        corpo["validade"] = validade
    return await client.post("/api/central/entradas", headers=h, json=corpo)


# ---- cálculo de custo -------------------------------------------------------------

def test_custo_pelo_percentual_quando_nao_ha_custo_registrado():
    assert custo_de_compra(None, 15.99, 60) == (9.59, "percentual")
    assert custo_de_compra(0, 15.99, 50) == (8.0, "percentual")


def test_custo_registrado_tem_prioridade():
    assert custo_de_compra(2.1, 4.5, 60) == (2.1, "registrado")
    assert custo_de_compra(None, None, 60) == (None, "sem_preco")


def test_custo_medio_e_valor():
    assert custo_medio(10, 9.0, 10, 10.0) == 9.5
    assert custo_medio(3, 1.0, 1, 2.0) == 1.25
    assert valor(-3, 9.59) == 28.77


def test_situacao_validade():
    ref = date(2026, 12, 1)
    assert situacao_validade(None, 30, ref) == ("sem_validade", None)
    assert situacao_validade("2026-11-30", 30, ref) == ("vencido", -1)
    assert situacao_validade("2026-12-31", 30, ref) == ("alerta", 30)
    assert situacao_validade("2027-01-01", 30, ref) == ("ok", 31)
    assert situacao_validade("2027-01-01", 40, ref) == ("alerta", 31)


async def test_busca_sugere_custo_pelo_percentual(client, admin, produtos):
    r = await client.get("/api/central/produtos", headers=admin, params={"busca": "teste"})
    por = {p["codigo"]: p for p in r.json()}
    assert por["1001"]["custo_sugerido"] == 9.59 and por["1001"]["origem_custo"] == "percentual"
    assert por["1002"]["custo_sugerido"] == 2.1 and por["1002"]["origem_custo"] == "registrado"
    await client.put("/api/parametros", headers=admin, json={"percentual_custo": 50})
    r = await client.get("/api/central/produtos", headers=admin, params={"busca": "789001"})
    assert r.json()[0]["custo_sugerido"] == 8.0


# ---- entrada manual ---------------------------------------------------------------

async def test_entrada_manual_cria_lote_e_movimentacao(client, admin, produtos, db):
    r = await entrar(client, admin, validade=dia(90))
    assert r.status_code == 201, r.text
    lote = r.json()["lote"]
    assert lote["quantidade"] == 10 and lote["custo_unitario"] == 9.59 and lote["validade"] == dia(90)
    mov = await db.movimentacoes_central.find_one({})
    assert mov["tipo"] == "entrada_manual" and mov["quantidade"] == 10 and mov["valor_total"] == 95.9
    assert mov["origem"] == "Lançamento manual" and mov["destino"] == "Estoque central"
    assert mov["motivo"] == "Saldo inicial" and mov["lote_id"] == lote["id"]
    assert mov["funcionario_nome"] == "Admin Teste" and mov["data"]
    assert mov["is_test"] is True and (await db.lotes_central.find_one({}))["is_test"] is True
    assert await db.auditoria.find_one({"acao": "central_entrada"})


async def test_entrada_exige_custo_e_quantidade_inteira_e_motivo_e_opcional(client, admin, produtos, db):
    r = await entrar(client, admin, motivo="  ")  # 04/12/2026: motivo não é obrigatório
    assert r.status_code == 201 and r.json()["movimentacao"]["motivo"] is None
    assert (await entrar(client, admin, custo=0)).status_code == 422
    assert (await entrar(client, admin, qtd=0)).status_code == 422
    assert (await entrar(client, admin, qtd=1.5)).status_code == 422
    assert (await entrar(client, admin, codigo="9999")).status_code == 422
    assert await db.lotes_central.count_documents({}) == 1  # só a entrada sem motivo


async def test_mesmo_produto_soma_no_lote_com_custo_medio(client, admin, produtos, db):
    await entrar(client, admin, qtd=10, validade=dia(60), custo=9.0)
    r = await entrar(client, admin, qtd=10, validade=dia(60), custo=10.0)
    assert r.json()["somou_em_lote_existente"] is True
    assert await db.lotes_central.count_documents({}) == 1
    lote = await db.lotes_central.find_one({})
    assert lote["quantidade"] == 20 and lote["custo_unitario"] == 9.5
    movs = [m async for m in db.movimentacoes_central.find({}).sort("data", 1)]
    assert [m["custo_unitario"] for m in movs] == [9.0, 10.0], "cada movimentação guarda o custo real da entrada"


async def test_um_lote_so_por_produto_fica_a_validade_mais_antiga(client, admin, produtos, db):
    await entrar(client, admin, qtd=10, validade=dia(120))
    r = await entrar(client, admin, qtd=5, validade=dia(60))
    assert r.json()["somou_em_lote_existente"] is True and r.json()["lote"]["validade"] == dia(60)
    r = await entrar(client, admin, qtd=5, validade=dia(200))
    assert r.json()["lote"]["validade"] == dia(60) and r.json()["lote"]["quantidade"] == 20
    assert await db.lotes_central.count_documents({}) == 1
    mov = await db.movimentacoes_central.find_one({}, sort=[("data", -1)])
    assert mov["validade"] == dia(200), "o histórico guarda a validade que realmente entrou"
    s = (await client.get("/api/central/saldo", headers=admin)).json()
    assert s["produtos"][0]["lotes"][0]["validades_posteriores"] == [dia(120), dia(200)]


async def test_sem_validade_mais_com_validade_fica_a_data(client, admin, produtos, db):
    await entrar(client, admin, qtd=2)
    r = await entrar(client, admin, qtd=3, validade=dia(45))
    assert r.json()["lote"]["validade"] == dia(45)


async def test_produto_sem_validade(client, admin, produtos, db):
    await entrar(client, admin, codigo="1002", qtd=4, custo=2.1)
    await entrar(client, admin, codigo="1002", qtd=6, custo=2.1)
    lotes = [l async for l in db.lotes_central.find({"produto_codigo": "1002"})]
    assert len(lotes) == 1 and lotes[0]["validade"] is None and lotes[0]["quantidade"] == 10


# ---- ajustes ----------------------------------------------------------------------

async def test_ajuste_para_mais_e_para_menos(client, admin, produtos, db):
    lote = (await entrar(client, admin, qtd=10, validade=dia(60))).json()["lote"]
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade": 3, "motivo": "Contagem"})
    assert r.status_code == 201 and r.json()["lote"]["quantidade"] == 13
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade": -5, "motivo": "Quebra"})
    assert r.json()["lote"]["quantidade"] == 8
    m = r.json()["movimentacao"]
    assert m["tipo"] == "ajuste_saida" and m["quantidade"] == 5 and m["valor_total"] == 47.95
    assert m["origem"] == "Estoque central" and m["destino"] == "Ajuste manual" and m["motivo"] == "Quebra"


async def test_ajuste_nao_deixa_lote_negativo_e_motivo_e_opcional(client, admin, produtos, db):
    lote = (await entrar(client, admin, qtd=2, validade=dia(60))).json()["lote"]
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade": -3, "motivo": "x"})
    assert r.status_code == 422 and "negativo" in r.json()["detail"]
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade": -1})
    assert r.status_code == 201 and r.json()["movimentacao"]["motivo"] is None
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade": 0, "motivo": "x"})
    assert r.status_code == 422
    assert (await db.lotes_central.find_one({}))["quantidade"] == 1


async def test_ajuste_pela_quantidade_que_ficou_aceita_zero(client, admin, produtos, db):
    """04/12/2026: a tela informa quanto ficou no lote; 0 zera o lote."""
    lote = (await entrar(client, admin, qtd=10, validade=dia(60))).json()["lote"]
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade_final": 12, "motivo": "Contagem"})
    assert r.status_code == 201 and r.json()["lote"]["quantidade"] == 12 and r.json()["movimentacao"]["tipo"] == "ajuste_entrada"
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade_final": 12, "motivo": "x"})
    assert r.status_code == 422 and "já tem 12" in r.json()["detail"]
    assert (await client.post("/api/central/ajustes", headers=admin,
                              json={"lote_id": lote["id"], "quantidade_final": -1, "motivo": "x"})).status_code == 422
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade_final": 0, "motivo": "Quebra"})
    assert r.status_code == 201 and r.json()["lote"]["quantidade"] == 0
    m = r.json()["movimentacao"]
    assert m["tipo"] == "ajuste_saida" and m["quantidade"] == 12 and m["motivo"] == "Quebra"


async def test_lote_zerado_some_do_saldo_e_nova_entrada_cria_lote_novo(client, admin, produtos, db):
    lote = (await entrar(client, admin, qtd=2, validade=dia(60))).json()["lote"]
    await client.post("/api/central/ajustes", headers=admin, json={"lote_id": lote["id"], "quantidade": -2, "motivo": "Perda"})
    s = (await client.get("/api/central/saldo", headers=admin)).json()
    assert s["produtos"] == []
    r = await entrar(client, admin, qtd=1, validade=dia(60), custo=12.0)
    assert r.json()["somou_em_lote_existente"] is False
    assert r.json()["lote"]["custo_unitario"] == 12.0


# ---- saldo por lote ---------------------------------------------------------------

async def test_saldo_por_produto_e_por_lote_com_destaque_de_validade(client, admin, produtos, db):
    await db.produtos.insert_one({"_id": "p3", "codigo": "1003", "nome": "TESTE Água", "preco_venda": 3.0, "is_test": True})
    await entrar(client, admin, qtd=10, validade=dia(10), custo=9.0)
    await entrar(client, admin, codigo="1003", qtd=1, validade=dia(-2), custo=1.0)
    await entrar(client, admin, codigo="1002", qtd=5, custo=2.0)
    s = (await client.get("/api/central/saldo", headers=admin)).json()
    assert s["prazo_alerta_dias"] == 30
    agua, coca, pipoca = s["produtos"]
    assert agua["situacao"] == "vencido" and agua["lotes"][0]["dias_para_vencer"] == -2
    assert coca["situacao"] == "alerta" and coca["lotes"][0]["dias_para_vencer"] == 10 and coca["valor_total"] == 90
    assert pipoca["situacao"] == "sem_validade" and pipoca["lotes"][0]["validade"] is None
    assert s["total_unidades"] == 16
    so = (await client.get("/api/central/saldo", headers=admin, params={"so_alerta": True})).json()
    assert [p["produto_codigo"] for p in so["produtos"]] == ["1003", "1001"]


async def test_filtro_todos_mostra_produtos_do_central_sem_saldo(client, admin, produtos, db):
    await db.produtos_central.insert_many([
        {"_id": "c1", "produto_codigo": "1001", "nome": "TESTE Coca 350ml", "ativo": True, "is_test": True},
        {"_id": "c2", "produto_codigo": "1002", "nome": "TESTE Pipoca", "ativo": True, "is_test": True},
        {"_id": "c3", "produto_codigo": "1009", "nome": "TESTE Excluído", "ativo": False, "is_test": True},
    ])
    await entrar(client, admin, qtd=4, validade=dia(60))
    s = (await client.get("/api/central/saldo", headers=admin)).json()
    assert [p["produto_codigo"] for p in s["produtos"]] == ["1001"]
    t = (await client.get("/api/central/saldo", headers=admin, params={"todos": True})).json()
    assert [p["produto_codigo"] for p in t["produtos"]] == ["1001", "1002"]  # sem saldo por último; inativo fora
    pipoca = t["produtos"][1]
    assert pipoca["quantidade"] == 0 and pipoca["situacao"] == "sem_saldo" and pipoca["lotes"] == []
    assert t["total_unidades"] == 4
    b = (await client.get("/api/central/saldo", headers=admin, params={"todos": True, "busca": "pipo"})).json()
    assert [p["produto_codigo"] for p in b["produtos"]] == ["1002"]


async def test_prazo_de_40_dias_muda_o_destaque(client, admin, produtos):
    await entrar(client, admin, qtd=1, validade=dia(35))
    s = (await client.get("/api/central/saldo", headers=admin)).json()
    assert s["produtos"][0]["lotes"][0]["situacao"] == "ok"
    await client.put("/api/parametros", headers=admin, json={"prazo_alerta_validade_dias": 40})
    s = (await client.get("/api/central/saldo", headers=admin)).json()
    assert s["produtos"][0]["lotes"][0]["situacao"] == "alerta"


# ---- histórico --------------------------------------------------------------------

async def test_historico_grava_funcionario_e_filtra(client, admin, produtos, criar_funcionario):
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["estoque_central"]})
    func, token = await criar_funcionario("operador_mercadinho", login="central1", nome="Operador Central Teste")
    await entrar(client, admin, qtd=10, validade=dia(60))
    r = await entrar(client, token, codigo="1002", qtd=3, custo=2.1, motivo="Ajuste de contagem")
    lote = r.json()["lote"]
    await client.post("/api/central/ajustes", headers=token, json={"lote_id": lote["id"], "quantidade": -1, "motivo": "Quebra"})
    h = (await client.get("/api/central/historico", headers=admin)).json()
    assert h["total"] == 3
    assert [i["funcionario_nome"] for i in h["itens"]] == ["Operador Central Teste", "Operador Central Teste", "Admin Teste"]
    campos = {"tipo", "produto_codigo", "produto_nome", "lote_id", "quantidade", "custo_unitario", "valor_total",
              "origem", "destino", "funcionario_nome", "data", "motivo", "validade"}
    assert campos <= set(h["itens"][0])
    f = (await client.get("/api/central/historico", headers=admin, params={"funcionario_id": func["id"]})).json()
    assert f["total"] == 2
    f = (await client.get("/api/central/historico", headers=admin, params={"tipo": "ajuste_saida"})).json()
    assert f["total"] == 1 and f["itens"][0]["motivo"] == "Quebra"
    f = (await client.get("/api/central/historico", headers=admin, params={"produto_codigo": "1001"})).json()
    assert f["total"] == 1
    hj = hoje().isoformat()
    f = (await client.get("/api/central/historico", headers=admin, params={"de": hj, "ate": hj})).json()
    assert f["total"] == 3
    f = (await client.get("/api/central/historico", headers=admin, params={"ate": dia(-1)})).json()
    assert f["total"] == 0


async def test_estoque_central_exige_permissao(client, produtos, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    assert (await entrar(client, token)).status_code == 403
    assert (await client.get("/api/central/saldo", headers=token)).status_code == 403
    assert (await client.get("/api/central/historico", headers=token)).status_code == 403


# ---- verificação de validade ------------------------------------------------------

async def test_alertas_usam_o_prazo_dos_parametros(client, admin, produtos, db):
    await db.produtos.insert_one({"_id": "p3", "codigo": "1003", "nome": "TESTE Água", "preco_venda": 3.0, "is_test": True})
    await entrar(client, admin, qtd=1, validade=dia(-1))
    await entrar(client, admin, codigo="1003", qtd=2, validade=dia(35), custo=1.0)
    await entrar(client, admin, codigo="1002", qtd=2, custo=2.0)
    a = (await client.get("/api/central/alertas", headers=admin)).json()
    assert [i["produto_codigo"] for i in a["vencidos"]] == ["1001"] and a["vencendo"] == []
    await client.put("/api/parametros", headers=admin, json={"prazo_alerta_validade_dias": 40})
    a = (await client.get("/api/central/alertas", headers=admin)).json()
    assert a["prazo_alerta_dias"] == 40 and [i["produto_codigo"] for i in a["vencendo"]] == ["1003"]


async def test_alterar_validade_depois_de_conferir(client, admin, produtos, db):
    lote = (await entrar(client, admin, qtd=10, validade=dia(-1))).json()["lote"]
    await entrar(client, admin, qtd=5, validade=dia(90))
    url = f"/api/central/lotes/{lote['id']}/validade"
    r = await client.put(url, headers=admin, json={"validade": dia(90), "motivo": "Vencidos retirados"})
    assert r.status_code == 422 and "Confirme" in r.json()["detail"]
    r = await client.put(url, headers=admin, json={"validade": dia(-5), "motivo": "x", "conferido_sem_vencidos": True})
    assert r.status_code == 422 and "já passou" in r.json()["detail"]
    r = await client.put(url, headers=admin, json={"validade": dia(90), "motivo": "Vencidos retirados", "conferido_sem_vencidos": True})
    assert r.status_code == 200 and r.json()["lote"]["validade"] == dia(90)
    assert (await client.get("/api/central/alertas", headers=admin)).json()["vencidos"] == []
    m = await db.movimentacoes_central.find_one({"tipo": "validade_alterada"})
    r = await client.put(url, headers=admin, json={"validade": dia(120), "motivo": " ", "conferido_sem_vencidos": True})
    assert r.status_code == 200  # motivo opcional desde 04/12/2026
    assert m["validade_anterior"] == dia(-1) and m["validade"] == dia(90) and m["quantidade"] == 0
    assert m["motivo"] == "Vencidos retirados" and m["funcionario_nome"] == "Admin Teste"
    assert await db.auditoria.find_one({"acao": "central_validade_alterada"})
    r = await client.put(url, headers=admin, json={"validade": dia(120), "motivo": "x", "conferido_sem_vencidos": True})
    assert r.status_code == 422 and "igual" in r.json()["detail"]
