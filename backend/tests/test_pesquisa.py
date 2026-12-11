"""Pesquisa nas câmeras: agenda dos dias por mercadinho (03/12/2026)."""
from datetime import datetime, timedelta

from .test_cobranca import base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401
from .test_ocorrencias import ASTRONAUTA, BRASILIA, nova_ocorrencia

HOJE = lambda: datetime.now(BRASILIA).date()  # noqa: E731
ONTEM = lambda: (HOJE() - timedelta(days=1)).isoformat()  # noqa: E731
ANTEONTEM = lambda: (HOJE() - timedelta(days=2)).isoformat()  # noqa: E731


async def pegar(client, h, merc="P", dia=None, esperado=201):
    r = await client.post("/api/pesquisa/pegar", headers=h, json={"mercadinho_id": merc, "dia": dia or ONTEM()})
    assert r.status_code == esperado, r.text
    return r.json()


async def acao(client, h, pid, nome, esperado=200, **corpo):
    if nome in ("almoco", "fim-expediente") and "horario_gravacao" not in corpo:
        corpo["horario_gravacao"] = "10:00"
    r = await client.post(f"/api/pesquisa/{pid}/{nome}", headers=h, json=corpo or None)
    assert r.status_code == esperado, r.text
    return r.json()


async def test_so_dias_que_ja_passaram(client, admin, base):
    r = await pegar(client, admin, dia=HOJE().isoformat(), esperado=422)
    assert "já passaram" in r["detail"]
    await pegar(client, admin, dia=(HOJE() + timedelta(days=3)).isoformat(), esperado=422)
    await pegar(client, admin, merc="XX", esperado=422)
    p = await pegar(client, admin)
    assert p["situacao"] == "em_andamento" and p["cor"] == "amarelo" and p["operador_nome"] == "Admin Teste" and p["inicio"]
    assert p["is_test"] is True


async def test_um_operador_por_dia_e_um_dia_por_operador(client, admin, base, criar_funcionario, db):
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    _, h = await criar_funcionario("operador_mercadinho", nome="Operador Um")
    p = await pegar(client, h)
    # outro operador não pega o mesmo mercadinho no mesmo dia
    r = await pegar(client, admin, esperado=409)
    assert "Operador Um" in r["detail"]
    # mas pega outro mercadinho no mesmo dia (cada operador pega um mercadinho)
    await pegar(client, admin, merc="A")
    # quem já está com um dia não abre outro até terminar
    r = await pegar(client, h, merc="B", esperado=409)
    assert "Termine" in r["detail"]
    # nem durante a pausa
    await acao(client, h, p["id"], "almoco")
    await pegar(client, h, merc="B", esperado=409)
    # outro operador não mexe no dia dele
    await acao(client, admin, p["id"], "voltar-almoco", esperado=409)
    await acao(client, h, p["id"], "voltar-almoco")
    await acao(client, h, p["id"], "terminar")
    # terminado: ninguém pega de novo e ele já pode pegar outro
    meu = (await client.get("/api/pesquisa/meu-dia", headers=admin)).json()
    await acao(client, admin, meu["id"], "terminar")
    r = await pegar(client, admin, esperado=409)
    assert "terminado" in r["detail"]
    await pegar(client, h, merc="B")


async def test_pausas_em_par_e_historico(client, admin, base, db):
    p = await pegar(client, admin)
    pid = p["id"]
    await acao(client, admin, pid, "voltar-almoco", esperado=409)      # não saiu
    await acao(client, admin, pid, "inicio-expediente", esperado=409)  # não encerrou
    assert (await acao(client, admin, pid, "almoco"))["situacao"] == "almoco"
    await acao(client, admin, pid, "almoco", esperado=409)
    await acao(client, admin, pid, "fim-expediente", esperado=409)     # volte do almoço antes
    await acao(client, admin, pid, "terminar", esperado=409)
    assert (await acao(client, admin, pid, "voltar-almoco"))["situacao"] == "em_andamento"
    f = await acao(client, admin, pid, "fim-expediente")
    assert f["situacao"] == "fora_expediente" and f["cor"] == "amarelo"
    await acao(client, admin, pid, "voltar-almoco", esperado=409)
    await acao(client, admin, pid, "inicio-expediente")
    t = await acao(client, admin, pid, "terminar")
    assert t["situacao"] == "terminado" and t["cor"] == "vermelho" and t["termino"]
    tipos = [e["tipo"] for e in t["eventos"]]
    assert tipos == ["pegou", "saiu_almoco", "voltou_almoco", "fim_expediente", "inicio_expediente", "terminou"]
    assert all(e["por_nome"] == "Admin Teste" and e["em"] for e in t["eventos"])
    assert await db.auditoria.count_documents({"acao": {"$regex": "^pesquisa_"}}) == 6

    # tempo trabalhado não conta as pausas
    base_t = datetime(2026, 12, 1, 8, 0, tzinfo=BRASILIA)
    eventos = [(0, "pegou"), (60, "saiu_almoco"), (120, "voltou_almoco"), (180, "fim_expediente"),
               (24 * 60, "inicio_expediente"), (24 * 60 + 30, "terminou")]
    await db.pesquisa_dias.update_one({"_id": pid}, {"$set": {"eventos": [
        {"tipo": tp, "em": base_t + timedelta(minutes=m), "por_id": "x", "por_nome": "x"} for m, tp in eventos]}})
    d = (await client.get(f"/api/pesquisa/{pid}", headers=admin)).json()
    assert d["minutos_trabalhados"] == 60 + 60 + 30

    h = (await client.get(f"/api/pesquisa/historico?de={ONTEM()}&ate={ONTEM()}", headers=admin)).json()
    assert [x["id"] for x in h["dias"]] == [pid] and h["dias"][0]["ocorrencias"] == 0
    assert (await client.get(f"/api/pesquisa/historico?ate={ANTEONTEM()}", headers=admin)).json()["dias"] == []


async def test_agenda_do_mes(client, admin, base):
    p = await pegar(client, admin, merc="A")
    a = (await client.get(f"/api/pesquisa/agenda?mes={ONTEM()[:7]}", headers=admin)).json()
    assert [m["nome"] for m in a["mercadinhos"]] == ["Mercadinho A", "Mercadinho B", "Mercadinho P"]
    assert a["dias"][ONTEM()]["A"] == {"id": p["id"], "situacao": "em_andamento", "cor": "amarelo", "operador_nome": "Admin Teste"}
    assert "P" not in a["dias"][ONTEM()]  # sem registro = verde
    assert a["meu_dia"]["id"] == p["id"] and a["admin"] is True and a["hoje"] == HOJE().isoformat()
    assert (await client.get("/api/pesquisa/agenda?mes=xx", headers=admin)).status_code == 422


async def test_so_administrador_cancela_e_reabre(client, admin, base, criar_funcionario, db):
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    _, h = await criar_funcionario("operador_mercadinho", nome="Operador Um")
    _, h2 = await criar_funcionario("operador_mercadinho", login="func.dois", nome="Operador Dois")
    p = await pegar(client, h)
    await acao(client, h, p["id"], "almoco")
    await acao(client, h2, p["id"], "cancelar", esperado=403)
    await acao(client, h, p["id"], "cancelar", esperado=403)
    # cancelar apaga os horários do operador e deixa o dia verde (motivo é opcional)
    livre = await acao(client, admin, p["id"], "cancelar", motivo="Pegou o dia errado")
    assert livre["situacao"] == "livre" and livre["cor"] == "verde" and livre["operador_nome"] is None
    assert livre["eventos"] == [] and livre["minutos_trabalhados"] == 0
    aud = await db.auditoria.find_one({"acao": "pesquisa_cancelado"})
    assert aud["detalhes"]["operador"] == "Operador Um" and aud["detalhes"]["motivo"] == "Pegou o dia errado"
    # sem nenhum horário, o dia some da consulta do histórico e do operador
    assert (await client.get("/api/pesquisa/historico", headers=admin)).json()["dias"] == []
    assert (await client.get("/api/pesquisa/meu-dia", headers=h)).json() is None
    await acao(client, admin, p["id"], "cancelar", esperado=409)  # já está livre
    # outro pega o mesmo dia (mesmo registro); o administrador também pode cancelar sem motivo
    p2 = await pegar(client, h2)
    assert p2["id"] == p["id"]
    await acao(client, h2, p["id"], "terminar")
    await acao(client, admin, p["id"], "cancelar", esperado=409)  # terminado: só reabrir
    await acao(client, admin, p["id"], "reabrir", esperado=422, motivo=" ")  # reabrir pede motivo
    await acao(client, h2, p["id"], "reabrir", esperado=403, motivo="x")
    r = await acao(client, admin, p["id"], "reabrir", motivo="Faltou ver a câmera 2")
    assert r["situacao"] == "livre"
    assert [e["tipo"] for e in r["eventos"]] == ["pegou", "terminou", "reaberto"]
    assert r["eventos"][2]["motivo"] == "Faltou ver a câmera 2" and r["eventos"][2]["por_nome"] == "Admin Teste"
    # quem pega depois de reaberto e é cancelado: some só a parte dele, o que veio antes fica
    _, h3 = await criar_funcionario("operador_mercadinho", login="func.tres", nome="Operador Tres")
    await pegar(client, h3)
    c = await acao(client, admin, p["id"], "cancelar")
    assert [e["tipo"] for e in c["eventos"]] == ["pegou", "terminou", "reaberto"]
    assert (await db.auditoria.count_documents({"acao": "pesquisa_cancelado"})) == 2
    # consulta por operador: o cancelado não aparece; quem terminou aparece
    ops = {o["nome"]: o["id"] for o in (await client.get("/api/pesquisa/historico", headers=admin)).json()["operadores"]}
    assert "Operador Um" not in ops and "Operador Tres" not in ops
    assert len((await client.get(f"/api/pesquisa/historico?operador_id={ops['Operador Dois']}", headers=admin)).json()["dias"]) == 1


async def test_cancelar_mantem_as_ocorrencias(client, admin, base, criar_funcionario, db):
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    _, h = await criar_funcionario("operador_mercadinho", nome="Operador Um")
    _, h2 = await criar_funcionario("operador_mercadinho", login="func.dois", nome="Operador Dois")
    p = await pegar(client, h)
    d = await nova_ocorrencia(client, h, ("a.jpg", ASTRONAUTA, "image/jpeg"), data_hora=f"{ONTEM()}T15:00", pegar=False)
    await acao(client, admin, p["id"], "cancelar")
    o = await db.ocorrencias.find_one({"_id": d["ocorrencia"]["id"]})
    assert o and o["pesquisa_id"] == p["id"]
    await pegar(client, h2)  # quem pega depois vê a ocorrência no dia
    det = (await client.get(f"/api/pesquisa/{p['id']}", headers=h2)).json()
    assert [x["id"] for x in det["ocorrencias"]] == [d["ocorrencia"]["id"]]


async def test_nova_ocorrencia_so_a_partir_do_dia_pego(client, admin, base):
    foto = ("a.jpg", ASTRONAUTA, "image/jpeg")
    ontem_15h = f"{ONTEM()}T15:00"
    r = await nova_ocorrencia(client, admin, foto, data_hora=ontem_15h, esperado=409, pegar=False)
    assert "pegue antes um dia" in r["detail"]
    p = await pegar(client, admin)
    # outro mercadinho ou outra data: recusa
    r = await nova_ocorrencia(client, admin, foto, mercadinho="A", data_hora=ontem_15h, esperado=422, pegar=False)
    assert "Mercadinho P" in r["detail"]
    r = await nova_ocorrencia(client, admin, foto, data_hora=f"{ANTEONTEM()}T15:00", esperado=422, pegar=False)
    assert "data da ocorrência" in r["detail"]
    # pausado: recusa
    await acao(client, admin, p["id"], "almoco")
    r = await nova_ocorrencia(client, admin, foto, data_hora=ontem_15h, esperado=409, pegar=False)
    assert "almoço" in r["detail"]
    await acao(client, admin, p["id"], "voltar-almoco")
    await acao(client, admin, p["id"], "fim-expediente")
    r = await nova_ocorrencia(client, admin, foto, data_hora=ontem_15h, esperado=409, pegar=False)
    assert "expediente" in r["detail"]
    await acao(client, admin, p["id"], "inicio-expediente")
    # trabalhando no dia: aceita e liga a ocorrência ao dia
    d = await nova_ocorrencia(client, admin, foto, data_hora=ontem_15h, pegar=False)
    assert d["ocorrencia"]["pesquisa_id"] == p["id"]
    det = (await client.get(f"/api/pesquisa/{p['id']}", headers=admin)).json()
    assert [o["id"] for o in det["ocorrencias"]] == [d["ocorrencia"]["id"]]
    h = (await client.get("/api/pesquisa/historico", headers=admin)).json()
    assert h["dias"][0]["ocorrencias"] == 1


async def test_permissao(client, base, criar_funcionario):
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/pesquisa/agenda", headers=h)).status_code == 403
    assert (await client.post("/api/pesquisa/pegar", headers=h, json={"mercadinho_id": "P", "dia": ONTEM()})).status_code == 403


async def test_nao_houve_quebra(client, admin, base, criar_funcionario, db):
    """05/12/2026: botão azul "Não houve quebra" no dia verde e ao lado de "Terminei o dia"; fica no histórico."""
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    _, h = await criar_funcionario("operador_mercadinho", nome="Operador Um")
    # direto no dia verde, sem pegar
    r = await client.post("/api/pesquisa/sem-quebra", headers=h, json={"mercadinho_id": "P", "dia": HOJE().isoformat()})
    assert r.status_code == 422
    r = await client.post("/api/pesquisa/sem-quebra", headers=h, json={"mercadinho_id": "P", "dia": ANTEONTEM()})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["situacao"] == "sem_quebra" and d["cor"] == "azul" and d["operador_nome"] == "Operador Um" and d["is_test"] is True
    assert [(e["tipo"], e["nome"], e["por_nome"]) for e in d["eventos"]] == [("sem_quebra", "Não houve quebra", "Operador Um")]
    assert await db.auditoria.find_one({"acao": "pesquisa_sem_quebra"})
    assert (await client.get("/api/pesquisa/meu-dia", headers=h)).json() is None  # não segura o dia
    ag = (await client.get(f"/api/pesquisa/agenda?mes={ANTEONTEM()[:7]}", headers=h)).json()
    assert ag["dias"][ANTEONTEM()]["P"]["cor"] == "azul"
    # já marcado: ninguém pega nem marca de novo
    r = await pegar(client, admin, dia=ANTEONTEM(), esperado=409)
    assert "sem quebra" in r["detail"]
    r = await client.post("/api/pesquisa/sem-quebra", headers=admin, json={"mercadinho_id": "P", "dia": ANTEONTEM()})
    assert r.status_code == 409
    # o administrador reabre (dia verde) e o histórico continua
    rr = await acao(client, admin, d["id"], "reabrir", motivo="Rever câmera 1")
    assert rr["situacao"] == "livre" and [e["tipo"] for e in rr["eventos"]] == ["sem_quebra", "reaberto"]
    # ao lado de "Terminei o dia": termina o dia pego como sem quebra
    p = await pegar(client, h)
    await acao(client, h, p["id"], "almoco")
    await acao(client, h, p["id"], "sem-quebra", esperado=409)  # pausado
    await acao(client, h, p["id"], "voltar-almoco")
    t = await acao(client, h, p["id"], "sem-quebra")
    assert t["situacao"] == "sem_quebra" and t["cor"] == "azul" and t["termino"]
    assert [e["tipo"] for e in t["eventos"]] == ["pegou", "saiu_almoco", "voltou_almoco", "sem_quebra"]
    assert (await client.get("/api/pesquisa/meu-dia", headers=h)).json() is None
    hist = (await client.get("/api/pesquisa/historico", headers=admin)).json()["dias"]
    assert {x["situacao"] for x in hist} == {"sem_quebra", "livre"}


async def test_nao_houve_quebra_recusa_com_ocorrencia(client, admin, base):
    p = await pegar(client, admin)
    await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"), data_hora=f"{ONTEM()}T15:00", pegar=False)
    r = await acao(client, admin, p["id"], "sem-quebra", esperado=409)
    assert "houve quebra" in r["detail"]


async def test_terminar_recusa_com_ocorrencia_em_andamento(client, admin, base):
    """11/12/2026: não termina o dia enquanto houver ocorrência dele sem concluir; concluída ou excluída, termina."""
    p = await pegar(client, admin)
    foto = ("a.jpg", ASTRONAUTA, "image/jpeg")
    o1 = (await nova_ocorrencia(client, admin, foto, data_hora=f"{ONTEM()}T15:00", pegar=False))["ocorrencia"]
    o2 = (await nova_ocorrencia(client, admin, foto, data_hora=f"{ONTEM()}T16:00", pegar=False))["ocorrencia"]
    r = await acao(client, admin, p["id"], "terminar", esperado=409)
    assert "em andamento" in r["detail"] and "Conclua ou exclua" in r["detail"]
    # conclui a primeira: a segunda ainda está em andamento
    d = (await client.post(f"/api/ocorrencias/{o1['id']}/pessoa", headers=admin, json={})).json()
    await client.put(f"/api/orcamentos/{d['orcamento']['id']}/itens", headers=admin, json={"itens": [{"produto_codigo": "2001", "quantidade": 1}]})
    assert (await client.post(f"/api/ocorrencias/{o1['id']}/concluir", headers=admin)).status_code == 200
    r = await acao(client, admin, p["id"], "terminar", esperado=409)
    assert f"nº {o2['numero']}" in r["detail"]
    # exclui a segunda: agora termina
    assert (await client.delete(f"/api/ocorrencias/{o2['id']}", headers=admin)).status_code in (200, 204)
    t = await acao(client, admin, p["id"], "terminar")
    assert t["situacao"] == "terminado"


async def test_pausa_pede_horario_da_gravacao(client, admin, base):
    """08/12/2026: na pausa o operador informa o horário da gravação em que parou, para continuar dali na volta."""
    pid = (await pegar(client, admin))["id"]
    for ruim in ("", "25:00", "14:61", "abc"):
        r = await acao(client, admin, pid, "almoco", esperado=422, horario_gravacao=ruim)
        assert "horário da gravação" in r["detail"]
    r = await client.post(f"/api/pesquisa/{pid}/almoco", headers=admin)  # sem corpo
    assert r.status_code == 422
    a = await acao(client, admin, pid, "almoco", horario_gravacao="9:05")
    assert a["situacao"] == "almoco" and a["horario_gravacao"] == "09:05"
    assert a["eventos"][-1]["horario_gravacao"] == "09:05"
    v = await acao(client, admin, pid, "voltar-almoco")
    assert v["horario_gravacao"] == "09:05"  # na volta mostra de onde continuar
    await acao(client, admin, pid, "fim-expediente", esperado=422, horario_gravacao="")
    f = await acao(client, admin, pid, "fim-expediente", horario_gravacao="17:42:10")
    assert f["horario_gravacao"] == "17:42" and f["eventos"][-1]["horario_gravacao"] == "17:42"
    meu = (await client.get("/api/pesquisa/meu-dia", headers=admin)).json()
    assert meu["horario_gravacao"] == "17:42"
    # pausa fora de hora continua recusando pela situação (409), antes de olhar o horário
    await acao(client, admin, pid, "almoco", esperado=409, horario_gravacao="xx")
