"""Juntar duas pessoas (16/12/2026): a mesma pessoa cadastrada duas vezes, com fotos diferentes, vira uma só."""
from datetime import datetime, timedelta, timezone

from app.routers import pessoas as rotas

from .test_cobranca import base, nova_pessoa, orcamento_fechado  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401


async def test_juntar_leva_tudo_para_a_que_fica(client, admin, base, db):
    fica = await nova_pessoa(client, admin, nome="TESTE Ana")
    sai = await nova_pessoa(client, admin, telefone="(61) 98888-1111", apartamento="302")
    outra = await nova_pessoa(client, admin)
    orc = await orcamento_fechado(client, admin, sai["id"], [{"produto_codigo": "2001", "quantidade": 2}])
    await db.ocorrencias.insert_one({"_id": "oc1", "numero": 5, "pessoa_id": sai["id"], "pessoa_rotulo": sai["rotulo"],
                                     "mercadinho_id": "P", "data_hora": datetime.now(timezone.utc), "situacao": "concluida",
                                     "is_test": True})
    await db.ocorrencias.insert_one({"_id": "oc2", "numero": 6, "pessoa_id": None, "recusadas": [sai["id"]],
                                     "mercadinho_id": "P", "situacao": "aberta", "is_test": True})
    await db.rostos.insert_one({"_id": "r1", "pessoa_id": sai["id"], "mercadinho_id": "P", "vetor": [0.1], "is_test": True})
    r = await client.post(f"/api/pessoas/{sai['id']}/envios-sindico", headers=admin, json={"canal": "whatsapp_pc"})
    assert r.status_code == 201

    cand = (await client.get(f"/api/pessoas/{fica['id']}/juntar-candidatas", headers=admin)).json()
    assert {c["id"] for c in cand} == {sai["id"], outra["id"]}
    cand = (await client.get(f"/api/pessoas/{fica['id']}/juntar-candidatas", headers=admin,
                             params={"busca": f"#{sai['numero']}"})).json()
    assert [c["id"] for c in cand] == [sai["id"]] and cand[0]["saldo_pendente"] == orc["total"]

    r = await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": fica["id"], "sai_id": sai["id"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["movidos"]["ocorrencias"] == 1 and d["movidos"]["orcamentos"] == 1 and d["movidos"]["assinaturas"] == 1
    assert d["movidos"]["envios_sindico"] == 1
    p = d["pessoa"]
    # dados da que fica; o que estava vazio veio da outra
    assert p["nome"] == "TESTE Ana" and p["telefone"] == "5561988881111" and p["apartamento"] == "302"
    assert p["numero"] == fica["numero"] and p["tem_foto"] and len(p["outras_fotos"]) == 1
    assert p["outras_fotos"][0]["de"] == sai["rotulo"]
    r = await client.get(f"/api/pessoas/{fica['id']}/outras-fotos/{p['outras_fotos'][0]['id']}", headers=admin)
    assert r.status_code == 200 and r.content
    assert (await client.get(f"/api/pessoas/{fica['id']}/outras-fotos/x", headers=admin)).status_code == 404
    # a que saiu não existe mais e tudo dela é da que fica, com o nome dela
    assert await db.pessoas.find_one({"_id": sai["id"]}) is None
    assert (await db.ocorrencias.find_one({"_id": "oc1"}))["pessoa_id"] == fica["id"]
    assert (await db.ocorrencias.find_one({"_id": "oc1"}))["pessoa_rotulo"] == "TESTE Ana"
    assert (await db.ocorrencias.find_one({"_id": "oc2"}))["recusadas"] == [fica["id"]]
    o = await db.orcamentos.find_one({"_id": orc["id"]})
    assert o["pessoa_id"] == fica["id"] and o["pessoa_nome"] == "TESTE Ana"
    assert (await db.rostos.find_one({"_id": "r1"}))["pessoa_id"] == fica["id"]
    e = await db.envios_sindico.find_one({})
    assert e["pessoa_id"] == fica["id"] and e["pessoa_rotulo"] == "TESTE Ana"
    det = (await client.get(f"/api/pessoas/{fica['id']}", headers=admin)).json()
    assert len(det["ocorrencias"]) == 1 and len(det["orcamentos"]) >= 1
    lista = (await client.get("/api/pessoas", headers=admin)).json()["pessoas"]
    um = next(x for x in lista if x["id"] == fica["id"])
    assert um["saldo_pendente"] == orc["total"] and all(x["id"] != sai["id"] for x in lista)
    a = await db.auditoria.find_one({"acao": "pessoas_juntadas"})
    assert a and a["detalhes"]["saiu"] == sai["rotulo"]


async def test_juntar_regras(client, admin, base, db):
    a = await nova_pessoa(client, admin)
    b = await nova_pessoa(client, admin)
    r = await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": a["id"], "sai_id": a["id"]})
    assert r.status_code == 422
    await db.pessoas.update_one({"_id": b["id"]}, {"$set": {"mercadinho_id": "OUTRO"}})
    r = await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": a["id"], "sai_id": b["id"]})
    assert r.status_code == 422 and "mesmo mercadinho" in r.json()["detail"]
    r = await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": a["id"], "sai_id": "nao-existe"})
    assert r.status_code == 404


async def test_prazo_apaga_tambem_as_outras_fotos(client, admin, base, db):
    a = await nova_pessoa(client, admin)
    b = await nova_pessoa(client, admin)
    p = (await client.post("/api/pessoas/juntar", headers=admin, json={"fica_id": a["id"], "sai_id": b["id"]})).json()["pessoa"]
    foto_outra = p["outras_fotos"][0]["id"]
    assert await db["midias.files"].count_documents({}) >= 2
    await rotas.apagar_nao_identificados(datetime.now(timezone.utc) + timedelta(days=400))
    doc = await db.pessoas.find_one({"_id": a["id"]})
    assert doc["foto_id"] is None and doc["outras_fotos"] == []
    from bson import ObjectId
    assert await db["midias.files"].count_documents({"_id": ObjectId(foto_outra)}) == 0
