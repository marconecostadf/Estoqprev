"""Fase 4 — pessoas, orçamento, cobrança (Asaas simulada), pendências e síndico."""
import asyncio
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import pytest

from app import asaas
from app.config import settings

from .test_lista_compra import cenario  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
TOKEN = "token-webhook-teste"


@pytest.fixture
async def base(db, cenario):  # noqa: F811
    """Mercadinho P com síndico; tabela de preços: Coca 6,00 e Pipoca 5,00. Acréscimo padrão: 10%."""
    estoque, _ = cenario
    await estoque("P", minimo=12, local=10, preco_venda=6.0)
    await db.produtos.insert_one({"_id": "p2", "codigo": "2001", "nome": "TESTE Pipoca Bacon", "is_test": True})
    await db.precos_mercadinho.insert_one({"_id": "pr2", "mercadinho_id": "P", "produto_codigo": "2001", "nome": "TESTE Pipoca Bacon",
                                           "preco_venda": 5.0, "is_test": True})
    await db.mercadinhos.update_one({"_id": "P"}, {"$set": {"sindico_nome": "Sr. João", "sindico_telefone": "5561988887777"}})


@pytest.fixture
def asaas_simulado(monkeypatch):
    criados, cancelados = [], []

    async def criar(valor, nome, descricao, referencia, dias=7):
        criados.append({"valor": valor, "referencia": referencia, "dias": dias})
        return {"id": f"link-{len(criados)}", "url": f"https://sandbox.asaas.com/c/link-{len(criados)}"}

    async def cancelar(link_id):
        cancelados.append(link_id)
    monkeypatch.setattr(asaas, "criar_link", criar)
    monkeypatch.setattr(asaas, "cancelar_link", cancelar)
    monkeypatch.setattr(settings, "asaas_webhook_token", TOKEN)
    return criados, cancelados


async def nova_pessoa(client, h, **campos):
    r = await client.post("/api/pessoas", headers=h, data={"mercadinho_id": "P", **campos},
                          files={"foto": ("camera.png", PNG, "image/png")})
    assert r.status_code == 201, r.text
    return r.json()


async def orcamento_fechado(client, h, pessoa_id, itens):
    o = (await client.get(f"/api/pessoas/{pessoa_id}/orcamento", headers=h)).json()
    r = await client.put(f"/api/orcamentos/{o['id']}/itens", headers=h, json={"itens": itens})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/orcamentos/{o['id']}/fechar", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def webhook(client, evento, payment_id, link_id, valor, evento_id=None):
    corpo = {"id": evento_id or f"evt-{evento}-{payment_id}", "event": evento,
             "payment": {"id": payment_id, "paymentLink": link_id, "value": valor, "billingType": "PIX"}}
    return await client.post("/api/asaas/webhook", json=corpo, headers={"asaas-access-token": TOKEN})


async def test_pessoa_com_foto_obrigatoria_e_video(client, admin, base, db):
    r = await client.post("/api/pessoas", headers=admin, data={"mercadinho_id": "P"})
    assert r.status_code == 422  # sem foto
    r = await client.post("/api/pessoas", headers=admin, data={"mercadinho_id": "P"}, files={"foto": ("x.txt", b"oi", "text/plain")})
    assert r.status_code == 422
    p = await nova_pessoa(client, admin, apartamento="Bloco B 203")
    assert p["nome"] is None and p["tem_foto"] and not p["tem_video"] and p["mercadinho_nome"] == "Mercadinho P"
    foto = await client.get(f"/api/pessoas/{p['id']}/midia/foto", headers=admin)
    assert foto.status_code == 200 and foto.content == PNG
    r = await client.put(f"/api/pessoas/{p['id']}/midia/video", headers=admin, files={"arquivo": ("momento.mp4", b"v" * 500, "video/mp4")})
    assert r.status_code == 200 and r.json()["tem_video"]
    assert (await client.get(f"/api/pessoas/{p['id']}/midia/video", headers=admin)).content == b"v" * 500
    r = await client.put(f"/api/pessoas/{p['id']}", headers=admin, json={"nome": "Carlos", "telefone": "(61) 99999-1234"})
    assert r.json()["nome"] == "Carlos" and r.json()["telefone"] == "5561999991234"
    assert await db.midias.files.count_documents({"metadata.is_test": True}) == 2


async def test_orcamento_preco_de_venda_e_acrescimo(client, admin, base, db):
    p = await nova_pessoa(client, admin, nome="Carlos")
    o = (await client.get(f"/api/pessoas/{p['id']}/orcamento", headers=admin)).json()
    prods = (await client.get(f"/api/orcamentos/{o['id']}/produtos", headers=admin)).json()
    assert {(x["produto_nome"], x["preco_venda"]) for x in prods} == {("TESTE Coca", 6.0), ("TESTE Pipoca Bacon", 5.0)}
    assert {(x["produto_nome"], x["preco_cobrado"]) for x in prods} == {("TESTE Coca", 6.6), ("TESTE Pipoca Bacon", 5.5)}
    r = await client.put(f"/api/orcamentos/{o['id']}/itens", headers=admin,
                         json={"itens": [{"produto_codigo": "1001", "quantidade": 2}, {"produto_codigo": "2001", "quantidade": 1},
                                         {"produto_codigo": "1001", "quantidade": 1}]})
    o = r.json()
    # o acréscimo (10%) já entra no preço de cada produto: Coca 6,60 e Pipoca 5,50
    assert o["total"] == 25.3 and o["acrescimo"] == 2.3 and o["unidades"] == 4 and o["situacao"] == "aberto"
    assert {(i["produto_codigo"], i["preco_cobrado"]) for i in o["itens"]} == {("1001", 6.6), ("2001", 5.5)}
    f = (await client.post(f"/api/orcamentos/{o['id']}/fechar", headers=admin)).json()
    assert f["situacao"] == "pendente" and f["percentual_acrescimo"] == 10.0 and f["acrescimo"] == 2.3 and f["total"] == 25.3 and f["saldo"] == 25.3
    r = await client.put(f"/api/orcamentos/{o['id']}/itens", headers=admin, json={"itens": []})
    # fechado pode ser alterado enquanto houver saldo (03/12/2026), mas não pode ficar sem produto retirado
    assert r.status_code == 422 and "pelo menos um produto retirado" in r.json()["detail"]


async def test_whatsapp_com_lista_sem_valor_unitario(client, admin, base, asaas_simulado):
    p = await nova_pessoa(client, admin, nome="Carlos", telefone="61 99999-1234")
    o = await orcamento_fechado(client, admin, p["id"], [{"produto_codigo": "1001", "quantidade": 2}, {"produto_codigo": "2001", "quantidade": 1}])
    d = (await client.get(f"/api/cobranca/orcamentos/{o['id']}", headers=admin)).json()
    assert d["whatsapp_texto"] == ("Olá, Carlos! No mercadinho Mercadinho P houve retirada de produtos e o pagamento não foi concluído:\n"
                                   "• 2x TESTE Coca\n• 1x TESTE Pipoca Bacon\nTotal: R$ 18,70. Para regularizar, responda esta mensagem.")
    assert "6,00" not in d["whatsapp_texto"]
    d = (await client.post(f"/api/cobranca/orcamentos/{o['id']}/link", headers=admin, json={})).json()
    assert d["link_ativo"]["valor"] == 18.7 and d["whatsapp_texto"].endswith("pague por este link: https://sandbox.asaas.com/c/link-1")
    assert d["whatsapp_url"].startswith("https://wa.me/5561999991234?text=")
    assert unquote(d["whatsapp_url"].split("text=")[1]) == d["whatsapp_texto"]


async def test_pagamento_parcial_webhook_duplicado_e_cancelado(client, admin, base, asaas_simulado, db):
    criados, cancelados = asaas_simulado
    p = await nova_pessoa(client, admin, nome="Carlos")
    o = await orcamento_fechado(client, admin, p["id"], [{"produto_codigo": "1001", "quantidade": 5}])  # 30 + 10% = 33
    oid = o["id"]
    r = await client.post(f"/api/cobranca/orcamentos/{oid}/link", headers=admin, json={"valor": 40})
    assert r.status_code == 422  # passa do saldo
    await client.post(f"/api/cobranca/orcamentos/{oid}/link", headers=admin, json={"valor": 13})
    assert criados[-1]["valor"] == 13 and criados[-1]["dias"] == 7
    assert (await client.post("/api/asaas/webhook", json={"event": "PAYMENT_CONFIRMED"})).status_code == 401
    r = await webhook(client, "PAYMENT_CONFIRMED", "pay_1", "link-1", 13)
    assert r.json()["aplicado"] is True
    d = (await client.get(f"/api/cobranca/orcamentos/{oid}", headers=admin)).json()
    assert d["situacao"] == "pendente" and d["pago"] == 13 and d["saldo"] == 20  # parcial: continua pendente
    # o mesmo aviso duas vezes, e o RECEIVED depois do CONFIRMED, não duplicam
    assert (await webhook(client, "PAYMENT_CONFIRMED", "pay_1", "link-1", 13)).json()["duplicado"] is True
    assert (await webhook(client, "PAYMENT_RECEIVED", "pay_1", "link-1", 13)).json()["aplicado"] is False
    assert (await db.orcamentos.find_one({"_id": oid}))["pago"] == 13
    # link do restante e pagamento: recuperado
    d = (await client.post(f"/api/cobranca/orcamentos/{oid}/link", headers=admin, json={})).json()
    assert criados[-1]["valor"] == 20
    await webhook(client, "PAYMENT_RECEIVED", "pay_2", "link-2", 20)
    o = await db.orcamentos.find_one({"_id": oid})
    assert o["situacao"] == "pago" and o["saldo"] == 0 and o["pago_em"]
    pend = (await client.get("/api/cobranca/pendencias", headers=admin)).json()
    assert pend["pendencias"] == []
    # estorno do segundo pagamento: volta às pendências
    r = await webhook(client, "PAYMENT_REFUNDED", "pay_2", "link-2", 20)
    assert r.json()["estornado"] is True
    o = await db.orcamentos.find_one({"_id": oid})
    assert o["situacao"] == "pendente" and o["saldo"] == 20
    pend = (await client.get("/api/cobranca/pendencias", headers=admin)).json()
    assert [x["id"] for x in pend["pendencias"]] == [oid] and pend["total_pendente"] == 20


async def test_link_novo_cancela_o_anterior_e_vencido(client, admin, base, asaas_simulado, db):
    criados, cancelados = asaas_simulado
    p = await nova_pessoa(client, admin)
    o = await orcamento_fechado(client, admin, p["id"], [{"produto_codigo": "1001", "quantidade": 2}])
    await client.post(f"/api/cobranca/orcamentos/{o['id']}/link", headers=admin, json={})
    await client.post(f"/api/cobranca/orcamentos/{o['id']}/link", headers=admin, json={})
    assert cancelados == ["link-1"]
    await db.cobrancas.update_one({"asaas_id": "link-2"}, {"$set": {"vence_em": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    d = (await client.get(f"/api/cobranca/orcamentos/{o['id']}", headers=admin)).json()
    assert d["link_ativo"] is None and {c["situacao"] for c in d["links"]} == {"cancelada", "vencida"}
    assert d["whatsapp_texto"].endswith("responda esta mensagem.")


async def test_pagamento_manual_e_indicadores(client, admin, base, asaas_simulado, db):
    p = await nova_pessoa(client, admin)
    o = await orcamento_fechado(client, admin, p["id"], [{"produto_codigo": "2001", "quantidade": 2}])  # 11,00
    r = await client.post(f"/api/cobranca/orcamentos/{o['id']}/pagamentos", headers=admin, json={"valor": 5, "forma": "dinheiro"})
    assert r.status_code == 201 and r.json()["saldo"] == 6.0
    ind = (await client.get("/api/cobranca/indicadores", headers=admin)).json()
    assert ind["recuperado"] == 5 and ind["pendente"] == 6 and ind["por_mercadinho"][0]["mercadinho_nome"] == "Mercadinho P"
    assert (await client.get("/api/cobranca/indicadores?mercadinho_id=A", headers=admin)).json()["recuperado"] == 0


async def test_foto_para_o_sindico_sem_lista(client, admin, base, asaas_simulado, db):
    p = await nova_pessoa(client, admin)
    await orcamento_fechado(client, admin, p["id"], [{"produto_codigo": "1001", "quantidade": 2}])
    r = await client.post(f"/api/pessoas/{p['id']}/envios-sindico", headers=admin, json={"canal": "whatsapp_pc"})
    assert r.status_code == 201
    d = r.json()
    assert "Coca" not in d["texto"] and "R$" not in d["texto"] and "reconhecimento" in d["texto"] and "Sr. João" in d["texto"]
    assert d["whatsapp_url"].startswith("https://wa.me/5561988887777?text=")
    det = (await client.get(f"/api/pessoas/{p['id']}", headers=admin)).json()
    e = det["envios_sindico"][0]
    assert e["sindico_nome"] == "Sr. João" and e["funcionario_nome"] == "Admin Teste" and e["canal"] == "whatsapp_pc" and e["data"]
    assert await db.auditoria.find_one({"acao": "foto_enviada_sindico"})


async def test_foto_e_video_apagados_90_dias_depois_de_pago(client, admin, base, asaas_simulado, db):
    from app.routers.pessoas import apagar_midias_vencidas
    pago = await nova_pessoa(client, admin)
    devendo = await nova_pessoa(client, admin)
    await client.put(f"/api/pessoas/{pago['id']}/midia/video", headers=admin, files={"arquivo": ("m.mp4", b"v" * 10, "video/mp4")})
    o = await orcamento_fechado(client, admin, pago["id"], [{"produto_codigo": "2001", "quantidade": 1}])
    await client.post(f"/api/cobranca/orcamentos/{o['id']}/pagamentos", headers=admin, json={"valor": 5.5, "forma": "pix"})
    await orcamento_fechado(client, admin, devendo["id"], [{"produto_codigo": "2001", "quantidade": 1}])
    agora = datetime.now(timezone.utc)
    assert await apagar_midias_vencidas(agora + timedelta(days=89)) == 0
    assert await apagar_midias_vencidas(agora + timedelta(days=91)) == 1
    assert (await client.get(f"/api/pessoas/{pago['id']}/midia/foto", headers=admin)).status_code == 404
    assert (await client.get(f"/api/pessoas/{devendo['id']}/midia/foto", headers=admin)).status_code == 200
    assert await db.midias.files.count_documents({"metadata.pessoa_id": pago["id"]}) == 0


async def test_permissoes(client, admin, base, criar_funcionario, db):
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/pessoas", headers=h)).status_code == 403
    assert (await client.get("/api/cobranca/pendencias", headers=h)).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["cobranca"]}})
    assert (await client.get("/api/pessoas", headers=h)).status_code == 200  # vê a foto para cobrar
    r = await client.post("/api/pessoas", headers=h, data={"mercadinho_id": "P"}, files={"foto": ("c.png", PNG, "image/png")})
    assert r.status_code == 403


async def test_sindico_no_cadastro_do_mercadinho(client, admin, db):
    r = await client.post("/api/mercadinhos", headers=admin, json={"nome": "TESTE Lago", "sindico_nome": "Ana", "sindico_telefone": "(61) 98888-7777"})
    assert r.status_code == 201 and r.json()["sindico_telefone"] == "5561988887777"
    r = await client.put(f"/api/mercadinhos/{r.json()['id']}", headers=admin, json={"sindico_telefone": "123"})
    assert r.status_code == 422


async def test_comparar_foto_lado_a_lado_e_automatico(client, admin, base, asaas_simulado, monkeypatch):
    from app import rostos
    devendo = await nova_pessoa(client, admin, nome="Devendo")
    await orcamento_fechado(client, admin, devendo["id"], [{"produto_codigo": "2001", "quantidade": 1}])
    outra = await nova_pessoa(client, admin, nome="Outra")
    r = await client.post("/api/pessoas/comparar", headers=admin, data={"mercadinho_id": "P"}, files={"foto": ("n.png", PNG, "image/png")})
    d = r.json()
    assert d["rosto_encontrado"] is False  # foto sem rosto: só lado a lado
    assert [c["nome"] for c in d["candidatos"]] == ["Devendo", "Outra"]  # quem deve primeiro
    monkeypatch.setattr(rostos, "disponivel", lambda: True)

    async def assinatura(dados):
        return [1.0, 0.0]
    monkeypatch.setattr(rostos, "assinatura_da_foto", assinatura)
    await nova_pessoa(client, admin, nome="Sem assinatura ainda")  # ganha [1, 0] no cadastro
    monkeypatch.setattr(rostos, "comparar", lambda v, outros: 91 if outros else 0)
    d = (await client.post("/api/pessoas/comparar", headers=admin, data={"mercadinho_id": "P"}, files={"foto": ("n.png", PNG, "image/png")})).json()
    assert d["automatico"] is True and d["candidatos"][0]["semelhanca"] == 91


async def test_lista_de_pessoas_com_saldo(client, admin, base, asaas_simulado):
    p = await nova_pessoa(client, admin, nome="Carlos", apartamento="B-203")
    await orcamento_fechado(client, admin, p["id"], [{"produto_codigo": "2001", "quantidade": 2}])
    d = (await client.get("/api/pessoas?busca=b-203", headers=admin)).json()
    assert [(x["nome"], x["saldo_pendente"]) for x in d["pessoas"]] == [("Carlos", 11.0)]


async def test_produtos_do_orcamento_vem_do_estoque_central(client, admin, base, db):
    """05/12/2026: a lista do orçamento (e da ocorrência) traz os produtos do Estoque central, com o nome de lá;
    preço do planograma do mercadinho e, se faltar, o do central. Sem preço nenhum aparece, mas não lança."""
    await db.produtos_central.insert_many([
        {"_id": "c1", "produto_codigo": "1001", "nome": "TESTE Coca Lata 350", "preco_venda": 7.0, "ativo": True, "is_test": True},
        {"_id": "c3", "produto_codigo": "3001", "nome": "TESTE Chocolate", "preco_venda": 4.0, "ativo": True, "is_test": True},
        {"_id": "c4", "produto_codigo": "4001", "nome": "TESTE Sem preço", "ativo": True, "is_test": True},
        {"_id": "c5", "produto_codigo": "5001", "nome": "TESTE Excluído", "preco_venda": 1.0, "ativo": False, "is_test": True}])
    p = await nova_pessoa(client, admin, nome="Carlos")
    o = (await client.get(f"/api/pessoas/{p['id']}/orcamento", headers=admin)).json()
    prods = {x["produto_codigo"]: x for x in (await client.get(f"/api/orcamentos/{o['id']}/produtos", headers=admin)).json()}
    assert set(prods) == {"1001", "2001", "3001", "4001"}
    assert (prods["1001"]["produto_nome"], prods["1001"]["preco_venda"]) == ("TESTE Coca Lata 350", 6.0)  # preço do mercadinho
    assert (prods["3001"]["preco_venda"], prods["3001"]["preco_cobrado"]) == (4.0, 4.4)  # preço do central
    assert prods["4001"]["preco_venda"] is None
    busca = (await client.get(f"/api/orcamentos/{o['id']}/produtos?busca=choco", headers=admin)).json()
    assert [x["produto_codigo"] for x in busca] == ["3001"]
    r = await client.put(f"/api/orcamentos/{o['id']}/itens", headers=admin, json={"itens": [{"produto_codigo": "3001", "quantidade": 2}]})
    assert r.status_code == 200 and r.json()["itens"][0]["produto_nome"] == "TESTE Chocolate" and r.json()["total"] == 8.8
    r = await client.put(f"/api/orcamentos/{o['id']}/itens", headers=admin, json={"itens": [{"produto_codigo": "4001", "quantidade": 1}]})
    assert r.status_code == 422 and "não tem preço" in r.json()["detail"]


def test_pix_copia_e_cola_igual_ao_exemplo_do_banco_central():
    from app.pix import copia_e_cola, normalizar_chave, txid
    assert copia_e_cola("123e4567-e12b-12d1-a456-426655440000", "Fulano de Tal", "BRASILIA") == (
        "00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-4266554400005204000053039865802BR"
        "5913Fulano de Tal6008BRASILIA62070503***63041D3D")
    assert normalizar_chave("123.456.789-09") == "12345678909" and normalizar_chave("+55 (61) 99999-1234") == "+5561999991234"
    assert normalizar_chave("Loja@Mail.com") == "loja@mail.com"
    assert txid("EP-ação_123" + "x" * 40) == ("EPacao123" + "x" * 40)[:25]


async def test_cobranca_em_lote_pix_estatico_baixa_manual(client, admin, base, asaas_simulado, db):
    """Pedido 15/12/2026: marcar várias pendências e gerar o Pix copia e cola de todas, para baixa manual."""
    criados, _ = asaas_simulado
    ana = await orcamento_fechado(client, admin, (await nova_pessoa(client, admin, nome="Ana", telefone="61 99999-1234"))["id"],
                                  [{"produto_codigo": "1001", "quantidade": 2}])  # 13,20
    bruno = await orcamento_fechado(client, admin, (await nova_pessoa(client, admin, nome="Bruno"))["id"],
                                    [{"produto_codigo": "2001", "quantidade": 2}])  # 11,00
    ids = {"orcamento_ids": [ana["id"], bruno["id"], "nao-existe", ana["id"]]}
    r = await client.post("/api/cobranca/pix-lote", headers=admin, json=ids)
    assert r.status_code == 422 and "Parâmetros" in r.json()["detail"]  # sem chave Pix
    r = await client.put("/api/parametros", headers=admin, json={"pix_nome": "Mercadinho de Teste Longo Demais"})
    assert r.status_code == 422
    r = await client.put("/api/parametros", headers=admin, json={"pix_chave": "12.345.678/0001-95", "pix_nome": "Mercadinhos Prev", "pix_cidade": "Brasília"})
    assert r.status_code == 200 and r.json()["pix_cidade"] == "Brasília"
    r = await client.post("/api/cobranca/pix-lote", headers=admin, json=ids)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["gerados"] == 2 and d["erros"] == [{"orcamento_id": "nao-existe", "pessoa_nome": "Pessoa não identificada", "erro": "Orçamento não encontrado."}]
    assert criados == []  # nada vai para a Asaas
    assert d["recebedor"] == {"nome": "Mercadinhos Prev", "cidade": "Brasília", "chave": "12345678000195"} and d["gerado_por_nome"]
    a = next(x for x in d["pendencias"] if x["id"] == ana["id"])
    assert a["evento_em"] == a["fechado_em"] and a["ocorrencia_numero"] is None  # sem ocorrência: data do fechamento
    assert a["baixa_manual"] is True and a["pix"]["valor"] == 13.2 and not a["pix"]["desatualizado"]
    cod = a["pix"]["codigo"]
    assert "0014br.gov.bcb.pix011412345678000195" in cod and "540513.20" in cod and "5916Mercadinhos Prev" in cod
    assert "6008Brasilia" in cod and a["pix"]["identificador"] in cod and a["pix"]["identificador"].startswith("EP")
    assert a["whatsapp_texto"].endswith(f"pague pelo Pix copia e cola abaixo:\n{cod}")
    assert unquote(a["whatsapp_url"].split("text=")[1]) == a["whatsapp_texto"]
    # com ocorrência: a data do evento é a da ocorrência (a que vai no relatório em PDF)
    quando = datetime(2026, 12, 1, 13, 30, tzinfo=timezone.utc)
    await db.ocorrencias.insert_one({"_id": "oc-teste", "numero": 7, "data_hora": quando, "is_test": True})
    await db.orcamentos.update_one({"_id": bruno["id"]}, {"$set": {"ocorrencia_id": "oc-teste"}})
    b = (await client.get(f"/api/cobranca/orcamentos/{bruno['id']}", headers=admin)).json()
    assert b["ocorrencia_numero"] == 7 and b["evento_em"].startswith("2026-12-01T13:30")
    # baixa manual: pagou uma parte, o Pix antigo fica desatualizado; o lote gera outro do saldo
    await client.post(f"/api/cobranca/orcamentos/{ana['id']}/pagamentos", headers=admin, json={"valor": 3.2, "forma": "pix"})
    a = (await client.get(f"/api/cobranca/orcamentos/{ana['id']}", headers=admin)).json()
    assert a["pix"]["desatualizado"] and a["whatsapp_texto"].endswith("responda esta mensagem.")
    a = (await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": [ana["id"]]})).json()["pendencias"][0]
    assert a["pix"]["valor"] == 10 and "540510.00" in a["pix"]["codigo"]
    # baixa do Pix inteiro: sai das pendências; depois disso não gera mais
    r = await client.post(f"/api/cobranca/orcamentos/{ana['id']}/pagamentos", headers=admin, json={"valor": 10, "forma": "pix", "observacao": "Pix copia e cola"})
    assert r.status_code == 201
    pend = (await client.get("/api/cobranca/pendencias", headers=admin)).json()
    assert [x["id"] for x in pend["pendencias"]] == [bruno["id"]] and pend["pendencias"][0]["baixa_manual"]
    d = (await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": [ana["id"]]})).json()
    assert d["gerados"] == 0 and d["erros"][0]["erro"] == "Não está mais pendente."
    assert (await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": []})).status_code == 422
    assert await db.auditoria.count_documents({"acao": "pix_cobranca_lote"}) == 3


async def test_cobranca_em_lote_exige_login(client, base):
    assert (await client.post("/api/cobranca/pix-lote", json={"orcamento_ids": ["x"]})).status_code == 401


async def test_grupo_da_pessoa_pix_unico_ou_individual_e_baixa(client, admin, base, asaas_simulado, db):
    """Pedido 15/12/2026: várias cobranças da mesma pessoa viram um Pix só com o total (ou um por cobrança); baixa do grupo."""
    await client.put("/api/parametros", headers=admin, json={"pix_chave": "loja@teste.com", "pix_nome": "Mercadinhos Prev", "pix_cidade": "Brasilia"})
    ana = await nova_pessoa(client, admin, nome="Ana", telefone="61 99999-1234")
    o1 = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "1001", "quantidade": 2}])  # 13,20
    o2 = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "2001", "quantidade": 1}])  # 5,50
    bruno = await orcamento_fechado(client, admin, (await nova_pessoa(client, admin, nome="Bruno"))["id"],
                                    [{"produto_codigo": "2001", "quantidade": 2}])  # 11,00
    # um Pix por cobrança
    d = (await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": [o1["id"], o2["id"]], "agrupar": False})).json()
    assert d["gerados"] == 2 and {x["pix"]["valor"] for x in d["pendencias"]} == {13.2, 5.5}
    assert all("grupo_id" not in x["pix"] for x in d["pendencias"])
    # tudo junto: Ana ganha um Pix só de 18,70; Bruno o dele
    d = (await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": [o1["id"], bruno["id"], o2["id"]]})).json()
    assert d["gerados"] == 2
    por = {x["id"]: x for x in d["pendencias"]}
    a1, a2 = por[o1["id"]], por[o2["id"]]
    assert a1["pix"]["codigo"] == a2["pix"]["codigo"] and a1["pix"]["valor"] == 18.7 and "540518.70" in a1["pix"]["codigo"]
    assert a1["pix"]["grupo_id"] and sorted(a1["pix"]["orcamento_ids"]) == sorted([o1["id"], o2["id"]])
    assert a1["pix"]["identificador"].startswith("EPG") and not a1["pix"]["desatualizado"] and a1["baixa_manual"]
    assert por[bruno["id"]]["pix"]["valor"] == 11 and "grupo_id" not in por[bruno["id"]]["pix"]
    t = a1["whatsapp_texto"]
    assert "• 2x TESTE Coca" in t and "• 1x TESTE Pipoca Bacon" in t and "Total: R$ 18,70" in t and t.endswith(a1["pix"]["codigo"])
    assert t.count("Em ") == 2 and a2["whatsapp_texto"] == t
    # Pix individual de uma cobrança do grupo: o Pix do grupo deixa de valer para a outra
    d = (await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": [o2["id"]]})).json()
    assert d["gerados"] == 1 and [x["id"] for x in d["pendencias"]] == [o2["id"]] and not d["pendencias"][0]["pix"]["desatualizado"]
    assert [x["id"] for x in d["afetadas"]] == [o1["id"]] and d["afetadas"][0]["pix"]["desatualizado"]  # a outra volta atualizada
    x = (await client.get(f"/api/cobranca/orcamentos/{o1['id']}", headers=admin)).json()
    assert x["pix"]["desatualizado"] is True
    r = (await client.post("/api/cobranca/baixa-pix", headers=admin, json={"orcamento_ids": [o1["id"]]})).json()
    assert r["baixados"] == 0 and "saldo mudou" in r["erros"][0]["erro"]
    # gera o grupo de novo e dá baixa de uma: as duas são quitadas
    await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": [o1["id"], o2["id"]]})
    r = (await client.post("/api/cobranca/baixa-pix", headers=admin, json={"orcamento_ids": [o2["id"], o1["id"]]})).json()
    assert r["baixados"] == 2 and r["erros"] == [] and r["valor"] == 18.7
    assert {x["situacao"] for x in r["pendencias"]} == {"pago"} and {x["pessoa_nome"] for x in r["pendencias"]} == {"Ana"}
    assert await db.auditoria.count_documents({"acao": "baixa_pix"}) == 2
    for oid in (o1["id"], o2["id"]):
        o = await db.orcamentos.find_one({"_id": oid})
        assert o["situacao"] == "pago" and o["saldo"] == 0
    pags = [p async for p in db.pagamentos.find({"orcamento_id": {"$in": [o1["id"], o2["id"]]}})]
    assert sorted(p["valor"] for p in pags) == [5.5, 13.2] and {p["forma"] for p in pags} == {"pix"}
    pend = (await client.get("/api/cobranca/pendencias", headers=admin)).json()
    assert [x["id"] for x in pend["pendencias"]] == [bruno["id"]]
    # baixa de quem não tem Pix
    sem = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "1001", "quantidade": 1}])
    r = (await client.post("/api/cobranca/baixa-pix", headers=admin, json={"orcamento_ids": [sem["id"]]})).json()
    assert r["baixados"] == 0 and r["erros"][0]["erro"] == "Não há Pix pendente para dar baixa."


async def test_baixa_do_pix_dois_toques_juntos_registra_uma_vez(client, admin, base, db):
    """27/12/2026: a baixa demorava e o segundo toque não pode registrar o pagamento de novo."""
    await client.put("/api/parametros", headers=admin, json={"pix_chave": "loja@teste.com", "pix_nome": "Mercadinhos Prev", "pix_cidade": "Brasilia"})
    ana = await nova_pessoa(client, admin, nome="Ana")
    ids = [(await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "1001", "quantidade": 2}]))["id"] for _ in range(2)]
    await client.post("/api/cobranca/pix-lote", headers=admin, json={"orcamento_ids": ids})
    rs = await asyncio.gather(*[client.post("/api/cobranca/baixa-pix", headers=admin, json={"orcamento_ids": [i]}) for i in ids + ids])
    assert [r.status_code for r in rs] == [200] * 4 and sum(r.json()["baixados"] for r in rs) == 2
    assert await db.pagamentos.count_documents({"orcamento_id": {"$in": ids}}) == 2
    for i in ids:
        o = await db.orcamentos.find_one({"_id": i})
        assert o["situacao"] == "pago" and o["saldo"] == 0 and o["pago"] == 13.2


async def test_contato_de_cobranca_marca_na_cobranca_e_no_card_da_pessoa(client, admin, base, db):
    """Pedido 22/12/2026: ícones de WhatsApp e telefone marcam "Entrado em contato" e a pessoa mostra o último."""
    ana = await nova_pessoa(client, admin, nome="Ana", telefone="61 99999-1234")
    outra = await nova_pessoa(client, admin, nome="Bruno")
    o1 = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "1001", "quantidade": 2}])
    o2 = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "2001", "quantidade": 1}])
    b = await orcamento_fechado(client, admin, outra["id"], [{"produto_codigo": "2001", "quantidade": 1}])

    async def contato(ids, canal="whatsapp"):
        return await client.post("/api/cobranca/contatos", headers=admin, json={"orcamento_ids": ids, "canal": canal})

    async def card(pid):
        ps = (await client.get("/api/pessoas", headers=admin)).json()["pessoas"]
        return next(x for x in ps if x["id"] == pid)

    assert (await client.post("/api/cobranca/contatos", json={"orcamento_ids": [o1["id"]], "canal": "whatsapp"})).status_code == 401
    assert (await contato([o1["id"]], "email")).status_code == 422
    assert (await contato(["x"])).status_code == 404
    assert (await contato([o1["id"], b["id"]])).status_code == 422  # uma pessoa por vez
    assert (await card(ana["id"]))["contato_em"] is None

    r = await contato([o1["id"]])
    assert r.status_code == 201, r.text
    c = r.json()["pendencias"][0]["contatos"]
    assert len(c) == 1 and c[0]["canal"] == "whatsapp" and c[0]["funcionario_nome"] == "Admin Teste"
    assert len((await contato([o1["id"]])).json()["pendencias"][0]["contatos"]) == 1  # toque repetido não conta de novo
    por = {x["id"]: x for x in (await client.get("/api/cobranca/pendencias", headers=admin)).json()["pendencias"]}
    assert len(por[o1["id"]]["contatos"]) == 1 and por[o2["id"]]["contatos"] == [] and por[b["id"]]["contatos"] == []

    # contato das duas cobranças juntas: um contato só, que aparece nas duas
    r = await contato([o1["id"], o2["id"]], "telefone")
    assert [len(x["contatos"]) for x in r.json()["pendencias"]] == [2, 1]
    p = await card(ana["id"])
    assert p["contatos"] == 2 and p["contato_canal"] == "telefone" and p["contato_em"]
    assert (await card(outra["id"]))["contato_em"] is None
    det = (await client.get(f"/api/pessoas/{ana['id']}", headers=admin)).json()
    assert [x["canal"] for x in det["contatos_cobranca"]] == ["telefone", "whatsapp"]
    assert await db.contatos_cobranca.count_documents({"is_test": True}) == 2

    # desfazer tira das duas e o card volta para o contato anterior
    cid = det["contatos_cobranca"][0]["id"]
    r = await client.delete(f"/api/cobranca/contatos/{cid}", headers=admin)
    assert r.status_code == 200 and {x["id"]: len(x["contatos"]) for x in r.json()["pendencias"]} == {o1["id"]: 1, o2["id"]: 0}
    assert (await client.delete(f"/api/cobranca/contatos/{cid}", headers=admin)).status_code == 404
    assert (await card(ana["id"]))["contato_canal"] == "whatsapp"

    # pelos ícones em Pessoas e Ocorrências: vale para todas as cobranças pendentes, sem repetir, e só para quem deve
    async def na_pessoa(pid, canal="telefone", h=admin):
        return await client.post(f"/api/pessoas/{pid}/contatos", headers=h, json={"canal": canal})
    assert (await na_pessoa(ana["id"], h={})).status_code == 401
    assert (await na_pessoa("x")).status_code == 404
    r = await na_pessoa(ana["id"])
    assert r.status_code == 201 and r.json()["marcado"] and set(r.json()["contatos"][0]["orcamento_ids"]) == {o1["id"], o2["id"]}
    assert len((await na_pessoa(ana["id"])).json()["contatos"]) == len(r.json()["contatos"]) == 2
    assert (await card(ana["id"]))["contato_canal"] == "telefone"
    cid = r.json()["contatos"][0]["id"]
    assert (await client.delete(f"/api/pessoas/{outra['id']}/contatos/{cid}", headers=admin)).status_code == 404  # de outra pessoa
    r = await client.delete(f"/api/pessoas/{ana['id']}/contatos/{cid}", headers=admin)
    assert r.status_code == 200 and len(r.json()["contatos"]) == 1
    await db.orcamentos.update_one({"_id": b["id"]}, {"$set": {"situacao": "pago", "saldo": 0}})
    assert (await na_pessoa(outra["id"])).json() == {"marcado": False, "contatos": []}
    await db.orcamentos.update_one({"_id": b["id"]}, {"$set": {"situacao": "pendente", "saldo": b["saldo"]}})

    # juntar pessoas leva os contatos
    r = await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": outra["id"], "sai_id": ana["id"]})
    assert r.status_code == 200 and (await card(outra["id"]))["contatos"] == 1


async def test_observacao_livre_por_ocorrencia(client, admin, base, criar_funcionario, db):
    """Pedido 27/12/2026: cada ocorrência tem a sua anotação, interna (não vai na mensagem do WhatsApp)."""
    ana = await nova_pessoa(client, admin, nome="Ana", telefone="61 99999-1234")
    o1 = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "1001", "quantidade": 2}])
    o2 = await orcamento_fechado(client, admin, ana["id"], [{"produto_codigo": "2001", "quantidade": 1}])

    async def salvar(oid, texto, h=admin):
        return await client.put(f"/api/cobranca/orcamentos/{oid}/observacao", headers=h, json={"texto": texto})

    async def salvas():
        ps = (await client.get("/api/cobranca/pendencias", headers=admin)).json()["pendencias"]
        return {x["id"]: (x.get("observacao_cobranca") or {}).get("texto") for x in ps}

    _, sem = await criar_funcionario("operador_mercadinho")
    assert (await salvar(o1["id"], "x", {})).status_code == 401
    assert (await salvar(o1["id"], "x", sem)).status_code == 403
    assert (await salvar("nao-existe", "x")).status_code == 404
    assert (await salvar(o1["id"], "x" * 1001)).status_code == 422

    r = await salvar(o1["id"], "  Prometeu pagar\nna sexta  ")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["observacao_cobranca"]["texto"] == "Prometeu pagar\nna sexta"
    assert d["observacao_cobranca"]["por_nome"] == "Admin Teste" and d["observacao_cobranca"]["em"]
    assert "Prometeu" not in d["whatsapp_texto"] and d["saldo"] == o1["saldo"]
    await salvar(o2["id"], "Outra anotação")
    assert await salvas() == {o1["id"]: "Prometeu pagar\nna sexta", o2["id"]: "Outra anotação"}

    # continua depois de um pagamento parcial; vazia apaga; a Auditoria guarda o antes e o depois
    await client.post(f"/api/cobranca/orcamentos/{o1['id']}/pagamentos", headers=admin, json={"valor": 1, "forma": "pix"})
    assert (await salvas())[o1["id"]] == "Prometeu pagar\nna sexta"
    assert (await salvar(o1["id"], "   ")).json()["observacao_cobranca"] is None
    assert await salvas() == {o1["id"]: None, o2["id"]: "Outra anotação"}
    regs = [a["detalhes"] async for a in db.auditoria.find({"acao": "observacao_cobranca", "entidade_id": o1["id"]}).sort("data", 1)]
    assert regs == [{"antes": None, "depois": "Prometeu pagar\nna sexta"}, {"antes": "Prometeu pagar\nna sexta", "depois": None}]
