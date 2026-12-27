"""Modelo novo da prevenção de perdas (27/12/2026): identificar, cobrar, encerrar, desistir, resultados e a volta ao
modelo anterior sem perder nada."""
from datetime import datetime, timedelta, timezone

from .test_base_perdas import ocorrencia_concluida
from .test_cobranca import asaas_simulado, base  # noqa: F401
from .test_lista_compra import cenario, gerar  # noqa: F401
from .test_quebras_lista import destino, levantamento, ocorrencia

PIPOCA = [{"produto_codigo": "2001", "quantidade": 2}]  # 2 x 5,00 + 10% = 11,00
COCA = [{"produto_codigo": "1001", "quantidade": 1}]  # 6,00 + 10% = 6,60


async def pessoa_da(client, h, oid):
    return (await client.get(f"/api/ocorrencias/{oid}", headers=h)).json()["pessoa"]["id"]


async def listas(client, h, **q):
    r = await client.get("/api/prevencao/pessoas", headers=h, params=q)
    assert r.status_code == 200, r.text
    return r.json()


async def identificar(client, h):
    r = await client.get("/api/prevencao/identificar", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["pessoas"]


async def perfil(client, admin, *permissoes):
    r = await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": list(permissoes)})
    assert r.status_code == 200, r.text


async def modelo(client, admin, qual):
    r = await client.put("/api/parametros", headers=admin, json={"modelo_prevencao": qual})
    assert r.status_code == 200 and r.json()["modelo_prevencao"] == qual, r.text


async def test_sem_nome_fica_em_identificar_e_com_nome_vai_para_cobrar(client, admin, base):  # noqa: F811
    oid, _, _ = await ocorrencia_concluida(client, admin, PIPOCA)
    pid = await pessoa_da(client, admin, oid)
    [p] = await identificar(client, admin)
    assert p["id"] == pid and p["situacao"] == "enviar" and p["ocorrencia"]["id"] == oid
    d = await listas(client, admin)
    assert d["cobrar"] == [] and d["encerrados"] == [] and d["sem_identificar"] == 1 and d["total"] == 0
    # foto enviada: espera a resposta; não reconheceu: continua na lista
    e = (await client.post(f"/api/pessoas/{pid}/envios-sindico", headers=admin, json={"canal": "whatsapp_pc"})).json()["envio"]
    [p] = await identificar(client, admin)
    assert p["situacao"] == "aguardando" and p["envio"]["id"] == e["id"] and p["envio"]["dias"] == 0
    await client.post(f"/api/sindicos/envios/{e['id']}/baixa", headers=admin, json={"resultado": "nao_reconheceu"})
    assert (await identificar(client, admin))[0]["situacao"] == "nao_reconheceu"
    # enviado de novo e identificado: sai de Identificar e entra em Cobrar
    e = (await client.post(f"/api/pessoas/{pid}/envios-sindico", headers=admin, json={"canal": "whatsapp_pc"})).json()["envio"]
    r = await client.post(f"/api/sindicos/envios/{e['id']}/baixa", headers=admin,
                          json={"resultado": "identificado", "nome": "TESTE José", "apartamento": "302"})
    assert r.status_code == 200, r.text
    assert await identificar(client, admin) == []
    d = await listas(client, admin)
    assert [(x["nome"], x["deve"], x["cobrancas"]) for x in d["cobrar"]] == [("TESTE José", 11.0, 1)] and d["total"] == 11.0
    # busca sem acento, pelo apartamento e que não acha
    assert len((await listas(client, admin, busca="jose"))["cobrar"]) == 1
    assert len((await listas(client, admin, busca="302"))["cobrar"]) == 1
    assert (await listas(client, admin, busca="maria"))["cobrar"] == []
    assert (await listas(client, admin, mercadinho_id="A"))["cobrar"] == []


async def test_ocorrencia_em_registro_nao_aparece(client, admin, base):  # noqa: F811
    from .test_ocorrencias import CAFE, nova_ocorrencia
    d = await nova_ocorrencia(client, admin, ("cafe.jpg", CAFE, "image/jpeg"))
    await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={})
    assert await identificar(client, admin) == []


async def duas_ocorrencias(client, admin, db, nome="TESTE Ana"):
    """Uma pessoa com duas ocorrências: 11,00 e 6,60."""
    o1, orc1, _ = await ocorrencia_concluida(client, admin, PIPOCA)
    o2, orc2, _ = await ocorrencia_concluida(client, admin, COCA)
    pid = await pessoa_da(client, admin, o1)
    outra = await pessoa_da(client, admin, o2)
    if outra != pid:
        r = await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": pid, "sai_id": outra})
        assert r.status_code == 200, r.text
    await client.put(f"/api/pessoas/{pid}", headers=admin, json={"nome": nome, "telefone": "61999998888"})
    return pid, (o1, orc1), (o2, orc2)


async def test_pagamento_da_pessoa_abate_da_mais_antiga(client, admin, base, db):  # noqa: F811
    pid, (o1, orc1), (o2, orc2) = await duas_ocorrencias(client, admin, db)
    await client.put(f"/api/ocorrencias/{o1}/data-hora", headers=admin, json={"data_hora": "2026-11-01T10:00"})
    d = (await client.get(f"/api/cobranca/pessoas/{pid}", headers=admin)).json()
    assert d["total"] == 17.6 and [p["id"] for p in d["pendencias"]] == [orc1, orc2]
    url = f"/api/cobranca/pessoas/{pid}/pagamentos"
    assert (await client.post(url, headers=admin, json={"valor": 17.7, "forma": "pix"})).status_code == 422
    d = (await client.post(url, headers=admin, json={"valor": 12, "forma": "dinheiro"})).json()
    assert d["total"] == 5.6 and [p["id"] for p in d["pendencias"]] == [orc2]
    assert [(e["id"], e["situacao"]) for e in d["encerradas"]] == [(orc1, "pago")]
    assert sorted(h["valor"] for h in d["historico"] if h["tipo"] == "pagamento") == [1.0, 11.0]
    d = (await client.post(url, headers=admin, json={"valor": 5.6, "forma": "pix"})).json()
    assert d["total"] == 0 and d["pendencias"] == []
    assert (await client.post(url, headers=admin, json={"valor": 1, "forma": "pix"})).status_code == 409
    x = await listas(client, admin)
    assert x["cobrar"] == [] and x["encerrados"][0]["pago"] == 17.6 and x["encerrados"][0]["desistido"] == 0


async def test_so_o_administrador_desiste_e_pode_desfazer(client, admin, base, db, criar_funcionario, asaas_simulado):  # noqa: F811
    pid, (_, orc1), _ = await duas_ocorrencias(client, admin, db)
    await client.post(f"/api/cobranca/orcamentos/{orc1}/pagamentos", headers=admin, json={"valor": 1, "forma": "dinheiro"})
    await client.post(f"/api/cobranca/orcamentos/{orc1}/link", headers=admin, json={})
    _, h = await criar_funcionario("operador_mercadinho")
    await perfil(client, admin, "cobranca", "pessoas", "ocorrencias")
    url = f"/api/cobranca/pessoas/{pid}"
    assert (await client.post(f"{url}/desistir", headers=h, json={})).status_code == 403
    assert (await client.post(f"/api/orcamentos/{orc1}/cancelar", headers=h)).status_code in (403, 422)
    d = await client.post(f"{url}/desistir", headers=admin, json={"motivo": "mudou do prédio"})
    assert d.status_code == 200, d.text
    d = d.json()
    assert d["pendencias"] == [] and all(e["desistida"] for e in d["encerradas"]) and asaas_simulado[1] == ["link-1"]
    assert {h_["observacao"] for h_ in d["historico"] if h_["tipo"] == "desistencia"} == {"mudou do prédio"}
    r = (await client.get("/api/prevencao/resultados", headers=admin)).json()
    assert (r["levado"], r["recebido"], r["a_receber"], r["perda"]) == (17.6, 1.0, 0, 16.6)
    x = await listas(client, admin)
    assert x["encerrados"][0]["desistido"] == 16.6 and x["encerrados"][0]["pago"] == 1.0
    assert (await client.post(f"{url}/desistir", headers=admin, json={})).status_code == 409
    # desfazer: volta tudo como estava
    assert (await client.post(f"{url}/retomar", headers=h)).status_code == 403
    d = (await client.post(f"{url}/retomar", headers=admin)).json()
    assert d["total"] == 16.6 and len(d["pendencias"]) == 2
    assert (await client.post(f"{url}/retomar", headers=admin)).status_code == 409
    r = (await client.get("/api/prevencao/resultados", headers=admin)).json()
    assert (r["levado"], r["a_receber"], r["perda"], r["pessoas_devendo"]) == (17.6, 16.6, 0, 1)
    assert await db.auditoria.count_documents({"acao": {"$in": ["cobranca_desistida", "cobranca_retomada"]}}) == 2


async def test_desistir_nao_tira_o_produto_da_reposicao(client, admin, cenario, db):  # noqa: F811
    estoque, _ = cenario
    await estoque("P", minimo=10, local=10)
    agora = datetime.now(timezone.utc)
    await levantamento(db, "P", agora - timedelta(hours=3), {})
    oid = await ocorrencia(db, "P", agora - timedelta(hours=1), [("1001", 2, "retirado")], situacao_orc="cancelado")
    assert destino(await gerar(client, admin), "P") == 0  # cancelado de verdade: não levou
    await db.orcamentos.update_one({"ocorrencia_id": oid}, {"$set": {"desistida": True}})
    assert destino(await gerar(client, admin), "P") == 2  # só desistiu de cobrar: repõe


async def test_alterar_a_ocorrencia_tira_a_marca_da_conferencia(client, admin, base, db):  # noqa: F811
    oid, orc, _ = await ocorrencia_concluida(client, admin, PIPOCA)
    pid = await pessoa_da(client, admin, oid)
    await client.put(f"/api/pessoas/{pid}", headers=admin, json={"nome": "TESTE Ana"})
    url = f"/api/ocorrencias/{oid}/conferencias"
    assert len((await client.post(url, headers=admin)).json()["conferencias"]) == 1
    d = (await client.get(f"/api/cobranca/pessoas/{pid}", headers=admin)).json()
    assert len(d["pendencias"][0]["ocorrencia"]["conferencias"]) == 1
    r = await client.put(f"/api/orcamentos/{orc}/itens", headers=admin, json={"itens": COCA})
    assert r.status_code == 200, r.text
    d = (await client.get(f"/api/cobranca/pessoas/{pid}", headers=admin)).json()
    assert d["pendencias"][0]["ocorrencia"]["conferencias"] == []
    assert [h["tipo"] for h in d["historico"]] == ["conferencia"]  # o envio continua no histórico
    # enviar de novo logo em seguida marca outra vez; mudar a data também tira a marca
    assert len((await client.post(url, headers=admin)).json()["conferencias"]) == 1
    r = await client.put(f"/api/ocorrencias/{oid}/data-hora", headers=admin, json={"data_hora": "2026-11-01T10:00"})
    assert r.json()["ocorrencia"]["conferencias"] == []


async def test_quem_cobra_abre_altera_e_envia_a_conferencia_e_nao_ve_as_cameras(client, admin, base, criar_funcionario):  # noqa: F811
    oid, orc, _ = await ocorrencia_concluida(client, admin, PIPOCA)
    pid = await pessoa_da(client, admin, oid)
    _, h = await criar_funcionario("operador_mercadinho")
    await perfil(client, admin, "cobranca")

    async def situacoes():
        return [r.status_code for r in (
            await client.get(f"/api/ocorrencias/{oid}", headers=h),
            await client.post(f"/api/ocorrencias/{oid}/conferencias", headers=h),
            await client.put(f"/api/orcamentos/{orc}/itens", headers=h, json={"itens": COCA}),
            await client.put(f"/api/pessoas/{pid}", headers=h, json={"nome": "TESTE Ana"}))]
    await modelo(client, admin, "anterior")
    assert await situacoes() == [403] * 4
    await modelo(client, admin, "novo")
    assert await situacoes() == [200, 201, 200, 200]
    for caminho in ("/ocorrencias", "/prevencao/identificar", "/prevencao/resultados", "/sindicos/envios"):
        assert (await client.get(f"/api{caminho}", headers=h)).status_code == 403, caminho
    assert (await client.get("/api/prevencao/pessoas", headers=h)).status_code == 200


async def test_quem_ve_as_cameras_identifica_e_nao_cobra(client, admin, base, criar_funcionario):  # noqa: F811
    oid, _, _ = await ocorrencia_concluida(client, admin, PIPOCA)
    pid = await pessoa_da(client, admin, oid)
    _, h = await criar_funcionario("operador_mercadinho")
    await perfil(client, admin, "ocorrencias")
    e = (await client.post(f"/api/pessoas/{pid}/envios-sindico", headers=h, json={"canal": "whatsapp_pc"})).json()["envio"]
    assert (await client.get("/api/prevencao/identificar", headers=h)).status_code == 200
    corpo = {"resultado": "identificado", "nome": "TESTE Rui"}
    await modelo(client, admin, "anterior")
    assert (await client.post(f"/api/sindicos/envios/{e['id']}/baixa", headers=h, json=corpo)).status_code == 403
    await modelo(client, admin, "novo")
    assert (await client.post(f"/api/sindicos/envios/{e['id']}/baixa", headers=h, json=corpo)).status_code == 200
    for caminho in ("/prevencao/pessoas", f"/cobranca/pessoas/{pid}", "/prevencao/resultados"):
        assert (await client.get(f"/api{caminho}", headers=h)).status_code == 403, caminho


async def test_resultados_por_mercadinho_periodo_e_produtos(client, admin, base):  # noqa: F811
    o1, orc1, _ = await ocorrencia_concluida(client, admin, PIPOCA)
    o2, _, _ = await ocorrencia_concluida(client, admin, COCA)
    await client.put(f"/api/ocorrencias/{o1}/data-hora", headers=admin, json={"data_hora": "2026-11-10T23:30"})
    await client.put(f"/api/ocorrencias/{o2}/data-hora", headers=admin, json={"data_hora": "2026-11-20T08:00"})
    await client.post(f"/api/cobranca/orcamentos/{orc1}/pagamentos", headers=admin, json={"valor": 4, "forma": "pix"})
    url = "/api/prevencao/resultados"
    r = (await client.get(url, headers=admin)).json()
    assert (r["levado"], r["recebido"], r["a_receber"], r["perda"], r["ocorrencias"]) == (17.6, 4.0, 13.6, 0, 2)
    assert [(p["produto_codigo"], p["quantidade"], p["valor"]) for p in r["produtos"]] == [("2001", 2, 10.0), ("1001", 1, 6.0)]
    assert r["por_mercadinho"][0]["mercadinho_id"] == "P" and r["por_mercadinho"][0]["ocorrencias"] == 2
    assert r["recebido_no_periodo"] == 4.0
    r = (await client.get(url, headers=admin, params={"de": "2026-11-10", "ate": "2026-11-10"})).json()
    assert r["levado"] == 11.0 and r["ocorrencias"] == 1 and r["recebido_no_periodo"] == 0
    assert (await client.get(url, headers=admin, params={"mercadinho_id": "A"})).json()["levado"] == 0


async def test_indicador_conta_pessoas_e_nao_cobrancas(client, admin, base, db):  # noqa: F811
    await duas_ocorrencias(client, admin, db)
    r = (await client.get("/api/cobranca/indicadores", headers=admin)).json()
    assert r["por_mercadinho"][0]["pessoas_pendentes"] == 1 and r["pendente"] == 17.6


async def test_voltar_ao_modelo_anterior_nao_perde_nada(client, admin, base, db, criar_funcionario):  # noqa: F811
    assert (await client.get("/api/auth/eu", headers=admin)).json()["modelo_prevencao"] == "novo"
    pid, _, _ = await duas_ocorrencias(client, admin, db)
    await client.post(f"/api/cobranca/pessoas/{pid}/pagamentos", headers=admin, json={"valor": 2, "forma": "pix"})
    antes = {c: await db[c].count_documents({}) for c in ("pessoas", "ocorrencias", "orcamentos", "pagamentos")}
    await modelo(client, admin, "anterior")
    assert (await client.get("/api/auth/eu", headers=admin)).json()["modelo_prevencao"] == "anterior"
    d = (await client.get("/api/cobranca/pendencias", headers=admin)).json()
    assert d["total_pendente"] == 15.6 and len(d["pendencias"]) == 2
    assert (await client.get("/api/pessoas", headers=admin)).json()["pessoas"][0]["saldo_pendente"] == 15.6
    assert {c: await db[c].count_documents({}) for c in antes} == antes
    # só o administrador troca o modelo, mesmo com a permissão Parâmetros
    _, h = await criar_funcionario("operador_mercadinho")
    await perfil(client, admin, "parametros")
    assert (await client.put("/api/parametros", headers=h, json={"modelo_prevencao": "novo"})).status_code == 403
    assert (await client.put("/api/parametros", headers=admin, json={"modelo_prevencao": "outro"})).status_code == 422
