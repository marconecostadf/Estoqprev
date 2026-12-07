"""Etapa 2.4 — validade e transferências."""
from datetime import timedelta

import pytest

from app.routers.central import hoje

from .test_lista_compra import cenario, gerar  # noqa: F401


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


@pytest.fixture
async def base(db, cenario):  # noqa: F811
    """P e A pedem Coca no picklist (A pede mais); P tem Coca vencendo e A vencida; central com lote vencendo."""
    estoque, central = cenario
    await estoque("P", minimo=2, local=0, preco_venda=10.0)
    await estoque("A", minimo=9, local=0, preco_venda=12.0)
    await central(20, validade=dia(5), custo=6.0)
    await db.produtos_mercadinho.insert_many([
        {"_id": "v1", "mercadinho_id": "P", "produto_codigo": "1001", "nome": "TESTE Coca", "ativo": True, "quantidade_validade": 6, "validade": dia(7), "is_test": True},
        {"_id": "v2", "mercadinho_id": "A", "produto_codigo": "1001", "nome": "TESTE Coca", "ativo": True, "quantidade_validade": 2, "validade": dia(-1), "is_test": True},
        {"_id": "v3", "mercadinho_id": "B", "produto_codigo": "1001", "nome": "TESTE Coca", "ativo": True, "quantidade_validade": 4, "validade": dia(300), "is_test": True},
    ])
    return estoque


async def transferir(client, h, origem, destino, q, **kw):
    return await client.post("/api/validade/transferir", headers=h, json={"origem": origem, "destino": destino, "quantidade": q, **kw})


async def test_tela_mostra_mercadinhos_e_central_com_sugestao(client, admin, base):
    r = await client.get("/api/validade", headers=admin)
    assert r.status_code == 200, r.text
    d = r.json()
    por_id = {i["id"]: i for i in d["itens"]}
    assert set(por_id) == {"v1", "v2", "lote-1001"}  # v3 está no prazo
    assert por_id["v2"]["situacao_validade"] == "vencido" and por_id["v1"]["situacao_validade"] == "alerta"
    assert por_id["v1"]["custo_unitario"] == 6.0 and por_id["v1"]["valor"] == 36.0  # 10 x 60%
    assert por_id["v1"]["sugestao"]["mercadinho_nome"] == "Mercadinho A"  # quem mais pede no picklist
    assert por_id["lote-1001"]["local"] == "central" and por_id["lote-1001"]["sugestao"]["mercadinho_id"] == "A"
    assert d["resumo"]["vencidos"] == 1 and d["resumo"]["vencendo"] == 2
    so_central = (await client.get("/api/validade?local=central", headers=admin)).json()["itens"]
    assert [i["id"] for i in so_central] == ["lote-1001"]
    todos = (await client.get("/api/validade?situacao=todos&mercadinho_id=B", headers=admin)).json()["itens"]
    assert [i["id"] for i in todos] == ["v3"]


async def test_mercadinho_para_mercadinho(client, admin, base, db):
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v1"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 4)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["origem_nome"] == "Mercadinho P" and t["destino_nome"] == "Mercadinho A"
    assert t["custo_unitario"] == 6.0 and t["valor"] == 24.0 and t["funcionario_nome"] == "Admin Teste"
    assert (await db.produtos_mercadinho.find_one({"_id": "v1"}))["quantidade_validade"] == 2
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v1"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 3)
    assert r.status_code == 422 and "só 2" in r.json()["detail"]
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v1"}, {"tipo": "mercadinho", "mercadinho_id": "P"}, 1)
    assert r.status_code == 422
    assert await db.auditoria.find_one({"acao": "transferencia"})


async def test_mercadinho_para_central_devolucao(client, admin, base, db):
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v2"}, {"tipo": "central"}, 2)
    assert r.status_code == 201, r.text
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 20  # validade diferente: lote novo
    lote = await db.lotes_central.find_one({"produto_codigo": "1001", "validade": dia(-1)})
    assert lote["quantidade"] == 2 and lote["numero"] == 2
    mov = await db.movimentacoes_central.find_one({"tipo": "devolucao_mercadinho"})
    assert mov["quantidade"] == 2 and mov["origem"] == "Devolução de Mercadinho A" and mov["transferencia_id"] == r.json()["id"]
    assert mov["funcionario_nome"] == "Admin Teste" and mov["custo_unitario"] == 7.2  # preço de A (12) x 60%


async def test_central_para_mercadinho(client, admin, base, db):
    r = await transferir(client, admin, {"tipo": "central", "lote_id": "lote-1001"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 5)
    assert r.status_code == 201, r.text
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 15
    mov = await db.movimentacoes_central.find_one({"tipo": "transferencia_saida"})
    assert mov["destino"] == "Mercadinho A" and mov["valor_total"] == 30.0
    r = await transferir(client, admin, {"tipo": "central", "lote_id": "lote-1001"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 99)
    assert r.status_code == 422
    r = await transferir(client, admin, {"tipo": "central", "lote_id": "lote-1001"}, {"tipo": "central"}, 1)
    assert r.status_code == 422


async def test_vencido_do_mercadinho_so_volta_para_o_central(client, admin, base, db):
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v2"}, {"tipo": "mercadinho", "mercadinho_id": "P"}, 1)
    assert r.status_code == 422 and "vencido" in r.json()["detail"]
    # 07/12/2026: lote vencido do central pode ir para mercadinho (opção Transferir do lote vencido)
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$set": {"validade": dia(-3)}})
    r = await transferir(client, admin, {"tipo": "central", "lote_id": "lote-1001"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 1)
    assert r.status_code == 201 and r.json()["situacao_validade"] == "vencido"


async def test_transferencia_desconta_na_proxima_lista(client, admin, base, db):
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$set": {"quantidade": 3}})
    await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v1"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 4)
    await transferir(client, admin, {"tipo": "central", "lote_id": "lote-1001"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 3)
    res = await gerar(client, admin)
    pedido_a = sum(d["quantidade"] for i in res["itens_compra"] for d in i["destinos"] if d["mercadinho_id"] == "A")
    assert pedido_a == 2  # A pedia 9: recebeu 4 de P e 3 do central


async def test_sem_preco_pede_custo_e_historico(client, admin, base, db):
    await db.precos_mercadinho.delete_many({})
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v3"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 1)
    assert r.status_code == 422 and "custo" in r.json()["detail"]
    r = await transferir(client, admin, {"tipo": "mercadinho", "registro_id": "v3"}, {"tipo": "mercadinho", "mercadinho_id": "A"}, 1,
                         custo_unitario=5.5, motivo="TESTE vende mais no A")
    assert r.status_code == 201 and r.json()["motivo"] == "TESTE vende mais no A"
    h = (await client.get("/api/validade/transferencias", headers=admin)).json()
    assert len(h) == 1 and h[0]["valor"] == 5.5


async def test_permissao(client, criar_funcionario):
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/validade", headers=h)).status_code == 403


async def test_prazo_de_transferencia_proprio_do_produto(client, admin, base, db, criar_funcionario):
    # prazo geral 30 dias: v3 (300 dias) está no prazo; com 365 dias para a Coca ela entra no alerta
    r = await client.put("/api/central/produtos/1001/prazo-transferencia", headers=admin, json={"dias": 365})
    assert r.status_code == 200 and r.json()["prazo_transferencia_dias"] == 365
    assert (await db.produtos.find_one({"codigo": "1001"}))["prazo_transferencia_dias"] == 365
    ids = {i["id"] for i in (await client.get("/api/validade", headers=admin)).json()["itens"]}
    assert ids == {"v1", "v2", "v3", "lote-1001"}
    saldo = (await client.get("/api/central/saldo", headers=admin)).json()["produtos"][0]
    assert saldo["prazo_transferencia_dias"] == 365
    # 3 dias: v1 (7 dias) e o central (5 dias) saem do alerta
    await client.put("/api/central/produtos/1001/prazo-transferencia", headers=admin, json={"dias": 3})
    ids = {i["id"] for i in (await client.get("/api/validade", headers=admin)).json()["itens"]}
    assert ids == {"v2"}
    # vazio volta ao prazo geral
    await client.put("/api/central/produtos/1001/prazo-transferencia", headers=admin, json={"dias": None})
    assert "prazo_transferencia_dias" not in await db.produtos.find_one({"codigo": "1001"})
    ids = {i["id"] for i in (await client.get("/api/validade", headers=admin)).json()["itens"]}
    assert ids == {"v1", "v2", "lote-1001"}
    assert (await client.put("/api/central/produtos/nao-existe/prazo-transferencia", headers=admin, json={"dias": 5})).status_code == 404
    assert (await client.put("/api/central/produtos/1001/prazo-transferencia", headers=admin, json={"dias": -1})).status_code == 422
    _, sem = await criar_funcionario("operador_mercadinho", login="sem.central")
    assert (await client.put("/api/central/produtos/1001/prazo-transferencia", headers=sem, json={"dias": 5})).status_code == 403
