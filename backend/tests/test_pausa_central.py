"""Transferência com pausa no estoque central (08/12/2026).

Exemplo combinado com o Marcone: A tem 10 Cocas vencendo; vão em pausa para o prioritário P. Na próxima lista:
P precisa de 12 -> vão as 10; precisa de 4 -> 4 de reabastecimento e troca de 6; precisa de 0 -> troca de 10.
Se P tiver menos unidades que a troca, leva tudo e traz só o que P tiver.
"""
from datetime import timedelta

import pytest

from app.routers.central import hoje

from .test_lista_compra import cenario, compra_de, gerar  # noqa: F401


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


@pytest.fixture
async def base(db, cenario):  # noqa: F811
    """A tem 10 Cocas vencendo em 7 dias (prazo dos parâmetros cobre)."""
    await db.produtos_mercadinho.insert_one(
        {"_id": "vA", "mercadinho_id": "A", "produto_codigo": "1001", "nome": "TESTE Coca", "ativo": True,
         "quantidade_validade": 10, "validade": dia(7), "is_test": True})
    await db.precos_mercadinho.insert_one({"_id": "pr-A", "mercadinho_id": "A", "produto_codigo": "1001", "preco_venda": 10.0, "is_test": True})
    return cenario


async def pausar(client, h, origem=None, q=10):
    return await client.post("/api/validade/pausa", headers=h,
                             json={"origem": origem or {"tipo": "mercadinho", "registro_id": "vA"}, "quantidade": q})


def pausa_de(res):
    return [i for g in res["separacoes"] for i in g["itens"] if i.get("origem") == "pausa"]


async def test_pausa_sai_do_mercadinho_e_fica_fora_do_saldo(client, admin, base, db):
    r = await pausar(client, admin)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["situacao"] == "em_pausa" and p["destino_nome"] == "Mercadinho P" and p["origem_nome"] == "Mercadinho A"
    assert p["custo_unitario"] == 6.0  # 10 x 60%
    assert (await db.produtos_mercadinho.find_one({"_id": "vA"}))["quantidade_validade"] == 0
    assert await db.lotes_central.count_documents({}) == 0  # não entra no saldo do central
    t = await db.transferencias.find_one({"pausa_id": p["id"]})
    assert t["destino_nome"] == "Estoque central (em pausa para Mercadinho P)" and t["destino_mercadinho_id"] is None
    lista = (await client.get("/api/validade/pausas", headers=admin)).json()
    assert [x["id"] for x in lista["pausas"]] == [p["id"]] and lista["prioritario"]["nome"] == "Mercadinho P"


async def test_so_validade_proxima_e_destino_prioritario(client, admin, base, db):
    await db.produtos_mercadinho.insert_many([
        {"_id": "vok", "mercadinho_id": "B", "produto_codigo": "1001", "nome": "TESTE Coca", "ativo": True,
         "quantidade_validade": 5, "validade": dia(200), "is_test": True},
        {"_id": "vP", "mercadinho_id": "P", "produto_codigo": "1001", "nome": "TESTE Coca", "ativo": True,
         "quantidade_validade": 5, "validade": dia(3), "is_test": True}])
    r = await pausar(client, admin, {"tipo": "mercadinho", "registro_id": "vok"}, 1)
    assert r.status_code == 422 and "validade próxima" in r.json()["detail"]
    r = await pausar(client, admin, {"tipo": "mercadinho", "registro_id": "vP"}, 1)
    assert r.status_code == 422 and "prioritário" in r.json()["detail"]
    assert (await pausar(client, admin, q=11)).status_code == 422
    await db.mercadinhos.update_many({}, {"$set": {"prioritario": False}})
    r = await pausar(client, admin)
    assert r.status_code == 422 and "prioritário" in r.json()["detail"]


async def test_pausa_de_lote_do_central(client, admin, base, db):
    _, central = base
    await central(8, validade=dia(5), custo=7.0)
    r = await pausar(client, admin, {"tipo": "central", "lote_id": "lote-1001"}, 5)
    assert r.status_code == 201, r.text
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 3
    mov = await db.movimentacoes_central.find_one({"tipo": "pausa"})
    assert mov["quantidade"] == 5 and mov["pausa_id"] == r.json()["id"]


@pytest.mark.parametrize("precisa,reab,troca", [(12, 10, 0), (4, 4, 6), (0, 0, 10)])
async def test_proxima_lista_envia_obrigatorio_e_troca(client, admin, base, db, precisa, reab, troca):
    estoque, _ = base
    await estoque("P", minimo=precisa + 20, local=20)  # P tem 20 na prateleira
    await pausar(client, admin)
    res = await gerar(client, admin)
    [s] = pausa_de(res)
    assert s["mercadinho_id"] == "P" and s["quantidade"] == 10
    assert s["reabastecimento"] == reab and s["troca"] == troca
    assert compra_de(res, "P") == max(0, precisa - 10)  # o resto da necessidade vai para a compra
    assert res["geracao"]["resumo"]["pausas_enviadas"] == 1 and res["geracao"]["resumo"]["unidades_troca"] == troca


async def test_prioritario_com_menos_que_a_troca_traz_so_o_que_tem(client, admin, base):
    estoque, _ = base
    await estoque("P", minimo=3, local=3)  # não precisa e só tem 3
    await pausar(client, admin)
    [s] = pausa_de(await gerar(client, admin))
    assert s["quantidade"] == 10 and s["troca"] == 3 and s["troca_prevista"] == 10


async def test_gerar_de_novo_nao_duplica_e_envio_cria_recebimento_da_troca(client, admin, base, db):
    estoque, _ = base
    await estoque("P", minimo=24, local=20)  # precisa de 4 -> troca de 6
    p = (await pausar(client, admin)).json()
    await gerar(client, admin)
    res = await gerar(client, admin)  # a reserva anterior é cancelada e a pausa volta para a lista nova
    [s] = pausa_de(res)
    assert await db.separacoes.count_documents({"pausa_id": p["id"], "situacao": "reservada"}) == 1
    assert (await client.post("/api/separacao/separar", headers=admin, json={"ids": [s["id"]]})).json()["erros"] == []
    env = (await client.post("/api/separacao/enviar", headers=admin, json={"ids": [s["id"]]})).json()
    assert env["erros"] == [], env
    assert (await db.pausas_central.find_one({"_id": p["id"]}))["situacao"] == "enviada"
    rec = await db.recebimentos_central.find_one({"origem": "troca_pausa"})
    assert rec["quantidade"] == 6 and rec["mercadinho_nome"] == "Mercadinho P" and rec["situacao"] == "pendente"
    # o que fica no prioritário (10 levados − 6 trazidos = 4) é o que desconta da próxima lista
    res = await gerar(client, admin)
    assert pausa_de(res) == [] and compra_de(res, "P") == 0
    # o que volta entra no central pelo Recebimento, com a validade digitada lá
    r = await client.post(f"/api/recebimento-central/{rec['_id']}/confirmar", headers=admin,
                          json={"quantidade_recebida": 6, "validade": dia(60)})
    assert r.status_code == 200, r.text
    lote = await db.lotes_central.find_one({"produto_codigo": "1001", "validade": dia(60)})
    assert lote["quantidade"] == 6
    assert await db.movimentacoes_central.find_one({"tipo": "devolucao_mercadinho", "recebimento_central_id": rec["_id"]})


async def test_cancelar_pausa_volta_ao_saldo_do_central(client, admin, base, db):
    estoque, _ = base
    await estoque("P", minimo=5, local=0)
    p = (await pausar(client, admin)).json()
    await gerar(client, admin)
    r = await client.post(f"/api/validade/pausas/{p['id']}/cancelar", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "cancelada"
    assert await db.separacoes.count_documents({"pausa_id": p["id"], "situacao": "reservada"}) == 0
    lote = await db.lotes_central.find_one({"produto_codigo": "1001"})
    assert lote["quantidade"] == 10 and lote["validade"] == dia(7)
    assert (await client.post(f"/api/validade/pausas/{p['id']}/cancelar", headers=admin)).status_code == 404


async def test_permissao(client, admin, base, criar_funcionario):
    sem = (await client.post("/api/perfis", headers=admin, json={"nome": "Sem validade"})).json()
    _, h = await criar_funcionario(sem["id"], login="sem.validade")
    assert (await pausar(client, h)).status_code == 403
    assert (await client.get("/api/validade/pausas", headers=h)).status_code == 403
