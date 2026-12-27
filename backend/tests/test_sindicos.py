"""Síndicos: cadastro, envio pelo WhatsApp com o nome do síndico e acompanhamento com baixa (03/12/2026)."""
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

from .test_cobranca import base, nova_pessoa  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401


async def enviar(client, h, pessoa_id, **extra):
    r = await client.post(f"/api/pessoas/{pessoa_id}/envios-sindico", headers=h, json={"canal": "whatsapp_pc", **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def test_cadastro_do_sindico_so_nome_e_telefone(client, admin, base, db):
    lista = (await client.get("/api/sindicos", headers=admin)).json()
    p = next(s for s in lista if s["mercadinho_id"] == "P")
    assert p["nome"] == "Sr. João" and p["telefone"] == "5561988887777" and p["aguardando"] == 0
    r = await client.put("/api/sindicos/P", headers=admin, json={"nome": " Dona Maria ", "telefone": "(61) 97777-6666"})
    assert r.status_code == 200 and r.json() == {"mercadinho_id": "P", "mercadinho_nome": r.json()["mercadinho_nome"],
                                                 "nome": "Dona Maria", "telefone": "5561977776666"}
    m = await db.mercadinhos.find_one({"_id": "P"})
    assert m["sindico_nome"] == "Dona Maria" and m["sindico_telefone"] == "5561977776666"  # o mesmo da tela Mercadinhos
    assert (await client.put("/api/sindicos/P", headers=admin, json={"nome": "X", "telefone": "123"})).status_code == 422
    assert (await client.put("/api/sindicos/P", headers=admin, json={"nome": "", "telefone": "61977776666"})).status_code == 422
    assert (await client.put("/api/sindicos/nao-existe", headers=admin, json={"nome": "X"})).status_code == 404
    r = await client.put("/api/sindicos/P", headers=admin, json={"nome": "", "telefone": ""})  # apagar o síndico
    assert r.status_code == 200 and r.json()["nome"] == "" and r.json()["telefone"] == ""
    assert await db.auditoria.count_documents({"acao": "sindico_alterado"}) == 2


async def test_mensagem_do_whatsapp_com_nome_do_sindico_e_data_da_ocorrencia(client, admin, base, db):
    p = await nova_pessoa(client, admin)
    d = await enviar(client, admin, p["id"])
    t = d["texto"]
    assert t.startswith("Olá, Sr. João!") and "Pedimos encarecidamente" in t and "reconhecimento" in t
    assert "R$" not in t and "Coca" not in t and "esteve no mercadinho em" not in t
    assert unquote(d["whatsapp_url"]) == f"https://wa.me/5561988887777?text={t}"
    assert unquote(d["whatsapp_web_url"]) == f"https://web.whatsapp.com/send?phone=5561988887777&text={t}"  # PC: WhatsApp Web
    assert d["envio"]["situacao"] == "aguardando" and d["envio"]["pessoa_rotulo"] == p["rotulo"]
    # enviado de uma ocorrência: a mensagem diz quando a pessoa esteve no mercadinho (hora de Brasília)
    quando = datetime(2026, 12, 2, 17, 30, tzinfo=timezone.utc)
    await db.ocorrencias.insert_one({"_id": "oc1", "numero": 7, "pessoa_id": p["id"], "mercadinho_id": "P",
                                     "data_hora": quando, "situacao": "concluida", "is_test": True})
    d = await enviar(client, admin, p["id"], ocorrencia_id="oc1")
    assert "esteve no mercadinho em 02/12/2026 às 14:30" in d["texto"] and d["envio"]["ocorrencia_numero"] == 7
    r = await client.post(f"/api/pessoas/{p['id']}/envios-sindico", headers=admin, json={"canal": "whatsapp_pc", "ocorrencia_id": "x"})
    assert r.status_code == 404
    # mercadinho sem síndico: mensagem sem nome
    await client.put("/api/sindicos/P", headers=admin, json={"nome": "", "telefone": ""})
    d = await enviar(client, admin, p["id"])
    assert d["texto"].startswith("Olá! Tudo bem?") and d["whatsapp_web_url"].startswith("https://web.whatsapp.com/send?text=")


async def test_acompanhamento_e_baixa_identificado(client, admin, base, db):
    p = await nova_pessoa(client, admin)
    outra = await nova_pessoa(client, admin)
    e1 = (await enviar(client, admin, p["id"]))["envio"]
    d2 = await enviar(client, admin, p["id"])  # já registrado: segue o envio e entra no histórico como reenvio
    assert d2["reenvio"] is True and d2["vezes"] == 2 and d2["envio"]["id"] == e1["id"] and d2["whatsapp_web_url"]
    assert len(d2["envio"]["reenvios"]) == 1 and d2["envio"]["reenvios"][0]["funcionario_nome"] == "Admin Teste"
    d3 = await enviar(client, admin, p["id"])
    assert d3["vezes"] == 3 and await db.envios_sindico.count_documents({"pessoa_id": p["id"]}) == 1
    assert await db.auditoria.count_documents({"acao": "foto_reenviada_sindico"}) == 2
    # registro antigo duplicado (de antes desta regra), para testar a baixa junto
    e2 = {"id": "e2"}
    await db.envios_sindico.insert_one({"_id": "e2", "pessoa_id": p["id"], "mercadinho_id": "P", "mercadinho_nome": "P",
                                        "canal": "whatsapp_pc", "funcionario_nome": "Ana", "is_test": True,
                                        "data": datetime.now(timezone.utc), "situacao": "aguardando"})
    e3 = (await enviar(client, admin, outra["id"]))["envio"]
    await db.envios_sindico.update_one({"_id": e1["id"]}, {"$set": {"data": datetime.now(timezone.utc) - timedelta(days=3)}})
    await db.ocorrencias.insert_one({"_id": "oc1", "numero": 1, "pessoa_id": p["id"], "pessoa_rotulo": p["rotulo"],
                                     "mercadinho_id": "P", "data_hora": datetime.now(timezone.utc), "situacao": "concluida",
                                     "is_test": True})
    r = (await client.get("/api/sindicos/envios", headers=admin)).json()
    assert r["contagem"] == {"aguardando": 3, "respondido": 0}
    assert [e["id"] for e in r["envios"]][0] == e1["id"]  # quem espera há mais tempo vem primeiro
    assert r["envios"][0]["dias_aguardando"] == 3 and r["envios"][0]["tem_foto"] and r["envios"][0]["data"]
    assert r["envios"][0]["funcionario_nome"] == "Admin Teste" and r["envios"][0]["sindico_nome"] == "Sr. João"
    foto = await client.get(f"/api/sindicos/envios/{e1['id']}/foto", headers=admin)
    assert foto.status_code == 200 and foto.headers["content-type"] == "image/png"

    # baixa sem nome não passa; telefone inválido não grava nada
    url = f"/api/sindicos/envios/{e1['id']}/baixa"
    assert (await client.post(url, headers=admin, json={"resultado": "identificado"})).status_code == 422
    r = await client.post(url, headers=admin, json={"resultado": "identificado", "nome": "Carlos", "telefone": "12"})
    assert r.status_code == 422 and (await db.pessoas.find_one({"_id": p["id"]}))["nome"] is None
    r = await client.post(url, headers=admin, json={"resultado": "identificado", "nome": " Carlos Silva ", "apartamento": "Bloco B 302",
                                                    "telefone": "(61) 95555-4444", "observacao": "Respondeu às 20h"})
    assert r.status_code == 200, r.text
    e = r.json()["envio"]
    assert e["situacao"] == "respondido" and e["resultado"] == "identificado" and e["respondido_em"]
    assert e["baixa_por_nome"] == "Admin Teste" and e["observacao_resposta"] == "Respondeu às 20h"
    assert r.json()["outros_envios_baixados"] == 1  # o 2º envio da mesma pessoa recebe baixa junto
    pes = await db.pessoas.find_one({"_id": p["id"]})
    assert pes["nome"] == "Carlos Silva" and pes["apartamento"] == "Bloco B 302" and pes["telefone"] == "5561955554444"
    assert (await db.ocorrencias.find_one({"_id": "oc1"}))["pessoa_rotulo"] == "Carlos Silva"  # aparece na ocorrência
    assert (await db.envios_sindico.find_one({"_id": e2["id"]}))["situacao"] == "respondido"
    assert (await db.envios_sindico.find_one({"_id": e3["id"]}))["situacao"] == "aguardando"
    assert (await client.post(url, headers=admin, json={"resultado": "nao_reconheceu"})).status_code == 409
    assert await db.auditoria.find_one({"acao": "sindico_respondeu"})
    assert await db.auditoria.find_one({"acao": "pessoa_alterada", "detalhes.origem": "resposta do síndico"})

    r = (await client.get("/api/sindicos/envios?situacao=respondido", headers=admin)).json()
    assert r["contagem"] == {"aguardando": 1, "respondido": 2} and r["envios"][0]["pessoa_rotulo"] == "Carlos Silva"
    assert len((await client.get("/api/sindicos/envios?situacao=todos", headers=admin)).json()["envios"]) == 3
    assert (await client.get("/api/sindicos/envios?situacao=x", headers=admin)).status_code == 422
    assert (await client.get("/api/sindicos/envios?mercadinho_id=outro", headers=admin)).json()["contagem"]["aguardando"] == 0


async def test_nao_reconheceu_reenviar_e_reabrir(client, admin, base, db):
    p = await nova_pessoa(client, admin)
    e = (await enviar(client, admin, p["id"]))["envio"]
    r = await client.post(f"/api/sindicos/envios/{e['id']}/reenviar", headers=admin, json={"canal": "whatsapp_pc"})
    assert r.status_code == 200 and len(r.json()["envio"]["reenvios"]) == 1 and r.json()["whatsapp_url"].startswith("https://wa.me/55619")
    assert r.json()["whatsapp_web_url"].startswith("https://web.whatsapp.com/send?phone=5561988887777&text=")
    r = await client.post(f"/api/sindicos/envios/{e['id']}/baixa", headers=admin, json={"resultado": "nao_reconheceu"})
    assert r.status_code == 200 and r.json()["envio"]["resultado"] == "nao_reconheceu"
    assert (await db.pessoas.find_one({"_id": p["id"]}))["nome"] is None
    assert (await client.post(f"/api/sindicos/envios/{e['id']}/reenviar", headers=admin, json={"canal": "whatsapp_pc"})).status_code == 409
    r = await client.post(f"/api/sindicos/envios/{e['id']}/reabrir", headers=admin)
    assert r.status_code == 200 and r.json()["situacao"] == "aguardando" and "resultado" not in r.json()
    assert (await client.post(f"/api/sindicos/envios/{e['id']}/reabrir", headers=admin)).status_code == 409
    assert (await client.post("/api/sindicos/envios/nao-existe/baixa", headers=admin, json={"resultado": "nao_reconheceu"})).status_code == 404


async def test_envio_antigo_sem_situacao_aparece_como_aguardando(client, admin, base, db):
    p = await nova_pessoa(client, admin)
    await db.envios_sindico.insert_one({"_id": "antigo", "pessoa_id": p["id"], "mercadinho_id": "P", "mercadinho_nome": "P",
                                        "canal": "whatsapp_pc", "funcionario_nome": "Ana", "data": datetime.now(timezone.utc),
                                        "is_test": True})
    r = (await client.get("/api/sindicos/envios", headers=admin)).json()
    assert r["envios"][0]["situacao"] == "aguardando" and r["envios"][0]["pessoa_rotulo"] == p["rotulo"]


async def test_permissoes_sindicos(client, admin, base, criar_funcionario, db):
    p = await nova_pessoa(client, admin)
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/sindicos/envios", headers=h)).status_code == 403
    assert (await client.put("/api/sindicos/P", headers=h, json={"nome": "X"})).status_code == 403
    assert (await client.post(f"/api/pessoas/{p['id']}/envios-sindico", headers=h, json={"canal": "whatsapp_pc"})).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    assert (await client.post(f"/api/pessoas/{p['id']}/envios-sindico", headers=h, json={"canal": "whatsapp_pc"})).status_code == 201
    # 27/12/2026: no modelo novo quem vê as câmeras também anota a resposta; no anterior, só com "sindicos"
    assert (await client.get("/api/sindicos/envios", headers=h)).status_code == 200
    await client.put("/api/parametros", headers=admin, json={"modelo_prevencao": "anterior"})
    assert (await client.get("/api/sindicos/envios", headers=h)).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["sindicos"]}})
    assert (await client.get("/api/sindicos/envios", headers=h)).status_code == 200
    assert (await client.post(f"/api/pessoas/{p['id']}/envios-sindico", headers=h, json={"canal": "whatsapp_pc"})).status_code == 201


async def test_excluir_registro_do_envio(client, admin, base, criar_funcionario, db):
    p = await nova_pessoa(client, admin)
    e = (await enviar(client, admin, p["id"]))["envio"]
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.delete(f"/api/sindicos/envios/{e['id']}", headers=h)).status_code == 403
    r = await client.delete(f"/api/sindicos/envios/{e['id']}", headers=admin)
    assert r.status_code == 200 and await db.envios_sindico.count_documents({}) == 0
    assert (await client.delete(f"/api/sindicos/envios/{e['id']}", headers=admin)).status_code == 404
    assert await db.auditoria.find_one({"acao": "sindico_envio_excluido", "detalhes.envio": e["id"]})
    # depois de excluir, um envio novo cria registro novo
    d = await enviar(client, admin, p["id"])
    assert d["reenvio"] is False and d["vezes"] == 1
    # respondido também pode ser excluído; depois da resposta, enviar de novo cria outro registro
    await client.post(f"/api/sindicos/envios/{d['envio']['id']}/baixa", headers=admin, json={"resultado": "nao_reconheceu"})
    assert (await enviar(client, admin, p["id"]))["reenvio"] is False
    assert (await client.delete(f"/api/sindicos/envios/{d['envio']['id']}", headers=admin)).status_code == 200


async def test_card_da_pessoa_mostra_enviado_ao_sindico(client, admin, base, db):
    """14/12/2026: o card em Pessoas e orçamento mostra "Enviado ao síndico" com a data do último envio."""
    p = await nova_pessoa(client, admin)
    outra = await nova_pessoa(client, admin)
    e1 = (await enviar(client, admin, p["id"]))["envio"]
    ps = {x["id"]: x for x in (await client.get("/api/pessoas", headers=admin)).json()["pessoas"]}
    assert ps[p["id"]]["enviado_sindico_em"][:19] == e1["data"][:19]
    assert ps[outra["id"]]["enviado_sindico_em"] is None
    d2 = await enviar(client, admin, p["id"])  # reenvio: vale a data mais recente
    ps = {x["id"]: x for x in (await client.get("/api/pessoas", headers=admin)).json()["pessoas"]}
    ultimo = d2["envio"]["reenvios"][-1]["data"]
    assert ps[p["id"]]["enviado_sindico_em"][:19] == ultimo[:19]
