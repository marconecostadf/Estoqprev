"""Ocorrências e reconhecimento de reincidentes (02/12/2026).

Fotos de teste (domínio público, do scikit-image): astronaut.jpg (um rosto), camera.jpg (outro rosto),
coffee.jpg (sem rosto). A "segunda foto" da mesma pessoa é a astronauta espelhada, menor e mais escura.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np
import pytest

from app import rostos

from .test_cobranca import PNG, base, nova_pessoa  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401

IMG = Path(__file__).parent / "imagens"
ASTRONAUTA = (IMG / "astronaut.jpg").read_bytes()
CAMERA = (IMG / "camera.jpg").read_bytes()
CAFE = (IMG / "coffee.jpg").read_bytes()


def outra_foto_da_astronauta() -> bytes:
    img = cv2.imdecode(np.frombuffer(ASTRONAUTA, "uint8"), cv2.IMREAD_COLOR)
    img = cv2.convertScaleAbs(cv2.resize(cv2.flip(img, 1), None, fx=0.7, fy=0.7), alpha=0.8, beta=20)
    return cv2.imencode(".jpg", img)[1].tobytes()


def video_da_astronauta(tmp_path) -> bytes:
    img = cv2.imdecode(np.frombuffer(ASTRONAUTA, "uint8"), cv2.IMREAD_COLOR)
    caminho = str(tmp_path / "v.mp4")
    w = cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*"mp4v"), 10, (img.shape[1], img.shape[0]))
    for i in range(30):
        w.write(np.roll(img, i, axis=1))
    w.release()
    return Path(caminho).read_bytes()


BRASILIA = ZoneInfo("America/Sao_Paulo")
# só dá para pesquisar dias que já passaram: a ocorrência padrão é de ontem, 15h (Brasília)
AGORA_TXT = lambda: (datetime.now(BRASILIA) - timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0).isoformat()  # noqa: E731


async def pegar_dia(client, h, mercadinho, data_hora):
    """A Nova ocorrência só é aceita de quem pegou o dia no calendário: pega o dia (termina o anterior, se houver)."""
    d = datetime.fromisoformat(data_hora.replace("Z", "+00:00"))
    d = (d if d.tzinfo else d.replace(tzinfo=BRASILIA)).astimezone(BRASILIA).date()
    if d >= datetime.now(BRASILIA).date():
        return
    atual = (await client.get("/api/pesquisa/meu-dia", headers=h)).json()
    if atual and (atual["mercadinho_id"], atual["dia"]) == (mercadinho, d.isoformat()):
        return
    if atual:
        r = await client.post(f"/api/pesquisa/{atual['id']}/terminar", headers=h)
        if r.status_code == 409 and "em andamento" in r.text:  # ocorrência do dia sem concluir: o admin cancela o dia
            r = await client.post(f"/api/pesquisa/{atual['id']}/cancelar", headers=h, json={})
        assert r.status_code == 200, r.text
    r = await client.post("/api/pesquisa/pegar", headers=h, json={"mercadinho_id": mercadinho, "dia": d.isoformat()})
    assert r.status_code == 201, r.text


async def nova_ocorrencia(client, h, *arquivos, mercadinho="P", data_hora=None, esperado=201, pegar=True):
    data_hora = data_hora or AGORA_TXT()
    if pegar:
        await pegar_dia(client, h, mercadinho, data_hora)
    files = [("arquivos", a) for a in arquivos]
    r = await client.post("/api/ocorrencias", headers=h, files=files,
                          data={"mercadinho_id": mercadinho, "data_hora": data_hora, "observacao": "camisa azul"})
    assert r.status_code == esperado, r.text
    return r.json()


def test_escala_de_semelhanca():
    assert rostos.semelhanca(0.363) == 75 and rostos.semelhanca(0.8) == 100 and rostos.semelhanca(-0.2) == 0
    assert rostos.semelhanca(0.1) < 30


async def test_rostos_reais_mesma_pessoa_e_pessoa_diferente():
    assert rostos.disponivel()
    a = await rostos.assinatura_da_foto(ASTRONAUTA)
    b = await rostos.assinatura_da_foto(outra_foto_da_astronauta())
    c = await rostos.assinatura_da_foto(CAMERA)
    assert await rostos.assinatura_da_foto(CAFE) is None
    assert rostos.comparar(a, [b]) >= 90
    assert rostos.comparar(a, [c]) < 75


async def test_fluxo_completo_pessoa_nova_e_depois_reincidente(client, admin, base, db):
    # 1ª ocorrência: ninguém cadastrado, vira "Pessoa #1"
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"), ("cafe.jpg", CAFE, "image/jpeg"))
    o = d["ocorrencia"]
    assert o["numero"] == 1 and o["situacao"] == "aberta" and len(o["midias"]) == 2 and len(o["rostos"]) == 1
    assert d["sugestoes"] == {o["rostos"][0]["id"]: []}
    rosto = await client.get(f"/api/ocorrencias/{o['id']}/rostos/{o['rostos'][0]['id']}", headers=admin)
    assert rosto.status_code == 200 and rosto.headers["content-type"] == "image/jpeg"
    d = (await client.post(f"/api/ocorrencias/{o['id']}/pessoa", headers=admin, json={})).json()
    assert d["pessoa"]["rotulo"] == "Pessoa #1" and d["pessoa"]["tem_foto"] and d["orcamento"]["situacao"] == "aberto"
    oid_orc = d["orcamento"]["id"]
    # passo 3: produtos (mesmo endpoint do orçamento) e concluir
    r = await client.put(f"/api/orcamentos/{oid_orc}/itens", headers=admin, json={"itens": [{"produto_codigo": "2001", "quantidade": 2}]})
    assert r.status_code == 200
    assert (await client.post(f"/api/orcamentos/{oid_orc}/fechar", headers=admin)).status_code == 409  # só pela ocorrência
    d = (await client.post(f"/api/ocorrencias/{o['id']}/concluir", headers=admin)).json()
    assert d["ocorrencia"]["situacao"] == "concluida" and d["ocorrencia"]["total"] == 11.0  # 2 x 5,00 + 10%
    assert d["orcamento"]["situacao"] == "pendente"
    p1 = d["pessoa"]["id"]
    # o orçamento comum da pessoa (tela Pessoas) é outro
    comum = (await client.get(f"/api/pessoas/{p1}/orcamento", headers=admin)).json()
    assert comum["id"] != oid_orc

    # 2ª ocorrência, outra foto da mesma pessoa: sugere a Pessoa #1
    d = await nova_ocorrencia(client, admin, ("b.jpg", outra_foto_da_astronauta(), "image/jpeg"))
    o2 = d["ocorrencia"]
    sug = d["sugestoes"][o2["rostos"][0]["id"]]
    assert [s["rotulo"] for s in sug] == ["Pessoa #1"] and sug[0]["semelhanca"] >= 90
    assert sug[0]["saldo_pendente"] == 11.0 and sug[0]["ocorrencias"] == 1
    d = (await client.post(f"/api/ocorrencias/{o2['id']}/pessoa", headers=admin, json={"pessoa_id": p1, "rosto_id": o2["rostos"][0]["id"]})).json()
    assert d["pessoa"]["id"] == p1 and d["ocorrencia"]["semelhanca_confirmada"] >= 90
    assert await db.rostos.count_documents({"pessoa_id": p1}) == 2  # a assinatura nova melhora as próximas

    # nomear depois: o histórico vai junto
    await client.put(f"/api/pessoas/{p1}", headers=admin, json={"nome": "Carlos"})
    det = (await client.get(f"/api/pessoas/{p1}", headers=admin)).json()
    assert det["pessoa"]["rotulo"] == "Carlos" and len(det["ocorrencias"]) == 1
    assert det["ocorrencias"][0]["valor"] == 11.0  # 14/12: valor da ocorrência ao lado da data
    card = next(x for x in (await client.get("/api/pessoas", headers=admin)).json()["pessoas"] if x["id"] == p1)
    assert card["eventos"] == 1 and card["valor_eventos"] == 11.0  # 19/12: só a concluída conta no card
    assert (await db.ocorrencias.find_one({"_id": o["id"]}))["pessoa_rotulo"] == "Carlos"
    assert await db.auditoria.find_one({"acao": "ocorrencia_pessoa_confirmada"})


async def test_pessoa_diferente_nao_e_sugerida_e_nao_e_recusa(client, admin, base):
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={})
    d = await nova_ocorrencia(client, admin, ("c.jpg", CAMERA, "image/jpeg"))
    assert list(d["sugestoes"].values()) == [[]]  # rosto diferente: nenhuma sugestão
    assert len(d["pessoas_do_mercadinho"]) == 1  # mas dá para escolher na lista, a olho
    rid = d["ocorrencia"]["rostos"][0]["id"]
    assert d["pessoas_do_mercadinho"][0]["semelhancas"][rid] < 75  # 14/12: % ao lado da foto salva, mesmo abaixo do mínimo
    # "Não é": some das sugestões e da lista desta ocorrência
    d = await nova_ocorrencia(client, admin, ("b.jpg", outra_foto_da_astronauta(), "image/jpeg"))
    oid = d["ocorrencia"]["id"]
    pid = list(d["sugestoes"].values())[0][0]["id"]
    rid = d["ocorrencia"]["rostos"][0]["id"]
    na_lista = next(p for p in d["pessoas_do_mercadinho"] if p["id"] == pid)
    assert na_lista["semelhancas"][rid] == list(d["sugestoes"].values())[0][0]["semelhanca"]  # mesmo % da sugestão
    d = (await client.post(f"/api/ocorrencias/{oid}/recusar", headers=admin, json={"pessoa_id": pid})).json()
    assert list(d["sugestoes"].values()) == [[]] and all(p["id"] != pid for p in d["pessoas_do_mercadinho"])


async def test_so_compara_com_o_mesmo_mercadinho(client, admin, base):
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={})
    pid = (await client.get(f"/api/ocorrencias/{d['ocorrencia']['id']}", headers=admin)).json()["pessoa"]["id"]
    d = await nova_ocorrencia(client, admin, ("b.jpg", outra_foto_da_astronauta(), "image/jpeg"), mercadinho="A")
    assert list(d["sugestoes"].values()) == [[]] and d["pessoas_do_mercadinho"] == []
    r = await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={"pessoa_id": pid})
    assert r.status_code == 422


async def test_semelhanca_minima_dos_parametros(client, admin, base, monkeypatch):
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={})
    assert (await client.put("/api/parametros", headers=admin, json={"semelhanca_minima": 40})).status_code == 422
    assert (await client.put("/api/parametros", headers=admin, json={"semelhanca_minima": 99})).status_code == 200
    monkeypatch.setattr(rostos, "comparar", lambda v, outros: 98)
    d = await nova_ocorrencia(client, admin, ("b.jpg", outra_foto_da_astronauta(), "image/jpeg"))
    assert list(d["sugestoes"].values()) == [[]]  # 98% < 99%


async def test_video_vira_rosto(client, admin, base, tmp_path):
    d = await nova_ocorrencia(client, admin, ("momento.mp4", video_da_astronauta(tmp_path), "video/mp4"))
    o = d["ocorrencia"]
    assert o["midias"][0]["tipo"] == "video" and len(o["rostos"]) == 1 and o["rostos"][0]["vezes"] > 3
    v = await client.get(f"/api/ocorrencias/{o['id']}/midias/{o['midias'][0]['id']}", headers=admin)
    assert v.status_code == 200 and v.headers["content-type"] == "video/mp4"


async def test_sem_rosto_ainda_da_para_escolher(client, admin, base):
    p = await nova_pessoa(client, admin, nome="Fulano")
    d = await nova_ocorrencia(client, admin, ("cafe.jpg", CAFE, "image/jpeg"))
    assert d["ocorrencia"]["rostos"] == [] and d["sugestoes"] == {}
    assert [x["rotulo"] for x in d["pessoas_do_mercadinho"]] == ["Fulano"]
    d = (await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={"pessoa_id": p["id"]})).json()
    assert d["pessoa"]["rotulo"] == "Fulano"


async def test_validacoes(client, admin, base):
    await nova_ocorrencia(client, admin, ("x.txt", b"oi", "text/plain"), esperado=422)
    futuro = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"), data_hora=futuro, esperado=422)
    await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"), mercadinho="XX", esperado=422, pegar=False)
    await nova_ocorrencia(client, admin, *[(f"{i}.jpg", CAFE, "image/jpeg") for i in range(11)], esperado=422)
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"), data_hora="2026-12-01T14:20")
    assert d["ocorrencia"]["data_hora"].startswith("2026-12-01T17:20")  # hora de Brasília
    oid = d["ocorrencia"]["id"]
    assert (await client.post(f"/api/ocorrencias/{oid}/concluir", headers=admin)).status_code == 422  # sem pessoa
    await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=admin, json={})
    assert (await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=admin, json={})).status_code == 409
    r = await client.post(f"/api/ocorrencias/{oid}/concluir", headers=admin)
    assert r.status_code == 422 and "produto" in r.json()["detail"]


async def test_voltar_e_descartar_apagam_o_que_foi_criado(client, admin, base, db):
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    oid = d["ocorrencia"]["id"]
    d = (await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=admin, json={})).json()
    pid = d["pessoa"]["id"]
    d = (await client.post(f"/api/ocorrencias/{oid}/voltar", headers=admin)).json()
    assert d["pessoa"] is None and d["orcamento"] is None
    assert not await db.pessoas.find_one({"_id": pid}) and not await db.rostos.find_one({"ocorrencia_id": oid})
    assert not await db.orcamentos.find_one({"ocorrencia_id": oid})
    await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=admin, json={})
    assert (await client.delete(f"/api/ocorrencias/{oid}", headers=admin)).status_code == 200
    assert await db.ocorrencias.count_documents({}) == 0 and await db.pessoas.count_documents({}) == 0
    assert await db["midias.files"].count_documents({}) == 0


async def test_nao_identificado_perde_fotos_e_assinatura_em_180_dias(client, admin, base, db):
    from app.routers.pessoas import apagar_nao_identificados
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    oid = d["ocorrencia"]["id"]
    d = (await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=admin, json={})).json()
    await client.put(f"/api/orcamentos/{d['orcamento']['id']}/itens", headers=admin, json={"itens": [{"produto_codigo": "2001", "quantidade": 1}]})
    await client.post(f"/api/ocorrencias/{oid}/concluir", headers=admin)
    sem_nome = d["pessoa"]["id"]
    d = await nova_ocorrencia(client, admin, ("c.jpg", CAMERA, "image/jpeg"))
    d = (await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={})).json()
    com_nome = d["pessoa"]["id"]
    await client.put(f"/api/pessoas/{com_nome}", headers=admin, json={"nome": "Maria"})
    agora = datetime.now(timezone.utc)
    assert await apagar_nao_identificados(agora + timedelta(days=179)) == 0
    assert await apagar_nao_identificados(agora + timedelta(days=181)) == 1
    p = await db.pessoas.find_one({"_id": sem_nome})
    assert p["foto_id"] is None and await db.rostos.count_documents({"pessoa_id": sem_nome}) == 0
    assert await db["midias.files"].count_documents({"metadata.ocorrencia_id": oid}) == 0
    o = await db.ocorrencias.find_one({"_id": oid})
    assert o["midias_apagadas_em"] and o["total"] == 5.5  # valores ficam
    assert await db.rostos.count_documents({"pessoa_id": com_nome}) == 1
    assert await apagar_nao_identificados(agora + timedelta(days=400)) == 0  # não repete


async def test_cadastro_pela_tela_de_pessoas_tambem_reconhece(client, admin, base):
    r = await client.post("/api/pessoas", headers=admin, data={"mercadinho_id": "P"}, files={"foto": ("a.jpg", ASTRONAUTA, "image/jpeg")})
    p = r.json()
    assert p["numero"] == 1 and p["rotulo"] == "Pessoa #1"
    r = await client.post("/api/pessoas/comparar", headers=admin, data={"mercadinho_id": "P"},
                          files={"foto": ("b.jpg", outra_foto_da_astronauta(), "image/jpeg")})
    c = r.json()
    assert c["automatico"] and c["rosto_encontrado"] and c["semelhanca_minima"] == 75 and c["candidatos"][0]["semelhanca"] >= 90
    assert (await client.get("/api/pessoas?busca=%231", headers=admin)).json()["pessoas"][0]["id"] == p["id"]


async def test_pessoa_antiga_sem_assinatura_ganha_uma(client, admin, base, db):
    from app.routers.pessoas import numerar_pessoas_antigas
    r = await client.post("/api/pessoas", headers=admin, data={"mercadinho_id": "P"}, files={"foto": ("a.jpg", ASTRONAUTA, "image/jpeg")})
    pid = r.json()["id"]
    await db.rostos.delete_many({})
    await db.pessoas.update_one({"_id": pid}, {"$unset": {"numero": 1, "assinatura_verificada": 1}})
    await numerar_pessoas_antigas()
    assert (await db.pessoas.find_one({"_id": pid}))["numero"] == 1
    d = await nova_ocorrencia(client, admin, ("b.jpg", outra_foto_da_astronauta(), "image/jpeg"))
    assert list(d["sugestoes"].values())[0][0]["id"] == pid


async def test_permissao(client, admin, base, criar_funcionario, db):
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/ocorrencias", headers=h)).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    d = await nova_ocorrencia(client, h, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    d = (await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=h, json={})).json()
    oid = d["orcamento"]["id"]
    assert (await client.get(f"/api/orcamentos/{oid}/produtos", headers=h)).status_code == 200
    assert (await client.put(f"/api/orcamentos/{oid}/itens", headers=h, json={"itens": [{"produto_codigo": "2001", "quantidade": 1}]})).status_code == 200
    assert (await client.post("/api/pessoas", headers=h, data={"mercadinho_id": "P"}, files={"foto": ("c.png", PNG, "image/png")})).status_code == 403
    assert "cameras" not in (await client.get("/api/dashboard", headers=h)).json()  # cartão Câmeras saiu do Início (03/12)


async def test_trocar_data_e_hora(client, admin, base, db, criar_funcionario):
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"), data_hora="2026-12-01T14:20")
    oid = d["ocorrencia"]["id"]
    url = f"/api/ocorrencias/{oid}/data-hora"
    # em andamento: troca e guarda quem, quando, de e para
    r = await client.put(url, headers=admin, json={"data_hora": "2026-11-30T09:05"})
    assert r.status_code == 200, r.text
    o = r.json()["ocorrencia"]
    assert o["data_hora"].startswith("2026-11-30T12:05")  # hora de Brasília
    assert len(o["trocas_data_hora"]) == 1
    t = o["trocas_data_hora"][0]
    assert t["de"].startswith("2026-12-01T17:20") and t["para"].startswith("2026-11-30T12:05") and t["por_nome"]
    # validações: futuro, vazio, a mesma data, ocorrência que não existe
    futuro = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert (await client.put(url, headers=admin, json={"data_hora": futuro})).status_code == 422
    assert (await client.put(url, headers=admin, json={"data_hora": "ontem"})).status_code == 422
    assert (await client.put(url, headers=admin, json={"data_hora": "2026-11-30T09:05"})).status_code == 422
    assert (await client.put("/api/ocorrencias/nao-existe/data-hora", headers=admin,
                             json={"data_hora": "2026-11-30T09:05"})).status_code == 404
    # concluída: também troca, e a lista passa a ordenar pela data nova
    await client.post(f"/api/ocorrencias/{oid}/pessoa", headers=admin, json={})
    orc = (await client.get(f"/api/ocorrencias/{oid}", headers=admin)).json()["orcamento"]["id"]
    await client.put(f"/api/orcamentos/{orc}/itens", headers=admin, json={"itens": [{"produto_codigo": "2001", "quantidade": 1}]})
    assert (await client.post(f"/api/ocorrencias/{oid}/concluir", headers=admin)).status_code == 200
    r = await client.put(url, headers=admin, json={"data_hora": "2026-11-29T22:00"})
    assert r.status_code == 200 and len(r.json()["ocorrencia"]["trocas_data_hora"]) == 2
    assert r.json()["ocorrencia"]["situacao"] == "concluida"
    log = await db.auditoria.count_documents({"acao": "ocorrencia_data_trocada", "entidade_id": oid})
    assert log == 2
    # permissão: sem "ocorrencias" não troca; com ela troca
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.put(url, headers=h, json={"data_hora": "2026-11-29T21:00"})).status_code == 403
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["ocorrencias"]}})
    assert (await client.put(url, headers=h, json={"data_hora": "2026-11-29T21:00"})).status_code == 200


async def test_mais_no_produto_ja_lancado_nao_pesquisa_de_novo(client, admin, base, db, monkeypatch):
    """14/12/2026: o + de um produto que já está no orçamento não pesquisa o produto de novo (deixava o botão lento)."""
    from app.routers import pessoas as rp
    d = await nova_ocorrencia(client, admin, ("a.jpg", ASTRONAUTA, "image/jpeg"))
    d = (await client.post(f"/api/ocorrencias/{d['ocorrencia']['id']}/pessoa", headers=admin, json={})).json()
    orc = d["orcamento"]["id"]
    pesquisas = []
    original = rp.preco_venda

    async def contar(mid, cod):
        pesquisas.append(cod)
        return await original(mid, cod)
    monkeypatch.setattr(rp, "preco_venda", contar)
    r = await client.put(f"/api/orcamentos/{orc}/itens", headers=admin, json={"itens": [{"produto_codigo": "2001", "quantidade": 1}]})
    assert r.status_code == 200 and pesquisas == ["2001"]
    for q in (2, 3, 4):
        r = await client.put(f"/api/orcamentos/{orc}/itens", headers=admin, json={"itens": [{"produto_codigo": "2001", "quantidade": q}]})
        assert r.status_code == 200
    assert pesquisas == ["2001"]  # o + não pesquisou de novo
    o = r.json()
    assert o["itens"][0]["quantidade"] == 4 and o["itens"][0]["produto_nome"] and o["total"] == 22.0  # 4 x 5,00 + 10%
