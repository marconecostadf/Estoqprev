"""Etapa 2.3 — separação, envio e recebimento."""
from datetime import timedelta

import pytest

from app.routers.central import hoje

from .test_lista_compra import cenario, gerar  # noqa: F401


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


@pytest.fixture
async def equipe(client, admin, criar_funcionario):
    separa = (await client.post("/api/perfis", headers=admin, json={"nome": "Separador", "permissoes": ["separacao"]})).json()
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["recebimento"]})
    _, sep = await criar_funcionario(separa["id"], login="caio.teste", nome="Caio Teste")
    _, rec = await criar_funcionario("operador_mercadinho", login="rita.teste", nome="Rita Teste")
    return sep, rec


async def preparar(client, admin, cenario, validade=None):  # noqa: F811
    """Central com 10 un (custo 8); P precisa de 8 e A de 6 -> separa 8 para P e 2 para A."""
    estoque, central = cenario
    await central(10, validade=validade)
    await estoque("P", minimo=8, local=0)
    await estoque("A", minimo=6, local=0)
    await gerar(client, admin)
    r = await client.get("/api/separacao", headers=admin)
    assert r.status_code == 200, r.text
    return {g["mercadinho_id"]: g["itens"][0] for g in r.json()["mercadinhos"]}


async def test_permissoes(client, admin, cenario, criar_funcionario, equipe):  # noqa: F811
    sep, rec = equipe
    seps = await preparar(client, admin, cenario)
    sem = (await client.post("/api/perfis", headers=admin, json={"nome": "Sem acesso"})).json()
    _, nada = await criar_funcionario(sem["id"], login="nada.teste")
    assert (await client.get("/api/separacao", headers=nada)).status_code == 403
    assert (await client.get("/api/separacao", headers=rec)).status_code == 200
    assert (await client.post("/api/separacao/separar", headers=rec, json={"ids": [seps["P"]["id"]]})).status_code == 403
    assert (await client.post(f"/api/separacao/{seps['P']['id']}/receber", headers=sep,
                              json={"quantidade_recebida": 1})).status_code == 403


async def test_fluxo_completo_registra_quem_fez_e_baixa_o_central(client, admin, cenario, equipe, db):  # noqa: F811
    sep, rec = equipe
    seps = await preparar(client, admin, cenario, validade=dia(10))
    p = seps["P"]
    assert p["situacao"] == "reservada" and p["quantidade"] == 8
    assert p["situacao_validade"] == "alerta" and p["validade"] == dia(10)  # validade em destaque
    r = await client.post("/api/separacao/separar", headers=sep, json={"ids": [p["id"]]})
    assert r.json()["erros"] == [] and r.json()["feitos"][0]["separado_por_nome"] == "Caio Teste"
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 10  # separar não baixa
    r = await client.post("/api/separacao/enviar", headers=sep, json={"ids": [p["id"]]})
    env = r.json()["feitos"][0]
    assert env["situacao"] == "enviada" and env["enviado_por_nome"] == "Caio Teste"
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 2
    mov = await db.movimentacoes_central.find_one({"tipo": "saida_envio"})
    assert mov["quantidade"] == 8 and mov["destino"] == "Mercadinho P" and mov["separacao_id"] == p["id"]
    assert mov["funcionario_nome"] == "Caio Teste"
    r = await client.post(f"/api/separacao/{p['id']}/receber", headers=rec, json={"quantidade_recebida": 8})
    assert r.status_code == 200, r.text
    rec_doc = r.json()
    assert rec_doc["situacao"] == "recebida" and rec_doc["recebido_por_nome"] == "Rita Teste" and rec_doc["divergencia"] == 0
    for acao in ("separacao_separada", "separacao_enviada", "separacao_recebida"):
        assert await db.auditoria.find_one({"acao": acao})


async def test_nao_pula_etapas(client, admin, cenario):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    r = await client.post("/api/separacao/enviar", headers=admin, json={"ids": [pid]})
    assert r.json()["feitos"] == [] and "separado" in r.json()["erros"][0]["erro"]
    r = await client.post(f"/api/separacao/{pid}/receber", headers=admin, json={"quantidade_recebida": 8})
    assert r.status_code == 422


@pytest.mark.parametrize("recebida,divergencia", [(6, -2), (9, 1)])
async def test_divergencia_no_recebimento(client, admin, cenario, db, recebida, divergencia):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [pid]})
    await client.post("/api/separacao/enviar", headers=admin, json={"ids": [pid]})
    r = await client.post(f"/api/separacao/{pid}/receber", headers=admin,
                          json={"quantidade_recebida": recebida, "observacao": "TESTE conferido"})
    assert r.json()["divergencia"] == divergencia and r.json()["quantidade_recebida"] == recebida
    aud = await db.auditoria.find_one({"acao": "separacao_recebida"})
    assert aud["detalhes"]["divergencia"] == divergencia


async def test_saldo_em_transito(client, admin, cenario, db):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    ids = [seps["P"]["id"], seps["A"]["id"]]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": ids})
    t = (await client.get("/api/separacao/transito", headers=admin)).json()
    assert t["total"]["unidades"] == 0
    await client.post("/api/separacao/enviar", headers=admin, json={"ids": ids})
    t = (await client.get("/api/separacao/transito", headers=admin)).json()
    assert t["total"] == {"unidades": 10, "valor": 80.0, "do_central": 10, "de_compras": 0}
    await client.post(f"/api/separacao/{seps['A']['id']}/receber", headers=admin, json={"quantidade_recebida": 2})
    t = (await client.get("/api/separacao/transito", headers=admin)).json()
    assert t["total"]["unidades"] == 8 and t["total"]["valor"] == 64.0
    assert [g["mercadinho_id"] for g in t["mercadinhos"]] == ["P"]


async def test_compra_entra_em_transito_e_e_recebida(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    await estoque("A", minimo=5, local=0)
    await gerar(client, admin)
    item = (await client.get("/api/compras/lista", headers=admin)).json()["itens"][0]
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin, json={"valor_real_unitario": 7.0})
    t = (await client.get("/api/separacao/transito", headers=admin)).json()
    assert t["total"] == {"unidades": 5, "valor": 35.0, "do_central": 0, "de_compras": 5}
    ent = t["mercadinhos"][0]["itens"][0]
    r = await client.post("/api/separacao/receber-tudo", headers=admin, json={"ids": [ent["id"]]})
    assert r.json()["feitos"][0]["divergencia"] == 0
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 422  # já recebido: não desfaz a compra


async def test_lote_vencido_e_enviado_com_aviso(client, admin, cenario, db):  # noqa: F811
    """13/12/2026: o vencido do central pode ir para o mercadinho; a separação mostra que está vencido."""
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [pid]})
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$set": {"validade": dia(-1)}})
    r = await client.post("/api/separacao/enviar", headers=admin, json={"ids": [pid]})
    assert r.json()["erros"] == []
    assert (await db.separacoes.find_one({"_id": pid}))["situacao"] == "enviada"
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 2


async def test_envio_sem_saldo_volta_para_separada(client, admin, cenario, db):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [pid]})
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$set": {"quantidade": 3}})
    r = await client.post("/api/separacao/enviar", headers=admin, json={"ids": [pid]})
    assert "só 3" in r.json()["erros"][0]["erro"]
    s = await db.separacoes.find_one({"_id": pid})
    assert s["situacao"] == "separada" and "enviado_em" not in s


async def test_desfazer_separacao(client, admin, cenario):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [pid]})
    r = await client.post(f"/api/separacao/{pid}/desfazer-separacao", headers=admin)
    assert r.json()["situacao"] == "reservada" and "separado_por_nome" not in r.json()


async def test_recebido_desconta_pelo_conferido_na_proxima_lista(client, admin, cenario, db):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [pid]})
    await client.post("/api/separacao/enviar", headers=admin, json={"ids": [pid]})
    await client.post(f"/api/separacao/{pid}/receber", headers=admin, json={"quantidade_recebida": 5})
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$set": {"quantidade": 0}})
    res = await gerar(client, admin)
    comprar_p = sum(d["quantidade"] for i in res["itens_compra"] for d in i["destinos"] if d["mercadinho_id"] == "P")
    assert comprar_p == 3  # precisava de 8, chegaram 5


async def test_itens_trazem_a_categoria_do_cadastro(client, admin, cenario, db):  # noqa: F811
    await db.produtos.update_many({"codigo": "1001"}, {"$set": {"categoria": "bebidas"}})
    await db.produtos.insert_one({"_id": "p-teste-cat", "codigo": "9999", "nome": "TESTE Outro", "categoria": "Bebidas", "is_test": True})
    seps = await preparar(client, admin, cenario)
    assert seps["P"]["categoria"] == "Bebidas"  # mesma categoria escrita de outro jeito vira uma só
    await db.produtos.update_many({"codigo": "1001"}, {"$unset": {"categoria": ""}})
    r = await client.get("/api/separacao", headers=admin)
    assert all(i["categoria"] == "Sem categoria" for g in r.json()["mercadinhos"] for i in g["itens"])


async def test_separa_primeiro_o_lote_que_vence_antes_e_completa_com_o_proximo(client, admin, cenario, db):  # noqa: F811
    """07/12/2026: um lote por validade; a lista reserva pelo que vence primeiro (13/12: vencido entra primeiro)."""
    estoque, central = cenario
    await central(3, validade=dia(40), custo=8.0)  # lote-1001
    await db.lotes_central.insert_many([
        {"_id": "lote-b", "produto_codigo": "1001", "produto_nome": "TESTE Coca", "numero": 2, "validade": dia(10),
         "quantidade": 4, "custo_unitario": 7.0, "is_test": True},
        {"_id": "lote-v", "produto_codigo": "1001", "produto_nome": "TESTE Coca", "numero": 3, "validade": dia(-1),
         "quantidade": 9, "custo_unitario": 6.0, "is_test": True}])
    await estoque("P", minimo=6, local=0)
    await gerar(client, admin)
    itens = (await client.get("/api/separacao?situacao=reservada", headers=admin)).json()["mercadinhos"][0]["itens"]
    assert sorted((i["lote_id"], i["quantidade"]) for i in itens) == [("lote-v", 6)]
    assert itens[0]["lote_numero"] == 3 and itens[0]["situacao_validade"] == "vencido"
    r = await client.post("/api/separacao/separar", headers=admin, json={"ids": [i["id"] for i in itens]})
    r = await client.post("/api/separacao/enviar", headers=admin, json={"ids": [i["id"] for i in itens]})
    assert r.json()["erros"] == []
    saldos = {l["_id"]: l["quantidade"] async for l in db.lotes_central.find({})}
    assert saldos == {"lote-1001": 3, "lote-b": 4, "lote-v": 3}


# ---- 13/12/2026: ajuste para menos no central durante a separação ----------------------------------

async def test_ajuste_para_menos_passa_a_falta_para_a_compra(client, admin, cenario, db):  # noqa: F811
    """Central 10: P reserva 8 e A 2 (A compra 4). Contagem achou 7 -> falta 3: A perde 2, P perde 1, compra +3."""
    seps = await preparar(client, admin, cenario)
    item = await db.itens_compra.find_one({"produto_codigo": "1001", "ativa": True})
    assert item["quantidade"] == 4
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": "lote-1001", "quantidade_final": 7, "motivo": "Contagem"})
    assert r.status_code == 201, r.text
    assert {(m["mercadinho_nome"], m["de"], m["para"]) for m in r.json()["separacao_ajustada"]} == \
        {("Mercadinho A", 2, 0), ("Mercadinho P", 8, 7)}
    assert (await db.separacoes.find_one({"_id": seps["A"]["id"]}))["situacao"] == "cancelada"
    assert (await db.separacoes.find_one({"_id": seps["P"]["id"]}))["quantidade"] == 7
    item = await db.itens_compra.find_one({"_id": item["_id"]})
    assert item["quantidade"] == 7
    por = {d["mercadinho_id"]: d["quantidade"] for d in item["destinos"]}
    assert por == {"A": 6, "P": 1}
    assert await db.auditoria.find_one({"acao": "separacao_ajustada_central"})


async def test_ajuste_que_cabe_no_saldo_livre_nao_mexe_na_compra(client, admin, cenario, db):  # noqa: F811
    estoque, central = cenario
    await central(12)
    await estoque("P", minimo=8, local=0)
    await gerar(client, admin)  # reserva 8, sobram 4 livres
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": "lote-1001", "quantidade_final": 9, "motivo": "Contagem"})
    assert r.status_code == 201 and r.json()["separacao_ajustada"] == []
    assert (await db.separacoes.find_one({"mercadinho_id": "P"}))["quantidade"] == 8
    assert not await db.itens_compra.find_one({"ativa": True, "produto_codigo": "1001"})


async def test_ajuste_cria_item_de_compra_quando_nao_havia(client, admin, cenario, db):  # noqa: F811
    estoque, central = cenario
    await central(3)
    await estoque("P", minimo=3, local=0)
    await gerar(client, admin)
    sep = await db.separacoes.find_one({"mercadinho_id": "P"})
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [sep["_id"]]})  # já separado também corta
    r = await client.post("/api/central/ajustes", headers=admin, json={"lote_id": "lote-1001", "quantidade_final": 2, "motivo": "Contagem"})
    assert r.status_code == 201, r.text
    assert (await db.separacoes.find_one({"_id": sep["_id"]}))["quantidade"] == 2
    item = await db.itens_compra.find_one({"ativa": True, "produto_codigo": "1001"})
    assert item["quantidade"] == 1 and item["situacao"] == "a_comprar" and item["is_test"] is True
    assert item["destinos"][0]["mercadinho_id"] == "P" and item["destinos"][0]["quantidade"] == 1


async def test_parametro_desligado_bloqueia_envio_de_vencido(client, admin, cenario, db):  # noqa: F811
    seps = await preparar(client, admin, cenario)
    pid = seps["P"]["id"]
    await client.post("/api/separacao/separar", headers=admin, json={"ids": [pid]})
    await client.put("/api/parametros", headers=admin, json={"usar_vencidos_central": False})
    await db.lotes_central.update_one({"_id": "lote-1001"}, {"$set": {"validade": dia(-1)}})
    r = await client.post("/api/separacao/enviar", headers=admin, json={"ids": [pid]})
    assert "vencido" in r.json()["erros"][0]["erro"]
    assert (await db.lotes_central.find_one({"_id": "lote-1001"}))["quantidade"] == 10
