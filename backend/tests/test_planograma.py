"""Importação do Planograma geral: lista do mercadinho (sincroniza) e rodada do estoque central."""
from datetime import datetime, timedelta, timezone

import pytest

from . import touchpay

COCA = ("7894900701517", "TESTE COCA ZERO 2L", "Bebidas", 12.0, 3)
AGUA = ("7896000000017", "TESTE AGUA 500ML", "Bebidas", 2.5, 10)
MIOJO = ("7891079000243", "TESTE MIOJO", "Mercearia", 3.49, 8)
PIPOCA = ("7890000000001", "TESTE PIPOCA", "Mercearia", 4.0, 2)


@pytest.fixture
async def mercs(client, admin):
    ids = {}
    for nome in ("TESTE A", "TESTE B"):
        r = await client.post("/api/mercadinhos", headers=admin, json={"nome": nome})
        ids[nome] = r.json()["id"]
    return ids


async def enviar(client, h, etapa, conteudo, mercadinho_id=None, nome="Relatorio_estoque.xlsx"):
    dados = {"mercadinho_id": mercadinho_id} if mercadinho_id else {}
    return await client.post(f"/api/planograma/{etapa}", headers=h, data=dados,
                             files={"arquivo": (nome, conteudo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


async def test_sem_permissao(client, criar_funcionario):
    _, h = await criar_funcionario("operador_mercadinho")
    r = await client.get("/api/planograma/rodada", headers=h)
    assert r.status_code == 403


async def test_pede_mercadinho_e_reconhece_arquivo_errado(client, admin, mercs):
    r = await enviar(client, admin, "previa", touchpay.planograma([COCA]))
    assert r.status_code == 422 and "mercadinho" in r.json()["detail"]
    r = await enviar(client, admin, "previa", touchpay.precos([("789", "X", "Y", 1.0)]), mercs["TESTE A"])
    assert r.status_code == 422
    assert "Planograma geral" in r.json()["detail"]["erros"][0]


async def test_codigo_repetido_e_preco_invalido(client, admin, mercs):
    r = await enviar(client, admin, "previa", touchpay.planograma([COCA, COCA, (*AGUA[:3], "abc", 1)]), mercs["TESTE A"])
    erros = " ".join(r.json()["detail"]["erros"])
    assert "repetido" in erros and "Preço" in erros


async def limpar(client, h):
    r = await client.post("/api/planograma/limpar-base", headers=h, json={"confirmacao": "LIMPAR"})
    assert r.status_code == 200, r.text


async def test_lista_mercadinho_sincroniza(client, admin, mercs, db):
    a = mercs["TESTE A"]
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), a)
    assert r.status_code == 200, r.text
    assert r.json()["lista_mercadinho"] == {"produtos": 2, "entraram": 2, "sairam": 0}
    # nova rodada: precisa limpar a base antes (11/12/2026)
    await limpar(client, admin)
    r = await enviar(client, admin, "previa", touchpay.planograma([AGUA, MIOJO]), a)
    lm = r.json()["lista_mercadinho"]
    assert {x["codigo"] for x in lm["entram"]} == {AGUA[0], MIOJO[0]} and lm["saem"] == []
    r = await enviar(client, admin, "confirmar", touchpay.planograma([AGUA, MIOJO]), a)
    assert r.json()["lista_mercadinho"] == {"produtos": 2, "entraram": 2, "sairam": 0}
    lista = (await client.get(f"/api/planograma/mercadinho/{a}", headers=admin)).json()
    assert sorted(x["codigo"] for x in lista) == sorted([AGUA[0], MIOJO[0]])
    agua = next(x for x in lista if x["codigo"] == AGUA[0])
    # qtd estoque = "Quant. atual", qtd desejada = "Nível de par"; validade vem depois por outro Excel
    assert (agua["quantidade_estoque"], agua["quantidade_desejada"], agua["validade"]) == (10, 5, None)
    assert (await db.produtos_mercadinho.find_one({"mercadinho_id": a, "produto_codigo": AGUA[0]}))["is_test"] is True
    # outro mercadinho não é afetado
    assert (await client.get(f"/api/planograma/mercadinho/{mercs['TESTE B']}", headers=admin)).json() == []


async def test_base_nao_vazia_pede_limpar_base(client, admin, mercs, db):
    """11/12/2026: só importa o planograma com a base vazia (fora os mercadinhos já enviados na rodada aberta)."""
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    assert (await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), a)).status_code == 200
    # na mesma rodada o outro mercadinho entra normalmente
    assert (await enviar(client, admin, "previa", touchpay.planograma([AGUA]), b)).status_code == 200
    assert (await enviar(client, admin, "confirmar", touchpay.planograma([AGUA]), b)).status_code == 200
    # rodada concluída: a lista continua gravada e a próxima importação é recusada até limpar
    assert (await client.post("/api/planograma/rodada/atualizar-central", headers=admin)).status_code == 200
    for etapa in ("previa", "confirmar"):
        r = await enviar(client, admin, etapa, touchpay.planograma([COCA]), a)
        assert r.status_code == 409 and "Limpar base" in r.json()["detail"], r.text
        assert "TESTE A" in r.json()["detail"] and "TESTE B" in r.json()["detail"]
    assert await db.rodadas_central.count_documents({"situacao": "aberta"}) == 0
    # cancelar a rodada também deixa a lista: pede para limpar
    await limpar(client, admin)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), a)
    await client.post("/api/planograma/rodada/cancelar", headers=admin)
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)
    assert r.status_code == 409 and "TESTE A" in r.json()["detail"]
    await limpar(client, admin)
    assert (await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)).status_code == 200


async def test_um_arquivo_por_mercadinho_na_rodada(client, admin, mercs):
    a = mercs["TESTE A"]
    assert (await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), a)).status_code == 200
    r = await enviar(client, admin, "previa", touchpay.planograma([COCA]), a)
    assert r.json()["central"]["ja_enviou_nesta_rodada"] is True
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), a)
    assert r.status_code == 409 and "um arquivo por mercadinho" in r.json()["detail"]


async def test_central_so_conclui_com_todos(client, admin, mercs, db):
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), mercs["TESTE A"])
    assert r.json()["pronta_para_atualizar"] is False
    assert r.json()["rodada"]["faltam"] == ["TESTE B"]
    # cada envio já dá entrada, com saldo 0, nos produtos que não estão no central
    assert r.json()["central"] == {"incluidos": 2, "reativados": 0}
    r = await client.post("/api/planograma/rodada/atualizar-central", headers=admin)
    assert r.status_code == 422 and "TESTE B" in r.json()["detail"]
    assert {p["codigo"] for p in (await client.get("/api/planograma/central", headers=admin)).json()} == {COCA[0], AGUA[0]}
    assert (await db.produtos.find_one({"codigo": COCA[0]}))["nome"] == COCA[1]
    rod = (await client.get("/api/planograma/rodada", headers=admin)).json()
    assert [m["enviado"] for m in rod["mercadinhos"]] == [True, False]
    assert rod["fora_dos_planogramas"] == []  # ainda falta um mercadinho: não dá para avisar
    r = await enviar(client, admin, "previa", touchpay.planograma([AGUA, MIOJO]), mercs["TESTE B"])
    assert r.json()["central"]["entram"] == [{"codigo": MIOJO[0], "nome": MIOJO[1]}]
    r = await enviar(client, admin, "confirmar", touchpay.planograma([AGUA, MIOJO]), mercs["TESTE B"])
    assert r.json()["pronta_para_atualizar"] is True
    assert r.json()["central"] == {"incluidos": 1, "reativados": 0}
    assert await db.produtos_central.count_documents({"ativo": True}) == 3
    assert (await client.get("/api/planograma/rodada", headers=admin)).json()["pronta_para_atualizar"] is True
    r = await client.post("/api/planograma/rodada/atualizar-central", headers=admin)
    assert r.json() == {"incluidos": 3, "reativados": 0, "atualizados": 0, "marcados_exclusao": 0}
    central = (await client.get("/api/planograma/central", headers=admin)).json()
    assert sorted(p["codigo"] for p in central) == sorted([COCA[0], AGUA[0], MIOJO[0]])
    assert all(p["saldo"] == 0 for p in central)
    # o cadastro geral recebe nome, categoria e preço
    assert (await db.produtos.find_one({"codigo": MIOJO[0]}))["preco_venda"] == 3.49
    # rodada fechou: a próxima abre do zero
    rod = (await client.get("/api/planograma/rodada", headers=admin)).json()
    assert rod["id"] is None and rod["ultima_concluida"]["resultado"]["incluidos"] == 3


async def test_mercadinho_inativo_nao_conta(client, admin, mercs):
    await client.put(f"/api/mercadinhos/{mercs['TESTE B']}", headers=admin, json={"nome": "TESTE B", "ativo": False})
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), mercs["TESTE A"])
    assert r.json()["pronta_para_atualizar"] is True
    r = await client.post("/api/planograma/rodada/atualizar-central", headers=admin)
    assert r.json()["incluidos"] == 1


async def rodada(client, admin, mercs, a, b):
    await limpar(client, admin)
    await enviar(client, admin, "confirmar", touchpay.planograma(a), mercs["TESTE A"])
    await enviar(client, admin, "confirmar", touchpay.planograma(b), mercs["TESTE B"])
    return (await client.post("/api/planograma/rodada/atualizar-central", headers=admin)).json()


async def test_fora_dos_planogramas_avisa_e_so_sai_com_confirmacao(client, admin, mercs, db):
    await rodada(client, admin, mercs, [COCA, AGUA], [MIOJO, PIPOCA])
    # COCA tem saldo no central; PIPOCA não
    await db.lotes_central.insert_one({"_id": "lote-teste", "produto_codigo": COCA[0], "quantidade": 4, "is_test": True})
    novo_preco = (*AGUA[:3], 2.99, 1)
    res = await rodada(client, admin, mercs, [novo_preco], [MIOJO])
    assert res == {"incluidos": 0, "reativados": 0, "atualizados": 2, "marcados_exclusao": 2}
    central = {p["codigo"]: p for p in (await client.get("/api/planograma/central", headers=admin)).json()}
    assert central[AGUA[0]]["preco_venda"] == 2.99
    # sem saldo e em nenhum mercadinho: também espera a confirmação
    assert central[PIPOCA[0]]["marcado_exclusao"] and central[PIPOCA[0]]["saldo"] == 0
    assert central[COCA[0]]["marcado_exclusao"] and central[COCA[0]]["saldo"] == 4  # com saldo: só marcado
    r = await client.post("/api/planograma/central/excluir", headers=admin, json={"codigos": [COCA[0], PIPOCA[0], AGUA[0]]})
    # com saldo também sai quando o usuário confirma (ele retira fisicamente); a resposta lista o saldo
    assert r.json()["excluidos"] == 2
    assert r.json()["com_saldo"] == [{"codigo": COCA[0], "nome": COCA[1], "saldo": 4}]
    assert r.json()["nao_marcados"] == [AGUA[0]]
    central = {p["codigo"] for p in (await client.get("/api/planograma/central", headers=admin)).json()}
    assert COCA[0] not in central and PIPOCA[0] not in central
    assert (await db.lotes_central.find_one({"_id": "lote-teste"}))["quantidade"] == 4  # lote não é mexido
    # PIPOCA e COCA voltam num planograma: são reativadas
    res = await rodada(client, admin, mercs, [PIPOCA, COCA], [AGUA, MIOJO])
    assert res["reativados"] == 2 and res["incluidos"] == 0 and res["marcados_exclusao"] == 0
    assert (await db.produtos_central.find_one({"produto_codigo": COCA[0]}))["marcado_exclusao"] is False


async def test_avisa_fora_dos_planogramas_antes_de_atualizar(client, admin, mercs, db):
    await rodada(client, admin, mercs, [COCA, PIPOCA], [AGUA])
    # MIOJO foi lançado à mão no central: tem lote com saldo, mas nunca entrou na lista
    await db.lotes_central.insert_one({"_id": "lote-miojo", "produto_codigo": MIOJO[0], "produto_nome": MIOJO[1],
                                       "quantidade": 5, "is_test": True})
    await limpar(client, admin)
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), mercs["TESTE A"])
    assert r.json()["rodada"]["fora_dos_planogramas"] == []
    r = await enviar(client, admin, "confirmar", touchpay.planograma([AGUA]), mercs["TESTE B"])
    fora = [{"codigo": MIOJO[0], "nome": MIOJO[1], "saldo": 5}, {"codigo": PIPOCA[0], "nome": PIPOCA[1], "saldo": 0}]
    assert r.json()["rodada"]["fora_dos_planogramas"] == fora
    assert (await client.get("/api/planograma/rodada", headers=admin)).json()["fora_dos_planogramas"] == fora
    res = (await client.post("/api/planograma/rodada/atualizar-central", headers=admin)).json()
    assert res["marcados_exclusao"] == 2
    r = await client.post("/api/planograma/central/excluir", headers=admin, json={"codigos": [MIOJO[0], PIPOCA[0]]})
    assert r.json()["excluidos"] == 2 and r.json()["nao_marcados"] == []
    # o que já foi removido não volta a ser avisado na rodada seguinte, mesmo com lote no central
    assert (await rodada(client, admin, mercs, [COCA], [AGUA]))["marcados_exclusao"] == 0
    # e se voltar num planograma, entra de novo no próprio envio
    await limpar(client, admin)
    r = await enviar(client, admin, "confirmar", touchpay.planograma([COCA, MIOJO]), mercs["TESTE A"])
    assert r.json()["central"] == {"incluidos": 0, "reativados": 1}


async def test_manter_tira_a_marca(client, admin, mercs, db):
    await rodada(client, admin, mercs, [COCA], [AGUA])
    await db.lotes_central.insert_one({"_id": "lote-agua", "produto_codigo": AGUA[0], "quantidade": 2, "is_test": True})
    await rodada(client, admin, mercs, [COCA], [COCA])
    rod = (await client.get("/api/planograma/rodada", headers=admin)).json()
    assert rod["marcados_exclusao"] == 1
    r = await client.post("/api/planograma/central/manter", headers=admin, json={"codigos": [AGUA[0]]})
    assert r.json()["mantidos"] == 1
    central = {p["codigo"]: p for p in (await client.get("/api/planograma/central", headers=admin)).json()}
    assert central[AGUA[0]]["marcado_exclusao"] is False


async def test_cancelar_rodada_mantem_lista_do_mercadinho(client, admin, mercs, db):
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), mercs["TESTE A"])
    assert (await client.post("/api/planograma/rodada/cancelar", headers=admin)).status_code == 200
    assert (await client.post("/api/planograma/rodada/cancelar", headers=admin)).status_code == 404
    assert await db.produtos_mercadinho.count_documents({"ativo": True}) == 1
    assert await db.produtos_central.count_documents({"ativo": True}) == 1  # o que já deu entrada continua


# ---------- Datas de validade: um arquivo do TouchPay com todos os mercadinhos ----------
PONTO_A, PONTO_B = "144480 - TESTE PONTO A", "155555 - TESTE PONTO B"


def vencer(*linhas):
    """linhas = (ponto, produto, validade)"""
    return touchpay.validades([(pt, 1, p[0] + " ", p[1], p[2], 3, val) for pt, p, val in linhas])


async def enviar_validade(client, h, etapa, conteudo, vinculos=None):
    import json
    return await client.post(f"/api/planograma/validade/{etapa}", headers=h, data={"vinculos": json.dumps(vinculos or {})},
                             files={"arquivo": ("Produtos_a_vencer.xlsx", conteudo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


async def test_validade_arquivo_unico_separa_por_mercadinho(client, admin, mercs, db):
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA, MIOJO]), a)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)
    arq = vencer((PONTO_A, COCA, datetime(2027, 1, 10)), (PONTO_A, AGUA, datetime(2020, 1, 1)),
                 (PONTO_A, PIPOCA, datetime(2027, 5, 1)), (PONTO_B, COCA, datetime(2027, 2, 20)))
    # primeira vez: pede para ligar os pontos aos mercadinhos
    r = (await enviar_validade(client, admin, "previa", arq)).json()
    assert r["ok"] is False and {p["codigo"] for p in r["pontos"]} == {"144480", "155555"}
    vinc = {"144480": a, "155555": b}
    r = (await enviar_validade(client, admin, "previa", arq, vinc)).json()
    assert r["ok"] is True
    res = {p["mercadinho_nome"]: p["resumo"] for p in r["pontos"]}
    assert res["TESTE A"]["atualizados"] == 2 and res["TESTE A"]["sem_validade"] == 1 and res["TESTE A"]["vencidos"] == 1
    assert res["TESTE A"]["fora_da_lista"] == [{"codigo": PIPOCA[0], "nome": PIPOCA[1]}]
    assert res["TESTE B"]["atualizados"] == 1
    r = await enviar_validade(client, admin, "confirmar", arq, vinc)
    assert r.status_code == 200, r.text
    lista = {x["codigo"]: x["validade"] for x in (await client.get(f"/api/planograma/mercadinho/{a}", headers=admin)).json()}
    assert lista == {COCA[0]: "2027-01-10", AGUA[0]: "2020-01-01", MIOJO[0]: None}
    lista_b = (await client.get(f"/api/planograma/mercadinho/{b}", headers=admin)).json()
    assert lista_b[0]["validade"] == "2027-02-20"
    # agora reconhece sozinho; novo arquivo só do ponto A substitui as validades de A e não mexe em B
    r = await enviar_validade(client, admin, "confirmar", vencer((PONTO_A, MIOJO, datetime(2027, 3, 3))))
    assert r.status_code == 200, r.text
    lista = {x["codigo"]: x["validade"] for x in (await client.get(f"/api/planograma/mercadinho/{a}", headers=admin)).json()}
    assert lista == {COCA[0]: None, AGUA[0]: None, MIOJO[0]: "2027-03-03"}
    assert (await client.get(f"/api/planograma/mercadinho/{b}", headers=admin)).json()[0]["validade"] == "2027-02-20"
    # não depende da rodada do central (que continua aberta com A e B já enviados... concluída)
    assert await db.importacoes.count_documents({"tipo": "validade_planograma"}) == 3


async def test_validade_fica_no_registro_do_produto_e_alimenta_validade_e_transferencias(client, admin, mercs, db):
    """Base única: a validade e a quantidade ficam no registro do produto na lista do mercadinho, e a tela
    Validade e transferências lê dali, para todos os mercadinhos do arquivo."""
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), a)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)
    arq = vencer((PONTO_A, COCA, datetime(2020, 1, 10)), (PONTO_A, PIPOCA, datetime(2020, 2, 1)),
                 (PONTO_B, COCA, datetime(2020, 2, 20)))
    r = await enviar_validade(client, admin, "confirmar", arq, {"144480": a, "155555": b})
    assert r.status_code == 200, r.text
    regs = {(d["mercadinho_id"], d["produto_codigo"]): d async for d in db.produtos_mercadinho.find({"validade": {"$ne": None}})}
    assert set(regs) == {(a, COCA[0]), (b, COCA[0])}  # PIPOCA não está na lista de A: não é gravada
    assert all(d["quantidade_validade"] == 3 and d["is_test"] for d in regs.values())
    assert "validades_mercadinho" not in await db.list_collection_names()
    d = (await client.get("/api/validade", headers=admin, params={"situacao": "vencido", "local": "mercadinhos"})).json()
    assert {i["mercadinho_nome"] for i in d["itens"]} == {"TESTE A", "TESTE B"}
    # transferência desconta a quantidade do próprio registro
    reg_a = regs[(a, COCA[0])]
    r = await client.post("/api/validade/transferir", headers=admin, json={
        "origem": {"tipo": "mercadinho", "registro_id": reg_a["_id"]}, "destino": {"tipo": "central"}, "quantidade": 2})
    assert r.status_code == 201, r.text
    assert (await db.produtos_mercadinho.find_one({"_id": reg_a["_id"]}))["quantidade_validade"] == 1


async def test_preco_de_venda_do_mercadinho_vem_do_planograma(client, admin, mercs, db):
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    sem_preco = (PIPOCA[0], PIPOCA[1], PIPOCA[2], None, 1)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, sem_preco]), a)
    await enviar(client, admin, "confirmar", touchpay.planograma([(*COCA[:3], 13.5, 1)]), b)
    precos = {(p["mercadinho_id"], p["produto_codigo"]): p["preco_venda"] async for p in db.precos_mercadinho.find({})}
    assert precos == {(a, COCA[0]): 12.0, (b, COCA[0]): 13.5}  # cada mercadinho com o seu; sem preço não grava
    assert all([p["is_test"] async for p in db.precos_mercadinho.find({})])


async def test_tela_importar_do_touchpay_saiu(client, admin, db):
    assert (await client.get("/api/importacao/tipos", headers=admin)).status_code == 404
    perfis = (await client.get("/api/perfis", headers=admin)).json()
    assert "importacao" not in {c["chave"] for c in perfis["catalogo"]}
    # perfil antigo com a permissão: ela sai ao iniciar o app
    await db.perfis.insert_one({"_id": "antigo", "nome": "TESTE antigo", "permissoes": ["importacao", "planograma"], "is_test": True})
    from app.seed import garantir_dados_iniciais
    await garantir_dados_iniciais()
    assert (await db.perfis.find_one({"_id": "antigo"}))["permissoes"] == ["planograma"]


async def test_validade_so_depois_do_planograma_do_mesmo_dia(client, admin, mercs, db):
    """11/12/2026: a validade só sobe depois do planograma, no mesmo dia, de cada mercadinho do arquivo."""
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    arq = vencer((PONTO_A, COCA, datetime(2027, 1, 10)), (PONTO_B, COCA, datetime(2027, 2, 20)))
    vinc = {"144480": a, "155555": b}
    # nenhum planograma ainda
    r = (await enviar_validade(client, admin, "previa", arq, vinc)).json()
    assert r["ok"] is False and len(r["erros"]) == 2 and "planograma de hoje" in r["erros"][0]
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), a)
    # só A recebeu o planograma hoje: B bloqueia o arquivo todo
    r = (await enviar_validade(client, admin, "previa", arq, vinc)).json()
    assert r["ok"] is False and r["erros"] == [r["erros"][0]] and r["erros"][0].startswith("TESTE B:")
    r = await enviar_validade(client, admin, "confirmar", arq, vinc)
    assert r.status_code == 422 and await db.produtos_mercadinho.count_documents({"validade": {"$ne": None}}) == 0
    # planograma de ontem não vale
    ontem = datetime.now(timezone.utc) - timedelta(days=1, hours=1)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)
    await db.mercadinhos.update_one({"_id": b}, {"$set": {"ultimo_planograma_em": ontem}})
    r = (await enviar_validade(client, admin, "previa", arq, vinc)).json()
    assert r["ok"] is False and r["erros"][0].startswith("TESTE B:")
    # os dois com planograma hoje: passa
    await db.mercadinhos.update_one({"_id": b}, {"$set": {"ultimo_planograma_em": datetime.now(timezone.utc)}})
    assert (await enviar_validade(client, admin, "confirmar", arq, vinc)).status_code == 200
    # arquivo só com o ponto A não depende de B
    await db.mercadinhos.update_one({"_id": b}, {"$set": {"ultimo_planograma_em": ontem}})
    r = await enviar_validade(client, admin, "confirmar", vencer((PONTO_A, COCA, datetime(2027, 3, 3))))
    assert r.status_code == 200, r.text


async def test_validade_arquivo_errado(client, admin, mercs):
    r = await enviar_validade(client, admin, "previa", touchpay.planograma([COCA]))
    assert r.json()["ok"] is False and "Produtos a vencer" in r.json()["erros"][0]


async def test_atualizar_central_nao_mexe_em_quantidade_nem_validade(client, admin, mercs, db):
    await rodada(client, admin, mercs, [COCA], [AGUA])
    await db.lotes_central.insert_one({"_id": "lote-q", "produto_codigo": COCA[0], "quantidade": 7, "validade": "2027-01-01",
                                       "is_test": True})
    await rodada(client, admin, mercs, [(*COCA[:3], 15.0, 99)], [AGUA])
    lote = await db.lotes_central.find_one({"_id": "lote-q"})
    assert (lote["quantidade"], lote["validade"]) == (7, "2027-01-01")
    central = {p["codigo"]: p for p in (await client.get("/api/planograma/central", headers=admin)).json()}
    assert central[COCA[0]]["preco_venda"] == 15.0 and central[COCA[0]]["saldo"] == 7
    assert (await client.post("/api/planograma/rodada/atualizar-central", headers=admin)).status_code == 404


async def test_tres_mercadinhos_cada_um_na_sua_lista(client, admin, mercs):
    c = (await client.post("/api/mercadinhos", headers=admin, json={"nome": "TESTE C"})).json()["id"]
    for mid, itens in ((mercs["TESTE A"], [COCA, AGUA]), (mercs["TESTE B"], [MIOJO]), (c, [PIPOCA, COCA, MIOJO])):
        r = await enviar(client, admin, "confirmar", touchpay.planograma(itens), mid)
        assert r.status_code == 200, r.text
        assert r.json()["mercadinho"]["id"] == mid
    resumo = {m["nome"]: m for m in (await client.get("/api/planograma/mercadinhos", headers=admin)).json()}
    assert {n: m["produtos"] for n, m in resumo.items()} == {"TESTE A": 2, "TESTE B": 1, "TESTE C": 3}
    assert all(m["ultimo_planograma_em"] for m in resumo.values())
    assert {x["codigo"] for x in (await client.get(f"/api/planograma/mercadinho/{c}", headers=admin)).json()} == {PIPOCA[0], COCA[0], MIOJO[0]}


async def test_limpar_base_zera_listas_e_cancela_rodada(client, admin, mercs, db):
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), mercs["TESTE A"])
    await db.lotes_central.insert_one({"_id": "lc", "produto_codigo": COCA[0], "quantidade": 3, "is_test": True})
    r = await client.post("/api/planograma/limpar-base", headers=admin, json={"confirmacao": "sim"})
    assert r.status_code == 422
    assert await db.produtos_mercadinho.count_documents({}) == 2
    r = await client.post("/api/planograma/limpar-base", headers=admin, json={"confirmacao": "limpar"})
    assert r.json() == {"produtos_apagados": 2, "rodada_cancelada": True, "itens_compra_zerados": 0, "reservas_canceladas": 0}
    assert await db.produtos_mercadinho.count_documents({}) == 0
    resumo = (await client.get("/api/planograma/mercadinhos", headers=admin)).json()
    assert all(m["produtos"] == 0 and m["ultimo_planograma_em"] is None for m in resumo)
    assert (await client.get("/api/planograma/rodada", headers=admin)).json()["id"] is None
    # o estoque central fica como está
    assert await db.produtos_central.count_documents({"ativo": True}) == 2 and await db.lotes_central.count_documents({}) == 1
    # pode começar a rodada da semana de novo
    assert (await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), mercs["TESTE A"])).status_code == 200


async def test_validade_associar_ponto_a_outro_mercadinho(client, admin, mercs, db):
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), a)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)
    arq = vencer((PONTO_A, COCA, datetime(2027, 1, 10)))
    # primeiro o ponto A fica ligado ao mercadinho A
    assert (await enviar_validade(client, admin, "confirmar", arq, {"144480": a})).status_code == 200
    # agora o arquivo com o nome do ponto A vai para o mercadinho B: a escolha da tela vale
    r = (await enviar_validade(client, admin, "previa", arq, {"144480": b})).json()
    assert r["ok"] is True and r["pontos"][0]["mercadinho_nome"] == "TESTE B"
    r = await enviar_validade(client, admin, "confirmar", vencer((PONTO_A, COCA, datetime(2027, 9, 9))), {"144480": b})
    assert r.status_code == 200, r.text
    lb = (await client.get(f"/api/planograma/mercadinho/{b}", headers=admin)).json()
    la = (await client.get(f"/api/planograma/mercadinho/{a}", headers=admin)).json()
    assert lb[0]["validade"] == "2027-09-09" and la[0]["validade"] == "2027-01-10"
    # a ligação do ponto passou para B
    assert (await db.mercadinhos.find_one({"_id": b}))["codigo_touchpay"] == "144480"
    assert (await db.mercadinhos.find_one({"_id": a}))["codigo_touchpay"] is None
    # dois pontos para o mesmo mercadinho: recusa
    dois = vencer((PONTO_A, COCA, datetime(2027, 1, 1)), (PONTO_B, COCA, datetime(2027, 1, 1)))
    r = (await enviar_validade(client, admin, "previa", dois, {"144480": b, "155555": b})).json()
    assert r["ok"] is False and "dois pontos" in r["erros"][0]


async def test_limpar_base_zera_tambem_o_comprar_no_mercado(client, admin, mercs, db):
    await db.geracoes_lista.insert_one({"_id": "g1", "ativa": True, "data": "2026-12-03", "is_test": True})
    await db.itens_compra.insert_many([
        {"_id": "i1", "geracao_id": "g1", "ativa": True, "situacao": "a_comprar", "produto_codigo": COCA[0], "is_test": True},
        {"_id": "i2", "geracao_id": "g1", "ativa": True, "situacao": "comprado", "produto_codigo": AGUA[0], "is_test": True},
        {"_id": "i0", "geracao_id": "g0", "ativa": False, "situacao": "a_comprar", "produto_codigo": COCA[0], "is_test": True}])
    await db.separacoes.insert_many([
        {"_id": "s1", "geracao_id": "g1", "situacao": "reservada", "is_test": True},
        {"_id": "s2", "geracao_id": "g1", "situacao": "enviada", "is_test": True}])
    r = await client.post("/api/planograma/limpar-base", headers=admin, json={"confirmacao": "LIMPAR"})
    assert r.status_code == 200, r.text
    assert r.json()["itens_compra_zerados"] == 2 and r.json()["reservas_canceladas"] == 1
    lista = (await client.get("/api/compras/lista", headers=admin)).json()
    assert lista["geracao"] is None and lista["itens"] == []
    # compra já feita continua valendo (a entrega enviada fica)
    assert (await db.separacoes.find_one({"_id": "s2"}))["situacao"] == "enviada"
    assert (await db.separacoes.find_one({"_id": "s1"}))["situacao"] == "cancelada"


async def test_planograma_alimenta_a_lista_de_compra_com_as_regras_do_picklist(client, admin, mercs, db):
    """04/12/2026: o Picklist saiu; o planograma de cada mercadinho alimenta a lista (nível de par − atual)."""
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    # registro antigo do picklist (código do TouchPay) deixa de valer quando o planograma chega
    await db.estoque_mercadinho.insert_one({"_id": "velho", "mercadinho_id": a, "produto_codigo": "123", "nome": "Velho",
                                            "quantidade_pedida": 40, "ativo": True, "is_test": True})
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), a)     # par 5: COCA 2, AGUA 0
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, PIPOCA]), b)   # COCA 2, PIPOCA 3
    assert not (await db.estoque_mercadinho.find_one({"_id": "velho"}))["ativo"]
    e = await db.estoque_mercadinho.find_one({"mercadinho_id": a, "produto_codigo": COCA[0]})
    assert (e["quantidade_pedida"], e["estoque_local"], e["estoque_desejado"], e["origem"]) == (2, 3, 5, "planograma")
    # o central cobre primeiro: 1 un de pipoca no central
    await db.lotes_central.insert_one({"_id": "lp", "produto_codigo": PIPOCA[0], "produto_nome": PIPOCA[1], "validade": None,
                                       "quantidade": 1, "custo_unitario": 2.0, "is_test": True})
    r = await client.post("/api/lista-compra/gerar", headers=admin)
    assert r.status_code == 201, r.text
    itens = {i["produto_codigo"]: i for i in r.json()["itens_compra"]}
    assert set(itens) == {COCA[0], PIPOCA[0]}
    assert itens[COCA[0]]["quantidade"] == 4 and {d["mercadinho_id"] for d in itens[COCA[0]]["destinos"]} == {a, b}
    assert itens[PIPOCA[0]]["quantidade"] == 2
    assert itens[COCA[0]]["preco_venda"] == 12.0  # preço do planograma
    # Limpar base zera também essa base: a próxima lista sai vazia
    await client.post("/api/planograma/limpar-base", headers=admin, json={"confirmacao": "LIMPAR"})
    assert await db.estoque_mercadinho.count_documents({"ativo": True}) == 0
    r = await client.post("/api/lista-compra/gerar", headers=admin)
    assert r.json()["itens_compra"] == []
