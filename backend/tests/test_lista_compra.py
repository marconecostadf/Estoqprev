from datetime import datetime, timedelta, timezone

import pytest

from app.routers.central import hoje

AGORA = datetime.now(timezone.utc)


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


@pytest.fixture
async def cenario(db):
    """Mercadinhos P (prioritário), A e B, todos com Excel importado há 1 dia."""
    excel = AGORA - timedelta(days=1)
    await db.mercadinhos.insert_many([
        {"_id": "P", "nome": "Mercadinho P", "prioritario": True, "ativo": True, "ultima_importacao_em": excel, "is_test": True},
        {"_id": "A", "nome": "Mercadinho A", "prioritario": False, "ativo": True, "ultima_importacao_em": excel, "is_test": True},
        {"_id": "B", "nome": "Mercadinho B", "prioritario": False, "ativo": True, "ultima_importacao_em": excel, "is_test": True},
    ])
    await db.produtos.insert_one({"_id": "p1", "codigo": "1001", "nome": "TESTE Coca", "preco_venda": 15.99, "is_test": True})

    async def estoque(merc, minimo, local, codigo="1001", ativo=True, preco_compra=None, preco_venda=15.99):
        """Simula o picklist do TouchPay (Quantidade = desejada − atual) e a tabela de preços do mercadinho."""
        await db.estoque_mercadinho.insert_one({
            "_id": f"{merc}-{codigo}", "mercadinho_id": merc, "produto_codigo": codigo, "nome": "TESTE Coca",
            "codigo_barras": "789001", "quantidade_pedida": max(0, minimo - max(0, local)), "estoque_local": local,
            "estoque_desejado": minimo, "ativo": ativo, "is_test": True})
        if preco_venda is not None:
            await db.precos_mercadinho.insert_one({"_id": f"preco-{merc}-{codigo}", "mercadinho_id": merc, "produto_codigo": codigo,
                                                   "preco_venda": preco_venda, "is_test": True})

    async def central(qtd, validade=None, codigo="1001", custo=8.0):
        await db.lotes_central.insert_one({"_id": f"lote-{codigo}", "produto_codigo": codigo, "produto_nome": "TESTE Coca",
                                           "validade": validade or dia(90), "quantidade": qtd, "custo_unitario": custo,
                                           "is_test": True})
    return estoque, central


async def gerar(client, h):
    r = await client.post("/api/lista-compra/gerar", headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def sep_de(res, merc):
    for g in res["separacoes"]:
        if g["mercadinho_id"] == merc:
            return sum(i["quantidade"] for i in g["itens"])
    return 0


def compra_de(res, merc, codigo="1001"):
    for i in res["itens_compra"]:
        if i["produto_codigo"] == codigo:
            return sum(d["quantidade"] for d in i["destinos"] if d["mercadinho_id"] == merc)
    return 0


async def test_exemplo_da_especificacao_10_8_6(client, admin, cenario):
    estoque, central = cenario
    await central(10)
    await estoque("P", minimo=10, local=2)   # necessidade 8
    await estoque("A", minimo=6, local=0)    # necessidade 6
    res = await gerar(client, admin)
    assert sep_de(res, "P") == 8 and sep_de(res, "A") == 2
    assert compra_de(res, "P") == 0 and compra_de(res, "A") == 4
    item = res["itens_compra"][0]
    assert item["quantidade"] == 4 and item["codigo_barras"] == "789001" and item["produto_nome"] == "TESTE Coca"
    assert item["preco_compra"] == 9.59 and item["preco_venda"] == 15.99  # 60% da venda
    assert res["geracao"]["funcionario_nome"] == "Admin Teste" and res["geracao"]["data"]


async def test_central_sem_saldo_tudo_vai_para_compra(client, admin, cenario):
    estoque, _ = cenario
    await estoque("P", minimo=10, local=2)
    await estoque("A", minimo=6, local=0)
    res = await gerar(client, admin)
    assert res["separacoes"] == []
    assert compra_de(res, "P") == 8 and compra_de(res, "A") == 6
    assert res["itens_compra"][0]["quantidade"] == 14


async def test_central_com_saldo_suficiente_nada_vai_para_compra(client, admin, cenario, db):
    estoque, central = cenario
    await central(50)
    await estoque("P", minimo=10, local=2)
    await estoque("A", minimo=6, local=0)
    res = await gerar(client, admin)
    assert sep_de(res, "P") == 8 and sep_de(res, "A") == 6
    assert res["itens_compra"] == []
    s = await db.separacoes.find_one({"mercadinho_id": "A"})
    assert s["situacao"] == "reservada" and s["validade"] == dia(90) and s["is_test"] is True


async def test_reserva_impede_dupla_alocacao(client, admin, cenario, db):
    estoque, central = cenario
    await central(10)
    # 6 unidades já separadas (fisicamente) para outro mercadinho, ainda no central
    await db.separacoes.insert_one({"_id": "s0", "situacao": "separada", "mercadinho_id": "B", "produto_codigo": "1001",
                                    "lote_id": "lote-1001", "quantidade": 6, "is_test": True})
    await estoque("P", minimo=10, local=2)  # 8
    res = await gerar(client, admin)
    assert sep_de(res, "P") == 4 and compra_de(res, "P") == 4
    # gerar de novo não aloca as mesmas unidades duas vezes
    res2 = await gerar(client, admin)
    assert sep_de(res2, "P") == 4 and compra_de(res2, "P") == 4
    ativas = [s async for s in db.separacoes.find({"situacao": {"$in": ["reservada", "separada"]}})]
    assert sum(s["quantidade"] for s in ativas) == 10, "nunca reservar mais do que o saldo do central"


async def test_gerar_de_novo_substitui_a_lista_e_cancela_reservas(client, admin, cenario, db):
    estoque, central = cenario
    await central(10)
    await estoque("P", minimo=10, local=2)
    r1 = await gerar(client, admin)
    r2 = await gerar(client, admin)
    assert r2["geracao"]["resumo"]["separacoes_anteriores_canceladas"] == 1
    assert await db.separacoes.count_documents({"situacao": "reservada"}) == 1
    assert (await db.geracoes_lista.find_one({"_id": r1["geracao"]["id"]}))["ativa"] is False
    atual = (await client.get("/api/lista-compra/atual", headers=admin)).json()
    assert atual["geracao"]["id"] == r2["geracao"]["id"]


async def test_envio_posterior_ao_excel_desconta_a_necessidade(client, admin, cenario, db):
    estoque, _ = cenario
    await estoque("P", minimo=10, local=2)  # 8
    # 3 enviadas pelo central depois do Excel e 2 por transferência; 5 enviadas ANTES do Excel não contam
    await db.separacoes.insert_many([
        {"_id": "e1", "situacao": "enviada", "mercadinho_id": "P", "produto_codigo": "1001", "lote_id": "x",
         "quantidade": 3, "enviado_em": AGORA - timedelta(hours=2), "is_test": True},
        {"_id": "e2", "situacao": "recebida", "mercadinho_id": "P", "produto_codigo": "1001", "lote_id": "x",
         "quantidade": 5, "enviado_em": AGORA - timedelta(days=3), "is_test": True},
    ])
    await db.transferencias.insert_one({"_id": "t1", "destino_mercadinho_id": "P", "produto_codigo": "1001",
                                        "quantidade": 2, "data": AGORA - timedelta(hours=1), "is_test": True})
    res = await gerar(client, admin)
    assert compra_de(res, "P") == 3


async def test_prioridade_e_depois_maior_necessidade(client, admin, cenario):
    estoque, central = cenario
    await central(12)
    await estoque("P", minimo=5, local=0)   # 5
    await estoque("A", minimo=4, local=0)   # 4
    await estoque("B", minimo=9, local=0)   # 9 -> maior necessidade entre os não prioritários
    res = await gerar(client, admin)
    assert sep_de(res, "P") == 5 and sep_de(res, "B") == 7 and sep_de(res, "A") == 0
    assert compra_de(res, "B") == 2 and compra_de(res, "A") == 4


async def test_lote_vencendo_e_enviado_com_validade_em_destaque(client, admin, cenario):
    estoque, central = cenario
    await central(5, validade=dia(5))
    await estoque("P", minimo=5, local=0)
    res = await gerar(client, admin)
    item = res["separacoes"][0]["itens"][0]
    assert item["quantidade"] == 5 and item["situacao_validade"] == "alerta" and item["dias_para_vencer"] == 5


async def test_lote_vencido_nao_e_enviado(client, admin, cenario):
    estoque, central = cenario
    await central(5, validade=dia(-1))
    await estoque("P", minimo=5, local=0)
    res = await gerar(client, admin)
    assert res["separacoes"] == [] and compra_de(res, "P") == 5
    assert res["geracao"]["resumo"]["vencidos_retidos"] == 1


async def test_ignora_inativos_e_quem_esta_acima_do_minimo(client, admin, cenario, db):
    estoque, central = cenario
    await estoque("P", minimo=5, local=8)             # acima do mínimo
    await estoque("A", minimo=5, local=0, ativo=False)  # inativo no mercadinho
    await estoque("B", minimo=5, local=-3)            # negativo conta como zero -> 5
    await db.mercadinhos.insert_one({"_id": "X", "nome": "Fechado", "ativo": False, "is_test": True})
    await db.estoque_mercadinho.insert_one({"_id": "X-1001", "mercadinho_id": "X", "produto_codigo": "1001",
                                            "estoque_minimo": 9, "estoque_local": 0, "ativo": True, "is_test": True})
    res = await gerar(client, admin)
    assert compra_de(res, "P") == 0 and compra_de(res, "A") == 0 and compra_de(res, "B") == 5 and compra_de(res, "X") == 0


async def test_preco_de_compra_pelo_percentual_e_o_maior(client, admin, cenario):
    estoque, _ = cenario
    await estoque("P", minimo=2, local=0, preco_compra=None, preco_venda=15.99)  # 60% -> 9,59
    await estoque("A", minimo=2, local=0, preco_compra=9.2, preco_venda=14.99)
    res = await gerar(client, admin)
    item = res["itens_compra"][0]
    assert item["preco_compra"] == 9.59 and item["preco_venda"] == 15.99
    assert {d["mercadinho_nome"]: d["preco_compra"] for d in item["destinos"]} == {"Mercadinho P": 9.59, "Mercadinho A": 8.99}


async def test_necessidade_fracionada_arredonda_para_cima(client, admin, cenario):
    estoque, _ = cenario
    await estoque("P", minimo=5, local=2.5)
    res = await gerar(client, admin)
    assert compra_de(res, "P") == 3


async def test_registra_quem_gerou_e_permissao(client, admin, cenario, criar_funcionario, db):
    estoque, _ = cenario
    await estoque("P", minimo=5, local=0)
    _, token = await criar_funcionario("operador_mercadinho")
    assert (await client.post("/api/lista-compra/gerar", headers=token)).status_code == 403
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["lista_compra"]})
    res = await gerar(client, token)
    assert res["geracao"]["funcionario_nome"] == "Teste operador_mercadinho"
    assert await db.auditoria.find_one({"acao": "lista_compra_gerada"})
    h = (await client.get("/api/lista-compra/geracoes", headers=admin)).json()
    assert len(h) == 1


async def test_duas_geracoes_ao_mesmo_tempo(client, admin, cenario, db):
    await db.travas.insert_one({"_id": "gerar_lista", "dono": "outro", "desde": datetime.now(timezone.utc)})
    r = await client.post("/api/lista-compra/gerar", headers=admin)
    assert r.status_code == 409
    # trava esquecida (mais de 2 minutos) não bloqueia para sempre
    await db.travas.update_one({"_id": "gerar_lista"}, {"$set": {"desde": datetime.now(timezone.utc) - timedelta(minutes=5)}})
    assert (await client.post("/api/lista-compra/gerar", headers=admin)).status_code == 201


async def test_estoque_critico_so_compra_quem_esta_no_minimo_ou_abaixo(client, admin, cenario, db):
    """04/12/2026: modo "Estoque crítico": só entra quem tem atual <= Mínimo crítico; compra até o nível de par."""
    estoque, _ = cenario
    await estoque("P", minimo=10, local=3)  # crítico 3 -> entra, 7
    await estoque("A", minimo=10, local=4)  # crítico 3 -> fica de fora
    await estoque("B", minimo=10, local=-1)  # negativo conta como 0 -> entra, 10
    await db.estoque_mercadinho.update_many({}, {"$set": {"minimo_critico": 3}})
    r = await client.post("/api/lista-compra/gerar", headers=admin, json={"modo": "critico"})
    assert r.status_code == 201, r.text
    res = r.json()
    assert (compra_de(res, "P"), compra_de(res, "A"), compra_de(res, "B")) == (7, 0, 10)
    assert res["geracao"]["modo_nome"] == "Estoque crítico"
    # sem mínimo crítico no planograma o produto não entra no modo crítico
    await db.estoque_mercadinho.update_many({}, {"$unset": {"minimo_critico": ""}})
    res = (await client.post("/api/lista-compra/gerar", headers=admin, json={"modo": "critico"})).json()
    assert res["itens_compra"] == []
    # modo planograma (padrão): todos abaixo do nível de par
    res = await gerar(client, admin)
    assert (compra_de(res, "P"), compra_de(res, "A"), compra_de(res, "B")) == (7, 6, 10)
    assert res["geracao"]["modo"] == "planograma"
    assert (await client.post("/api/lista-compra/gerar", headers=admin, json={"modo": "x"})).status_code == 422


async def test_resumo_da_geracao_incluidos_alterados_central_e_transferencia(client, admin, cenario, db):
    """04/12/2026: no fim da lista, resumo do que entrou, mudou e saiu, do central e da transferência pela validade."""
    estoque, central = cenario
    await estoque("P", minimo=10, local=2)                 # 1001: 8
    await estoque("A", minimo=4, local=0, codigo="2002")   # 2002: 4
    res = await gerar(client, admin)
    m = res["geracao"]["mudancas"]
    assert m["tinha_lista_anterior"] is False and {i["codigo"] for i in m["incluidos"]} == {"1001", "2002"}
    # segunda lista: 1001 muda (central cobre 3), 2002 sai, 3003 entra
    await db.estoque_mercadinho.update_one({"_id": "A-2002"}, {"$set": {"quantidade_pedida": 0}})
    await estoque("B", minimo=5, local=0, codigo="3003")
    await central(3)
    # Pipoca vencendo no mercadinho A e pedida pelo B: sugestão de transferência
    await db.produtos_mercadinho.insert_many([
        {"_id": "v1", "mercadinho_id": "A", "produto_codigo": "3003", "ativo": True, "quantidade_validade": 4, "validade": dia(3), "is_test": True},
        {"_id": "v2", "mercadinho_id": "B", "produto_codigo": "3003", "ativo": True, "quantidade_validade": 9, "validade": dia(3), "is_test": True},
        {"_id": "v3", "mercadinho_id": "A", "produto_codigo": "1001", "ativo": True, "quantidade_validade": 7, "validade": dia(-1), "is_test": True}])
    res = await gerar(client, admin)
    m, r = res["geracao"]["mudancas"], res["geracao"]["resumo"]
    assert [i["codigo"] for i in m["incluidos"]] == ["3003"]
    assert m["alterados"] == [{"codigo": "1001", "nome": "TESTE Coca", "antes": 8, "depois": 5}]
    assert [i["codigo"] for i in m["sairam"]] == ["2002"]
    assert (r["produtos_incluidos"], r["produtos_alterados"], r["produtos_sairam"]) == (1, 1, 1)
    assert r["produtos_do_central"] == 1 and r["unidades_do_central"] == 3
    # só a do A (o B pede o produto); a do B não tem outro mercadinho pedindo; vencido não conta
    assert (r["transferir_validade_produtos"], r["transferir_validade_unidades"]) == (1, 4)


async def test_excluir_lista_apaga_compra_e_separacoes_e_libera_o_central(client, admin, cenario, db):
    """Botão Excluir lista (13/12/2026): some a lista de compra e os produtos a separar; o saldo do central fica livre."""
    estoque, central = cenario
    await central(10)
    await estoque("P", minimo=10, local=2)   # 8 do central
    await estoque("A", minimo=6, local=0)    # 2 do central + 4 para comprar
    res = await gerar(client, admin)
    assert len(res["itens_compra"]) == 1 and sep_de(res, "P") == 8
    assert res["evolucao"] == {"compra": 0, "separacao": 0}

    r = await client.delete("/api/lista-compra/atual", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json() == {"itens_compra_excluidos": 1, "separacoes_canceladas": 2}
    atual = (await client.get("/api/lista-compra/atual", headers=admin)).json()
    assert atual == {"geracao": None, "itens_compra": [], "separacoes": []}
    assert await db.separacoes.count_documents({"situacao": "reservada"}) == 0
    assert await db.itens_compra.count_documents({"ativa": True}) == 0
    g = await db.geracoes_lista.find_one({})
    assert g["excluida_por_nome"] == "Admin Teste" and g["ativa"] is False
    assert await db.auditoria.count_documents({"acao": "lista_compra_excluida"}) == 1

    # sem lista: 404; gerar de novo reserva o central inteiro outra vez
    assert (await client.delete("/api/lista-compra/atual", headers=admin)).status_code == 404
    res = await gerar(client, admin)
    assert sep_de(res, "P") == 8 and sep_de(res, "A") == 2


async def test_excluir_lista_barrado_se_a_compra_ja_andou(client, admin, cenario, db):
    """Marcone (13/12/2026): ao tocar em Excluir lista não pode ter havido nenhuma evolução na compra."""
    estoque, _ = cenario
    await estoque("A", minimo=6, local=0)
    res = await gerar(client, admin)
    item = res["itens_compra"][0]
    assert (await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)).status_code == 200  # Indo buscar
    r = await client.delete("/api/lista-compra/atual", headers=admin)
    assert r.status_code == 409 and "Comprar no mercado" in r.json()["detail"]
    assert (await client.get("/api/lista-compra/atual", headers=admin)).json()["evolucao"] == {"compra": 1, "separacao": 0}
    # voltou para A comprar: pode excluir de novo
    assert (await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)).status_code == 200
    assert (await client.delete("/api/lista-compra/atual", headers=admin)).status_code == 200


async def test_excluir_lista_barrado_se_a_separacao_ja_andou(client, admin, cenario, db):
    estoque, central = cenario
    await central(10)
    await estoque("P", minimo=10, local=2)
    res = await gerar(client, admin)
    sep = res["separacoes"][0]["itens"][0]
    r = await client.post("/api/separacao/separar", headers=admin, json={"ids": [sep["id"]]})
    assert r.status_code == 200, r.text
    r = await client.delete("/api/lista-compra/atual", headers=admin)
    assert r.status_code == 409 and "separados ou enviados" in r.json()["detail"]
    assert await db.geracoes_lista.count_documents({"ativa": True}) == 1


async def test_excluir_lista_exige_permissao(client, cenario):
    r = await client.delete("/api/lista-compra/atual")
    assert r.status_code == 401


async def test_gerar_lista_bloqueado_com_compra_em_andamento(client, admin, cenario, db):
    """Marcone (13/12/2026): depois que a compra começa (Indo buscar/Peguei), o Gerar lista fica desativado até finalizar."""
    estoque, _ = cenario
    await estoque("A", minimo=6, local=0)
    res = await gerar(client, admin)
    assert res["compra_em_andamento"] == {"itens": 0, "operadores": []}
    item = res["itens_compra"][0]
    assert (await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)).status_code == 200  # Indo buscar
    r = await client.post("/api/lista-compra/gerar", headers=admin, json={"modo": "planograma"})
    assert r.status_code == 409 and "compra está em andamento" in r.json()["detail"]
    atual = (await client.get("/api/lista-compra/atual", headers=admin)).json()
    assert atual["compra_em_andamento"] == {"itens": 1, "operadores": ["Admin Teste"]}
    assert await db.geracoes_lista.count_documents({}) == 1
    # Peguei: continua bloqueado; depois de finalizar a compra, libera
    assert (await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)).status_code == 200
    assert (await client.post("/api/lista-compra/gerar", headers=admin, json={})).status_code == 409
    r = await client.post("/api/compras/finalizar", headers=admin, json={})
    assert r.status_code == 201, r.text
    r = await client.post("/api/lista-compra/gerar", headers=admin, json={})
    assert r.status_code == 201, r.text


async def test_gerar_lista_liberado_se_voltou_para_a_comprar(client, admin, cenario):
    estoque, _ = cenario
    await estoque("A", minimo=6, local=0)
    item = (await gerar(client, admin))["itens_compra"][0]
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    assert (await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)).status_code == 200
    assert (await client.post("/api/lista-compra/gerar", headers=admin, json={})).status_code == 201
