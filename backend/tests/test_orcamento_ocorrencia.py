"""Orçamento da ocorrência (03/12/2026): alterar e excluir itens, item "pago no caixa" que abate do valor não pago,
histórico das alterações e responsável pela dívida (ex.: menor de idade na foto, responsável maior no contato).

Tabela de preços do mercadinho P (fixture base): Coca (1001) 6,00 e Pipoca (2001) 5,00. Acréscimo padrão: 10%.
"""
from urllib.parse import unquote

from .test_cobranca import PNG, asaas_simulado, base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401
from .test_ocorrencias import ASTRONAUTA, nova_ocorrencia

COCA, PIPOCA = "1001", "2001"


def it(cod, q, tipo="retirado"):
    return {"produto_codigo": cod, "quantidade": q, "tipo": tipo}


async def ocorrencia_com_pessoa(client, h):
    d = await nova_ocorrencia(client, h, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    d = (await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=h, json={})).json()
    return d["ocorrencia"]["id"], d["orcamento"]["id"]


async def itens(client, h, orc, lista, motivo=None, esperado=200):
    r = await client.put(f"/api/orcamentos/{orc}/itens", headers=h, json={"itens": lista, "motivo": motivo})
    assert r.status_code == esperado, r.text
    return r.json()


async def test_item_pago_no_caixa_abate_e_acrescimo_no_preco(client, admin, base):
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    o = await itens(client, admin, orc, [it(COCA, 2), it(PIPOCA, 1, "pago")])
    assert (o["valor_retirado"], o["valor_abatido"], o["subtotal"], o["unidades"]) == (13.2, 5.0, 8.2, 2)
    # o acréscimo (10%) vai direto no preço do produto levado; o pago no caixa abate pelo preço normal
    assert [(i["produto_codigo"], i["preco_cobrado"]) for i in o["itens"]] == [(COCA, 6.6), (PIPOCA, 5.0)]
    assert o["acrescimo"] == 1.2 and o["total"] == 8.2
    d = (await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)).json()
    assert d["orcamento"]["total"] == 8.2 and d["ocorrencia"]["total"] == 8.2  # 2 x 6,60 - 5,00
    # na Cobrança: só os retirados na lista, e o desconto aparece
    c = (await client.get(f"/api/cobranca/orcamentos/{orc}", headers=admin)).json()
    assert "2x TESTE Coca" in c["whatsapp_texto"] and "Pipoca" not in c["whatsapp_texto"]
    assert "Já descontamos R$ 5,00 do que foi pago no caixa" in c["whatsapp_texto"] and "Total: R$ 8,20" in c["whatsapp_texto"]


async def test_nao_fecha_sem_retirado_ou_quando_o_pago_cobre_tudo(client, admin, base):
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    await itens(client, admin, orc, [it(PIPOCA, 1, "pago")])
    r = await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)
    assert r.status_code == 422 and "retirado" in r.json()["detail"]
    await itens(client, admin, orc, [it(PIPOCA, 1), it(COCA, 1, "pago")])  # retirou 5,00 e pagou 6,00
    r = await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)
    assert r.status_code == 422 and "cobre tudo" in r.json()["detail"]


async def test_alterar_e_excluir_depois_de_concluida_com_historico(client, admin, base, db, asaas_simulado):  # noqa: F811
    criados, cancelados = asaas_simulado
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    await itens(client, admin, orc, [it(COCA, 3), it(PIPOCA, 2)])  # 3 x 6,60 + 2 x 5,50 = 30,80
    await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)
    r = await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": 10, "forma": "dinheiro"})
    assert r.json()["saldo"] == 20.8
    r = await client.post(f"/api/cobranca/orcamentos/{orc}/link", headers=admin, json={})
    assert r.status_code == 201 and criados[-1]["valor"] == 20.8

    # exclui a pipoca retirada, baixa a Coca para 2 e lança 1 Pipoca paga no caixa: 13,20 - 5,00 = 8,20, menor que o pago
    await itens(client, admin, orc, [it(COCA, 2), it(PIPOCA, 1, "pago")], esperado=422)
    # nada mudou
    await itens(client, admin, orc, [it(COCA, 3), it(PIPOCA, 2)], esperado=422)
    # só pago
    await itens(client, admin, orc, [it(PIPOCA, 1, "pago")], esperado=422)

    o = await itens(client, admin, orc, [it(COCA, 2)], motivo="Pipoca não foi levada")  # 2 x 6,60 = 13,20
    assert o["situacao"] == "pendente" and o["total"] == 13.2 and o["saldo"] == 3.2 and o["percentual_acrescimo"] == 10
    assert [(i["produto_codigo"], i["quantidade"]) for i in o["itens"]] == [(COCA, 2)]
    h = o["alteracoes"][0]
    assert h["motivo"] == "Pipoca não foi levada" and h["por_nome"] and h["antes"]["total"] == 30.8 and h["depois"]["total"] == 13.2
    assert (await db.ocorrencias.find_one({"_id": oc}))["total"] == 13.2
    assert await db.auditoria.find_one({"acao": "orcamento_alterado"})
    # o link de 20,80 passou do saldo novo: foi desativado
    assert cancelados == ["link-1"]
    assert (await db.cobrancas.find_one({"asaas_id": "link-1"}))["situacao"] == "cancelada"

    # o preço do item já lançado não muda, mesmo que a tabela mude
    await db.precos_mercadinho.update_many({"produto_codigo": COCA}, {"$set": {"preco_venda": 9.0}})
    o = await itens(client, admin, orc, [it(COCA, 3)])
    assert o["total"] == 19.8 and len(o["alteracoes"]) == 2

    # saldo zerado = não dá mais para alterar
    await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": o["saldo"], "forma": "pix"})
    await itens(client, admin, orc, [it(COCA, 4)], esperado=409)


async def test_alteracao_que_iguala_o_pago_quita(client, admin, base):
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    await itens(client, admin, orc, [it(PIPOCA, 2)])  # 2 x 5,50 = 11,00
    await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)
    await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": 5.5, "forma": "dinheiro"})
    o = await itens(client, admin, orc, [it(PIPOCA, 1)])  # 5,50 = já pago
    assert o["situacao"] == "pago" and o["saldo"] == 0


async def test_responsavel_pela_divida(client, admin, base, db):
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    r = await client.put(f"/api/ocorrencias/{oc}/pessoa-dados", headers=admin, json={
        "responsavel_nome": "Maria Souza", "responsavel_telefone": "(61) 98888-1111", "responsavel_parentesco": "mãe",
        "observacao": "menor de idade, bloco C"})
    assert r.status_code == 200, r.text
    p = r.json()["pessoa"]
    assert p["nome"] is None and p["rotulo"].startswith("Pessoa #")  # a pessoa da foto continua sem nome
    assert (p["responsavel_nome"], p["responsavel_telefone"], p["responsavel_parentesco"]) == ("Maria Souza", "5561988881111", "mãe")
    assert p["observacao"] == "menor de idade, bloco C"
    await itens(client, admin, orc, [it(COCA, 1)])
    await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)
    c = (await client.get(f"/api/cobranca/orcamentos/{orc}", headers=admin)).json()
    assert c["pessoa_telefone"] == "5561988881111" and c["responsavel_nome"] == "Maria Souza"
    assert c["whatsapp_texto"].startswith("Olá, Maria Souza! No mercadinho Mercadinho P houve retirada de produtos por pessoa sob sua responsabilidade")
    assert "5561988881111" in c["whatsapp_url"] and "Maria" in unquote(c["whatsapp_url"])
    # na tela Pessoas também
    r = await client.post("/api/pessoas", headers=admin, data={"mercadinho_id": "P", "responsavel_nome": "José"},
                          files={"foto": ("c.png", PNG, "image/png")})
    assert r.json()["responsavel_nome"] == "José"
    r = await client.put(f"/api/ocorrencias/{oc}/pessoa-dados", headers=admin, json={"responsavel_telefone": "123"})
    assert r.status_code == 422
    assert await db.auditoria.find_one({"acao": "pessoa_alterada"})


async def test_lista_mostra_o_que_falta_pagar(client, admin, base):
    oc, orc = await ocorrencia_com_pessoa(client, admin)
    await itens(client, admin, orc, [it(PIPOCA, 2)])
    await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)
    await client.post(f"/api/cobranca/orcamentos/{orc}/pagamentos", headers=admin, json={"valor": 5, "forma": "dinheiro"})
    lista = (await client.get("/api/ocorrencias", headers=admin)).json()["ocorrencias"]
    assert lista[0]["saldo"] == 6.0 and lista[0]["orcamento_situacao"] == "pendente"
    assert lista[0]["enviado_sindico"] is False


async def test_lista_mostra_enviado_ao_sindico(client, admin, base, db):
    oc, _ = await ocorrencia_com_pessoa(client, admin)
    pid = (await db.ocorrencias.find_one({"_id": oc}))["pessoa_id"]
    await db.mercadinhos.update_one({"_id": "P"}, {"$set": {"sindico_nome": "Sr. João", "sindico_telefone": "5561988887777"}})
    r = await client.post(f"/api/pessoas/{pid}/envios-sindico", headers=admin, json={"canal": "whatsapp_pc"})
    assert r.status_code == 201, r.text
    lista = (await client.get("/api/ocorrencias", headers=admin)).json()["ocorrencias"]
    assert lista[0]["enviado_sindico"] is True


async def test_permissao_so_ocorrencias(client, admin, base, criar_funcionario, db):
    _, h = await criar_funcionario("operador_mercadinho")
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    oc, orc = await ocorrencia_com_pessoa(client, h)
    await itens(client, h, orc, [it(COCA, 1)])
    await client.post(f"/api/ocorrencias/{oc}/concluir", headers=h)
    await itens(client, h, orc, [it(COCA, 2)])
    r = await client.put(f"/api/ocorrencias/{oc}/pessoa-dados", headers=h, json={"responsavel_nome": "Ana"})
    assert r.status_code == 200


async def test_conferencia_enviada_marca_contato_na_pessoa(client, admin, base, db):
    """Pedido 23/12/2026: enviar o relatório de conferência ao cliente marca "Entrado em contato" na pessoa."""
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    oc = d["ocorrencia"]["id"]
    url = f"/api/ocorrencias/{oc}/conferencias"
    assert (await client.post(url)).status_code == 401
    assert (await client.post(url, headers=admin)).status_code == 422  # ainda sem pessoa
    d = (await client.post(f"/api/ocorrencias/{oc}/pessoa", headers=admin, json={})).json()
    pid, orc = d["pessoa"]["id"], d["orcamento"]["id"]
    await itens(client, admin, orc, [it(COCA, 2)])

    r = await client.post(url, headers=admin)
    assert r.status_code == 201, r.text
    assert len(r.json()["conferencias"]) == 1 and r.json()["conferencias"][0]["funcionario_nome"] == "Admin Teste"
    assert len((await client.post(url, headers=admin)).json()["conferencias"]) == 1  # repetido não conta de novo

    # trocar a pessoa escolhida tira a marca
    assert (await client.post(f"/api/ocorrencias/{oc}/voltar", headers=admin)).status_code == 200
    assert await db.contatos_cobranca.count_documents({}) == 0

    d = (await client.post(f"/api/ocorrencias/{oc}/pessoa", headers=admin, json={})).json()
    pid, orc = d["pessoa"]["id"], d["orcamento"]["id"]
    await itens(client, admin, orc, [it(COCA, 2)])
    await client.post(url, headers=admin)
    d = (await client.post(f"/api/ocorrencias/{oc}/concluir", headers=admin)).json()
    assert len(d["ocorrencia"]["conferencias"]) == 1  # continua depois de concluir

    async def card():
        return next(x for x in (await client.get("/api/pessoas", headers=admin)).json()["pessoas"] if x["id"] == pid)
    p = await card()
    assert (p["contatos"], p["contato_canal"], p["contato_origem"]) == (1, "whatsapp", "conferencia") and p["contato_em"]

    # o contato da Cobrança logo depois é outro contato, e aparece nos dois lugares
    r = await client.post("/api/cobranca/contatos", headers=admin, json={"orcamento_ids": [orc], "canal": "whatsapp"})
    assert [c.get("origem") for c in r.json()["pendencias"][0]["contatos"]] == [None, "conferencia"]
    assert (await card())["contato_origem"] is None
    assert await db.contatos_cobranca.count_documents({"is_test": True}) == 2

    cid = d["ocorrencia"]["conferencias"][0]["id"]
    assert (await client.delete(f"{url}/{cid}", headers=admin)).json() == {"conferencias": []}
    assert (await client.delete(f"{url}/{cid}", headers=admin)).status_code == 404
    assert (await card())["contatos"] == 1
