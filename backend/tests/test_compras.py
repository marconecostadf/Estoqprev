"""Etapa 2.2 — lista de compra compartilhada (uso no mercado)."""
import asyncio
import json
from datetime import timedelta

import pytest

from app.routers.central import hoje
from app.tempo_real import canais

from .test_lista_compra import cenario, gerar  # noqa: F401  (fixture reaproveitada)


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


class WsFalso:
    """Faz o papel do celular de outra pessoa conectado no canal de compras."""

    def __init__(self):
        self.recebidas = []

    async def accept(self):
        pass

    async def send_text(self, texto):
        self.recebidas.append(json.loads(texto))


@pytest.fixture
async def duas_pessoas(client, admin, criar_funcionario):
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["compras"]})
    _, ana = await criar_funcionario("operador_mercadinho", login="ana.teste", nome="Ana Teste")
    _, bia = await criar_funcionario("operador_mercadinho", login="bia.teste", nome="Bia Teste")
    return ana, bia


async def lista(client, h):
    r = await client.get("/api/compras/lista", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["itens"]


async def preparar(client, admin, cenario, p=8, a=6):  # noqa: F811
    estoque, _ = cenario
    await estoque("P", minimo=p, local=0)
    await estoque("A", minimo=a, local=0)
    await gerar(client, admin)
    return (await lista(client, admin))[0]


async def test_sem_permissao_nao_acessa(client, criar_funcionario):
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/compras/lista", headers=h)).status_code == 403


async def test_sequencia_de_estados_mostra_quem_foi_buscar(client, admin, cenario, duas_pessoas):  # noqa: F811
    ana, bia = duas_pessoas
    item = await preparar(client, admin, cenario)
    assert item["situacao"] == "a_comprar" and item["quantidade"] == 14
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana)
    assert r.status_code == 200 and r.json()["situacao"] == "indo_buscar"
    visto_pela_bia = (await lista(client, bia))[0]
    assert visto_pela_bia["indo_buscar_por_nome"] == "Ana Teste"
    # Bia não compra o que a Ana está indo buscar (pedido de 07/12/2026)
    for url in ("avancar", "comprado"):
        r = await client.post(f"/api/compras/itens/{item['id']}/{url}", headers=bia, json={"valor_real_unitario": 8.5})
        assert r.status_code == 409 and r.json()["detail"] == "Outro operador (Ana Teste) está indo buscar este produto."
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana, json={"valor_real_unitario": 8.5})
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "comprado" and r.json()["comprado_por_nome"] == "Ana Teste"
    assert (await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana)).status_code == 422


async def test_tempo_real_avisa_os_outros_conectados(client, admin, cenario, duas_pessoas):  # noqa: F811
    ana, _ = duas_pessoas
    item = await preparar(client, admin, cenario)
    celular_da_bia = WsFalso()
    await canais.entrar("compras", celular_da_bia)
    try:
        await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana)
        aviso = celular_da_bia.recebidas[-1]
        assert aviso["tipo"] == "item" and aviso["item"]["id"] == item["id"]
        assert aviso["item"]["situacao"] == "indo_buscar" and aviso["item"]["indo_buscar_por_nome"] == "Ana Teste"
    finally:
        canais.sair("compras", celular_da_bia)


async def test_dois_cliques_ao_mesmo_tempo_so_um_vale(client, admin, cenario, duas_pessoas):  # noqa: F811
    ana, bia = duas_pessoas
    item = await preparar(client, admin, cenario)
    url, de = f"/api/compras/itens/{item['id']}/avancar", {"de": "a_comprar"}
    r1, r2 = await asyncio.gather(client.post(url, headers=ana, json=de), client.post(url, headers=bia, json=de))
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    assert (await lista(client, admin))[0]["situacao"] == "indo_buscar"


async def test_comprado_entrega_prioritario_primeiro_e_grava_custo_real(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin,
                          json={"quantidade_comprada": 10, "valor_real_unitario": 8.75})
    assert r.status_code == 200, r.text
    assert r.json()["custo_real_unitario"] == 8.75 and r.json()["excedente_central"] == 0
    entregas = {s["mercadinho_id"]: s async for s in db.separacoes.find({"origem": "compra"})}
    assert entregas["P"]["quantidade"] == 8 and entregas["A"]["quantidade"] == 2  # comprou 10 de 14
    assert all(e["situacao"] == "enviada" and e["custo_unitario"] == 8.75 and e["is_test"] for e in entregas.values())
    assert await db.auditoria.find_one({"acao": "compra_registrada"})


async def test_sem_valor_pago_usa_preco_de_compra_calculado(client, admin, cenario):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    assert r.status_code == 200 and r.json()["custo_real_unitario"] == 9.59


async def test_excedente_pede_destino_e_central_passa_pelo_recebimento(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin,
                          json={"quantidade_comprada": 20, "valor_real_unitario": 8.0})
    assert r.status_code == 422 and "6 un a mais" in r.json()["detail"]
    assert (await lista(client, admin))[0]["situacao"] == "indo_buscar"  # nada mudou
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin,
                          json={"quantidade_comprada": 20, "valor_real_unitario": 8.0, "destino_excedente": "central"})
    assert r.status_code == 200 and r.json()["excedente_central"] == 6
    assert not await db.lotes_central.find_one({"produto_codigo": "1001", "quantidade": {"$gt": 0}})  # ainda não entrou
    pend = (await client.get("/api/recebimento-central", headers=admin)).json()
    assert len(pend) == 1 and pend[0]["quantidade"] == 6 and pend[0]["origem"] == "compra_excedente"
    assert pend[0]["origem_nome"] == "Compra (quantidade a mais)" and pend[0]["custo_unitario"] == 8.0
    url = f"/api/recebimento-central/{pend[0]['id']}/confirmar"
    r = await client.post(url, headers=admin, json={"quantidade_recebida": 6})
    assert r.status_code == 422 and "validade" in r.json()["detail"]
    r = await client.post(url, headers=admin, json={"quantidade_recebida": 5, "validade": dia(60), "observacao": "1 amassado"})
    assert r.status_code == 200, r.text
    assert r.json()["divergencia"] == -1 and r.json()["recebido_por_nome"] == "Admin Teste"
    lote = await db.lotes_central.find_one({"produto_codigo": "1001"})
    assert lote["quantidade"] == 5 and lote["validade"] == dia(60) and lote["custo_unitario"] == 8.0
    mov = await db.movimentacoes_central.find_one({"tipo": "entrada_compra"})
    assert mov and mov["quantidade"] == 5 and mov["item_compra_id"] == item["id"]
    assert (await client.post(url, headers=admin, json={"quantidade_recebida": 5, "sem_validade": True})).status_code == 409
    assert (await client.get("/api/recebimento-central", headers=admin)).json() == []
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 422 and "conferiu" in r.json()["detail"]


async def test_desconsiderar_tira_da_fila_sem_mexer_no_saldo(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin,
                      json={"quantidade_comprada": 20, "valor_real_unitario": 8.0, "destino_excedente": "central"})
    pend = (await client.get("/api/recebimento-central", headers=admin)).json()
    assert len(pend) == 1
    lotes_antes = [lt async for lt in db.lotes_central.find({})]
    movs_antes = await db.movimentacoes_central.count_documents({})
    r = await client.post(f"/api/recebimento-central/{pend[0]['id']}/desconsiderar", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "desconsiderado" and r.json()["desconsiderado_por_nome"] == "Admin Teste"
    assert (await client.get("/api/recebimento-central", headers=admin)).json() == []
    assert [lt async for lt in db.lotes_central.find({})] == lotes_antes  # nenhuma quantidade mudou
    assert await db.movimentacoes_central.count_documents({}) == movs_antes
    url = f"/api/recebimento-central/{pend[0]['id']}"
    assert (await client.post(url + "/desconsiderar", headers=admin)).status_code == 409
    assert (await client.post(url + "/confirmar", headers=admin, json={"quantidade_recebida": 6, "sem_validade": True})).status_code == 409
    assert (await client.post("/api/recebimento-central/nao-existe/desconsiderar", headers=admin)).status_code == 404


async def test_excedente_para_um_mercadinho_vira_entrega(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)  # P 8, A 6
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin,
                          json={"quantidade_comprada": 20, "valor_real_unitario": 8.0, "destino_excedente": "A"})
    assert r.status_code == 200, r.text
    assert r.json()["excedente_mercadinho"] == 6 and r.json()["excedente_central"] == 0
    entregas = {s["mercadinho_id"]: s["quantidade"] async for s in db.separacoes.find({"origem": "compra"})}
    assert entregas == {"P": 8, "A": 12}
    assert await db.recebimentos_central.count_documents({}) == 0
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 200 and await db.separacoes.count_documents({"origem": "compra"}) == 0
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin,
                          json={"quantidade_comprada": 20, "destino_excedente": "nao-existe"})
    assert r.status_code == 422


async def test_excedente_soma_no_lote_existente_com_custo_medio(client, admin, cenario, db):  # noqa: F811
    estoque, central = cenario
    await central(0, validade=dia(20), custo=10.0)  # lote zerado (validade antiga)
    await estoque("P", minimo=4, local=0)
    await gerar(client, admin)
    item = (await lista(client, admin))[0]
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin,
                          json={"quantidade_comprada": 6, "valor_real_unitario": 6.0, "destino_excedente": "central"})
    assert r.status_code == 200, r.text
    rec = (await client.get("/api/recebimento-central", headers=admin)).json()[0]
    r = await client.post(f"/api/recebimento-central/{rec['id']}/confirmar", headers=admin, json={"quantidade_recebida": 2, "sem_validade": True})
    assert r.status_code == 200, r.text
    lote = await db.lotes_central.find_one({"produto_codigo": "1001", "quantidade": {"$gt": 0}})
    assert lote["quantidade"] == 2


async def test_voltar_desfaz_compra_entregas_e_central(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin,
                      json={"quantidade_comprada": 20, "valor_real_unitario": 8.0, "destino_excedente": "central"})
    assert await db.recebimentos_central.count_documents({"situacao": "pendente"}) == 1
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 200 and r.json()["situacao"] == "indo_buscar"
    assert "custo_real_unitario" not in r.json()
    assert await db.separacoes.count_documents({"origem": "compra"}) == 0
    assert await db.recebimentos_central.count_documents({}) == 0  # saiu da fila do Recebimento estoque central
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.json()["situacao"] == "a_comprar" and "indo_buscar_por_nome" not in r.json()


async def test_nao_volta_se_mercadinho_ja_recebeu(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await db.separacoes.update_one({"origem": "compra", "mercadinho_id": "P"}, {"$set": {"situacao": "recebida"}})
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 422 and "recebimento" in r.json()["detail"]


async def test_ajustar_quantidade(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    r = await client.put(f"/api/compras/itens/{item['id']}/quantidade", headers=admin, json={"quantidade": 24})
    assert r.status_code == 200 and r.json()["quantidade"] == 24
    assert (await db.auditoria.find_one({"acao": "compra_quantidade_ajustada"}))["detalhes"] == {"antes": 14, "depois": 24}
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin, json={"destino_excedente": "central"})
    r = await client.put(f"/api/compras/itens/{item['id']}/quantidade", headers=admin, json={"quantidade": 5})
    assert r.status_code == 422


async def test_compra_direta_para_o_central(client, admin, cenario, db):  # noqa: F811
    r = await client.post("/api/compras/itens-central", headers=admin, json={"produto_codigo": "1001", "quantidade": 12})
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["destino"] == "central" and item["situacao"] == "a_comprar"
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin, json={"valor_real_unitario": 7.5})
    assert r.status_code == 200 and r.json()["excedente_central"] == 12
    assert await db.separacoes.count_documents({}) == 0
    rec = (await client.get("/api/recebimento-central", headers=admin)).json()[0]
    assert rec["origem"] == "compra_central" and rec["quantidade"] == 12
    await client.post(f"/api/recebimento-central/{rec['id']}/confirmar", headers=admin, json={"quantidade_recebida": 12, "validade": dia(100)})
    lote = await db.lotes_central.find_one({"produto_codigo": "1001"})
    assert lote["quantidade"] == 12 and lote["custo_unitario"] == 7.5
    mov = await db.movimentacoes_central.find_one({"tipo": "entrada_compra"})
    assert mov["origem"] == "Compra da lista para o central"
    r = await client.post("/api/compras/itens-central", headers=admin, json={"produto_codigo": "x", "quantidade": 1})
    assert r.status_code == 422


async def test_compra_feita_desconta_da_proxima_lista(client, admin, cenario):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=admin)
    res = await gerar(client, admin)
    assert [i for i in res["itens_compra"] if i["situacao"] == "a_comprar"] == []


async def test_tempo_real_so_para_quem_tem_permissao(client, admin, criar_funcionario):
    from app.security import usuario_do_token
    assert await usuario_do_token("token-invalido") is None
    _, h = await criar_funcionario("operador_mercadinho")
    sem = await usuario_do_token(h["Authorization"].split()[1])
    assert sem and "compras" not in sem["permissoes"]
    com = await usuario_do_token(admin["Authorization"].split()[1])
    assert "compras" in com["permissoes"]


# --- 03/12/2026: "Comprado" direto, "Não encontrado" e busca por nome para o central ---

async def test_comprado_direto_de_a_comprar_pula_indo_buscar_e_volta_para_a_comprar(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin,
                          json={"valor_real_unitario": 8.5, "de": "a_comprar"})
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "comprado" and r.json()["comprado_por_nome"] == "Admin Teste"
    assert await db.separacoes.count_documents({"origem": "compra"}) == 2
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.status_code == 200 and r.json()["situacao"] == "a_comprar"
    assert await db.separacoes.count_documents({"origem": "compra"}) == 0


async def test_comprado_confere_estado_visto(client, admin, cenario, duas_pessoas):  # noqa: F811
    ana, bia = duas_pessoas
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana)
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=bia, json={"de": "a_comprar"})
    assert r.status_code == 409 and "Ana Teste" in r.json()["detail"]
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=ana, json={"de": "indo_buscar"})
    assert r.status_code == 200 and r.json()["comprado_de"] == "indo_buscar"
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=bia, json={})
    assert r.status_code == 422


async def test_nao_encontrado_fica_com_as_mesmas_acoes_para_outro_mercado(client, admin, cenario, duas_pessoas, db):  # noqa: F811
    ana, bia = duas_pessoas
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana)
    r = await client.post(f"/api/compras/itens/{item['id']}/nao-encontrado", headers=ana, json={"de": "indo_buscar"})
    assert r.status_code == 200, r.text
    assert r.json()["situacao"] == "nao_encontrado" and r.json()["nao_encontrado_por_nome"] == "Ana Teste"
    assert "indo_buscar_por_nome" not in r.json()
    assert await db.auditoria.find_one({"acao": "compra_nao_encontrada"})
    # em outro mercado: vou buscar de novo
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=bia, json={"de": "nao_encontrado"})
    assert r.json()["situacao"] == "indo_buscar" and "nao_encontrado_por_nome" not in r.json()
    await client.post(f"/api/compras/itens/{item['id']}/nao-encontrado", headers=bia)
    # ou comprado direto
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=bia, json={"de": "nao_encontrado"})
    assert r.status_code == 200 and r.json()["situacao"] == "comprado"
    assert (await client.post(f"/api/compras/itens/{item['id']}/nao-encontrado", headers=bia)).status_code == 422
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=bia)
    assert r.json()["situacao"] == "nao_encontrado"
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=bia)
    assert r.json()["situacao"] == "a_comprar"


async def test_nao_encontrado_aparece_na_lista_e_e_recalculado_na_lista_nova(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    await client.post(f"/api/compras/itens/{item['id']}/nao-encontrado", headers=admin)
    assert (await lista(client, admin))[0]["situacao"] == "nao_encontrado"
    r = await client.put(f"/api/compras/itens/{item['id']}/quantidade", headers=admin, json={"quantidade": 3})
    assert r.status_code == 200
    await gerar(client, admin)
    itens = await lista(client, admin)
    assert len(itens) == 1 and itens[0]["situacao"] == "a_comprar" and itens[0]["id"] != item["id"]


async def test_busca_produto_por_nome_para_o_central(client, admin, cenario, criar_funcionario):  # noqa: F811
    r = await client.get("/api/compras/produtos?busca=coca", headers=admin)
    assert r.status_code == 200 and [p["codigo"] for p in r.json()] == ["1001"]
    assert (await client.get("/api/compras/produtos?busca=789", headers=admin)).json() == []
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/compras/produtos?busca=coca", headers=h)).status_code == 403


async def test_peguei_com_filtro_compra_so_a_parte_do_mercadinho(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)  # P (prioritário) 8, A 6
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin,
                          json={"de": "a_comprar", "mercadinho_id": "A", "quantidade_comprada": 6, "valor_real_unitario": 8.0})
    assert r.status_code == 200, r.text
    comprado = r.json()
    assert comprado["situacao"] == "comprado" and comprado["id"] != item["id"] and comprado["separado_de"] == item["id"]
    assert [d["mercadinho_id"] for d in comprado["destinos"]] == ["A"] and comprado["excedente_central"] == 0
    entregas = [s async for s in db.separacoes.find({"origem": "compra"})]
    assert [(s["mercadinho_id"], s["quantidade"]) for s in entregas] == [("A", 6)]
    itens = {i["id"]: i for i in await lista(client, admin)}
    resto = itens[item["id"]]
    assert resto["situacao"] == "a_comprar" and resto["quantidade"] == 8 and [d["mercadinho_id"] for d in resto["destinos"]] == ["P"]
    # mercadinho que não está no item
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin, json={"mercadinho_id": "B"})
    assert r.status_code == 200  # um destino só: compra o item inteiro normalmente


async def test_base_de_categorias_vem_dos_produtos_e_junta_escritas_diferentes(client, admin, cenario, db, criar_funcionario):  # noqa: F811
    await db.produtos.update_one({"_id": "p1"}, {"$set": {"categoria": "congelados"}})
    await db.produtos.insert_many([
        {"_id": "pc1", "codigo": "9001", "nome": "TESTE Pizza", "categoria": "Congelados", "is_test": True},
        {"_id": "pc2", "codigo": "9002", "nome": "TESTE Lasanha", "categoria": " Congelados ", "is_test": True},
        {"_id": "pc3", "codigo": "9003", "nome": "TESTE Sabão", "categoria": "Limpeza", "is_test": True},
        {"_id": "pc4", "codigo": "9004", "nome": "TESTE Feijão", "categoria": "Mercearia", "is_test": True},
        {"_id": "pc5", "codigo": "9005", "nome": "TESTE Água", "categoria": "Bebidas", "is_test": True},
        {"_id": "pc6", "codigo": "9006", "nome": "TESTE Sem", "is_test": True},
    ])
    r = await client.get("/api/compras/categorias", headers=admin)
    assert r.status_code == 200, r.text
    assert [(c["nome"], c["produtos"]) for c in r.json()] == [
        ("Bebidas", 1), ("Congelados", 3), ("Limpeza", 1), ("Mercearia", 1)]
    # o item da lista com a categoria escrita de outro jeito sai com o nome da base
    estoque, _ = cenario
    await estoque("P", minimo=8, local=0)
    await gerar(client, admin)
    await db.itens_compra.update_many({"ativa": True}, {"$set": {"categoria": "CONGELADOS"}})
    r = (await client.get("/api/compras/lista", headers=admin)).json()
    assert {i["categoria"] for i in r["itens"]} == {"Congelados"}
    assert "Congelados" in [c["nome"] for c in r["categorias"]]
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/compras/categorias", headers=h)).status_code == 403


async def test_nao_comprar_vai_para_a_aba_e_volta(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)
    r = await client.post(f"/api/compras/itens/{item['id']}/nao-comprar", headers=admin, json={"de": "a_comprar"})
    assert r.status_code == 200 and r.json()["situacao"] == "nao_comprar" and r.json()["nao_comprar_por_nome"] == "Admin Teste"
    r = await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin, json={})
    assert r.status_code == 422 and "Voltar" in r.json()["detail"]
    r = await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    assert r.json()["situacao"] == "a_comprar" and "nao_comprar_por_nome" not in r.json()
    await client.post(f"/api/compras/itens/{item['id']}/nao-comprar", headers=admin)
    await gerar(client, admin)  # lista nova: volta como A comprar se ainda precisar
    nova = await lista(client, admin)
    assert len(nova) == 1 and nova[0]["situacao"] == "a_comprar" and nova[0]["id"] != item["id"]


async def test_valor_pago_acima_do_previsto_vai_para_acertar_preco(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)  # compra prevista 9,59
    await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin, json={"valor_real_unitario": 9.59})
    assert (await client.get("/api/compras/acertar-preco", headers=admin)).json() == []
    await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin, json={"valor_real_unitario": 11.0})
    ac = (await client.get("/api/compras/acertar-preco", headers=admin)).json()
    assert len(ac) == 1 and ac[0]["preco_previsto"] == 9.59 and ac[0]["valor_pago"] == 11.0 and ac[0]["quantidade"] == 14
    r = await client.post(f"/api/compras/acertar-preco/{ac[0]['id']}", headers=admin)
    assert r.status_code == 200 and r.json()["acertado_por_nome"] == "Admin Teste"
    assert (await client.get("/api/compras/acertar-preco", headers=admin)).json() == []
    assert (await client.post(f"/api/compras/acertar-preco/{ac[0]['id']}", headers=admin)).status_code == 409


async def test_abastecimento_do_central_vai_para_o_recebimento(client, admin, cenario, db, criar_funcionario):  # noqa: F811
    r = await client.post("/api/compras/abastecimento", headers=admin,
                          json={"produto_codigo": "1001", "quantidade": 30, "valor_unitario": 12.0})
    assert r.status_code == 201, r.text
    rec = (await client.get("/api/recebimento-central", headers=admin)).json()
    assert len(rec) == 1 and rec[0]["origem"] == "abastecimento" and rec[0]["quantidade"] == 30 and rec[0]["custo_unitario"] == 12.0
    assert len((await client.get("/api/compras/acertar-preco", headers=admin)).json()) == 1  # 12,00 > previsto
    assert (await client.post("/api/compras/abastecimento", headers=admin,
                              json={"produto_codigo": "x", "quantidade": 1, "valor_unitario": 1})).status_code == 422
    _, sem = await criar_funcionario("operador_mercadinho", login="sem.rec")
    assert (await client.get("/api/recebimento-central", headers=sem)).status_code == 403
    merc = (await client.get("/api/compras/mercadinhos", headers=admin)).json()
    assert {m["id"] for m in merc} >= {"P", "A"}


async def test_acertar_preco_calcula_venda_e_aceita_compra_editada(client, admin, cenario, db):  # noqa: F811
    item = await preparar(client, admin, cenario)  # compra prevista 9,59; percentual de custo 60%
    await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin, json={"valor_real_unitario": 12.0})
    ac = (await client.get("/api/compras/acertar-preco", headers=admin)).json()[0]
    assert ac["percentual_custo"] == 60 and ac["preco_venda_calculado"] == 20.0   # 12,00 / 60%
    # o operador corrige o preço de compra: a venda é recalculada e as duas ficam gravadas
    r = await client.post(f"/api/compras/acertar-preco/{ac['id']}", headers=admin, json={"preco_compra": 9.59})
    assert r.status_code == 200, r.text
    assert r.json()["preco_compra_acertado"] == 9.59 and r.json()["preco_venda_acertado"] == 15.98
    # sem preço editado, vale o valor pago
    await client.post(f"/api/compras/itens/{item['id']}/voltar", headers=admin)
    await client.post(f"/api/compras/itens/{item['id']}/comprado", headers=admin, json={"valor_real_unitario": 6.0})
    ac = (await client.get("/api/compras/acertar-preco", headers=admin)).json()
    assert ac == []  # 6,00 não passou do previsto
    assert (await client.post("/api/compras/acertar-preco/nao-existe", headers=admin)).status_code == 404


async def test_finalizar_compra_do_operador_vai_para_o_historico(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    await estoque("P", minimo=8, local=0)
    await estoque("A", minimo=6, local=0)
    await estoque("A", minimo=4, local=0, codigo="2002")
    await gerar(client, admin)
    itens = {i["produto_codigo"]: i for i in await lista(client, admin)}
    # nada comprado: não tem o que finalizar
    r = await client.post("/api/compras/finalizar", headers=admin, json={})
    assert r.status_code == 422 and "comprados" in r.json()["detail"]
    # compra 16 de Coca (14 pedidas: 8 P + 6 A; 2 a mais para o central) e vai buscar o outro produto
    r = await client.post(f"/api/compras/itens/{itens['1001']['id']}/comprado", headers=admin,
                          json={"quantidade_comprada": 16, "valor_real_unitario": 9.0, "destino_excedente": "central"})
    assert r.status_code == 200, r.text
    await client.post(f"/api/compras/itens/{itens['2002']['id']}/avancar", headers=admin, json={})
    await client.post("/api/compras/abastecimento", headers=admin, json={"produto_codigo": "1001", "quantidade": 5, "valor_unitario": 8.0})
    prev = (await client.get("/api/compras/minha-compra", headers=admin)).json()
    assert (prev["comprados"], prev["indo_buscar"], prev["abastecimentos"], prev["outros_operadores"]) == (1, 1, 1, [])
    r = await client.post("/api/compras/finalizar", headers=admin, json={})
    assert r.status_code == 201, r.text
    fim = r.json()
    assert fim["operador_nome"] == "Admin Teste" and fim["voltaram_a_comprar"] == 1 and fim["total"] == 16 * 9.0 + 5 * 8.0
    it = fim["itens"][0]
    assert it["produto_codigo"] == "1001" and it["quantidade_comprada"] == 16 and it["estoque_central"] == 2
    assert sorted((e["mercadinho_id"], e["quantidade"]) for e in it["entregas"]) == [("A", 6), ("P", 8)]
    assert fim["abastecimentos"][0]["quantidade"] == 5
    assert [m["mercadinho_id"] for m in fim["mercadinhos"]] == ["A", "P"]
    # na lista fica só o não comprado (o que estava indo buscar volta para A comprar)
    restou = await lista(client, admin)
    assert [(i["produto_codigo"], i["situacao"]) for i in restou] == [("2002", "a_comprar")]
    # histórico e marca de finalização dos mercadinhos (quebras)
    hist = (await client.get("/api/compras/historico", headers=admin)).json()
    assert len(hist) == 1 and hist[0]["id"] == fim["id"]
    fins = {f["mercadinho_id"]: f for f in (await client.get("/api/compras/finalizacoes", headers=admin)).json()}
    assert fins["P"]["finalizada_em"] and fins["A"]["finalizada_em"] and fins["B"]["finalizada_em"] is None
    # o abastecimento já finalizado não entra de novo
    assert (await client.post("/api/compras/finalizar", headers=admin, json={})).status_code == 422


async def test_finalizar_com_outro_operador_pede_confirmacao(client, admin, cenario, duas_pessoas):  # noqa: F811
    ana, bia = duas_pessoas
    estoque, _ = cenario
    await estoque("P", minimo=8, local=0)
    await estoque("P", minimo=4, local=0, codigo="2002")
    await gerar(client, admin)
    itens = {i["produto_codigo"]: i for i in await lista(client, admin)}
    await client.post(f"/api/compras/itens/{itens['1001']['id']}/comprado", headers=ana, json={"valor_real_unitario": 9.0})
    await client.post(f"/api/compras/itens/{itens['2002']['id']}/avancar", headers=bia, json={})
    assert (await client.get("/api/compras/minha-compra", headers=ana)).json()["outros_operadores"] == ["Bia Teste"]
    r = await client.post("/api/compras/finalizar", headers=ana, json={})
    assert r.status_code == 409 and "O outro operador está ciente?" in r.json()["detail"] and "Bia Teste" in r.json()["detail"]
    assert len(await lista(client, admin)) == 2  # nada saiu
    r = await client.post("/api/compras/finalizar", headers=ana, json={"outros_cientes": True})
    assert r.status_code == 201 and r.json()["outros_operadores"] == ["Bia Teste"]
    # o item que a Bia está indo buscar continua com ela
    assert [(i["produto_codigo"], i["situacao"], i["indo_buscar_por_nome"]) for i in await lista(client, admin)] == \
        [("2002", "indo_buscar", "Bia Teste")]


async def test_transferir_nao_encontrados_so_com_a_comprar_vazio(client, admin, cenario, duas_pessoas, db):  # noqa: F811
    ana, _ = duas_pessoas
    item = await preparar(client, admin, cenario)
    url = "/api/compras/nao-encontrados/transferir"
    # nada em "Não encontrados"... mas há item em "A comprar": o bloqueio vem primeiro e explica como resolver
    r = await client.post(url, headers=ana)
    assert r.status_code == 422 and "ainda tem 1 item" in r.json()["detail"] and "Como resolver" in r.json()["detail"]
    await client.post(f"/api/compras/itens/{item['id']}/nao-encontrado", headers=ana)
    r = await client.post(url, headers=ana)
    assert r.status_code == 200, r.text
    assert r.json()["transferidos"] == 1
    novo = r.json()["itens"][0]
    assert novo["situacao"] == "a_comprar" and "nao_encontrado_por_nome" not in novo
    assert await db.auditoria.find_one({"acao": "compra_nao_encontrados_transferidos"})
    # de novo: "A comprar" tem o item, então bloqueia
    assert (await client.post(url, headers=ana)).status_code == 422
    # com "A comprar" vazio e nada não encontrado: avisa que não há o que transferir
    await client.post(f"/api/compras/itens/{item['id']}/nao-comprar", headers=ana)
    r = await client.post(url, headers=ana)
    assert r.status_code == 422 and "Não há itens" in r.json()["detail"]


async def test_transferir_nao_encontrados_exige_permissao(client, criar_funcionario):
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.post("/api/compras/nao-encontrados/transferir", headers=h)).status_code == 403


async def test_historico_guarda_so_90_dias(client, admin, db):
    from datetime import datetime, timedelta, timezone
    agora = datetime.now(timezone.utc)
    for cid, dias in [("velha", 91), ("limite", 89), ("nova", 1)]:
        await db.compras_finalizadas.insert_one({"_id": cid, "operador_nome": "Admin Teste", "finalizada_em": agora - timedelta(days=dias),
                                                 "itens": [], "abastecimentos": [], "total": 0, "is_test": True})
    hist = (await client.get("/api/compras/historico", headers=admin)).json()
    assert [c["id"] for c in hist] == ["nova", "limite"]
    assert await db.compras_finalizadas.count_documents({"_id": "velha"}) == 0
