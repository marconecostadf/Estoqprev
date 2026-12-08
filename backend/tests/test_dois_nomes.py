"""08/12/2026 — só os dois primeiros nomes dos operadores em toda a aplicação; trocar a foto em Alterar orçamento."""
from app.tempo_real import canais
from app.util import dois_nomes, encurtar_nomes

from .test_cobranca import PNG, base, nova_pessoa  # noqa: F401
from .test_compras import WsFalso, lista, preparar
from .test_lista_compra import cenario  # noqa: F401


def test_dois_nomes():
    assert dois_nomes("Maria Aparecida Souza Lima") == "Maria Aparecida"
    assert dois_nomes("João da Silva Santos") == "João da Silva"
    assert dois_nomes("Ana dos Santos") == "Ana dos Santos"
    assert dois_nomes("Carlos  Souza") == "Carlos Souza"
    assert dois_nomes("Pedro") == "Pedro"
    assert dois_nomes(None) is None


def test_encurta_so_campos_de_operador():
    resp = {"comprado_por_nome": "Ana Maria Souza", "operador_nome": "Bia Lima Rocha", "pessoa_nome": "Carlos Alberto Silva",
            "responsavel_nome": "Dona Maria José", "produto_nome": "Pipoca Doce Grande", "sindico_nome": "Zé Carlos Neto",
            "alteracoes": [{"por_nome": "Rui Barbosa Filho"}], "nome": "Nome Completo Qualquer"}
    out = encurtar_nomes(resp)
    assert out["comprado_por_nome"] == "Ana Maria" and out["operador_nome"] == "Bia Lima"
    assert out["alteracoes"][0]["por_nome"] == "Rui Barbosa"
    for k in ("pessoa_nome", "responsavel_nome", "produto_nome", "sindico_nome", "nome"):
        assert out[k] == resp[k]


async def test_compras_mostram_dois_nomes_e_cadastro_guarda_completo(client, admin, cenario, criar_funcionario, db):  # noqa: F811
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["compras"]})
    func, ana = await criar_funcionario("operador_mercadinho", login="ana.teste", nome="Ana Maria Souza Teste")
    _, bia = await criar_funcionario("operador_mercadinho", login="bia.teste", nome="Bia Teste")
    item = await preparar(client, admin, cenario)
    ws = WsFalso()
    await canais.entrar("compras", ws)
    try:
        assert (await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=ana)).status_code == 200
    finally:
        canais.sair("compras", ws)
    assert (await lista(client, bia))[0]["indo_buscar_por_nome"] == "Ana Maria"
    r = await client.post(f"/api/compras/itens/{item['id']}/avancar", headers=bia)
    assert r.status_code == 409 and r.json()["detail"] == "Outro operador (Ana Maria) está indo buscar este produto."
    assert "Ana Maria Souza" not in str(ws.recebidas)
    # o nome completo continua guardado e aparece no cadastro de funcionários
    assert (await db.itens_compra.find_one({"_id": item["id"]}))["indo_buscar_por_nome"] == "Ana Maria Souza Teste"
    funcs = (await client.get("/api/funcionarios", headers=admin)).json()
    assert any(f["nome"] == "Ana Maria Souza Teste" for f in funcs)


async def test_foto_trocada_por_quem_tem_ocorrencias(client, admin, base, criar_funcionario):  # noqa: F811
    p = await nova_pessoa(client, admin)
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["ocorrencias"]})
    _, op = await criar_funcionario("operador_mercadinho")
    nova = b"\x89PNG\r\n\x1a\n" + b"1" * 120
    r = await client.put(f"/api/pessoas/{p['id']}/midia/foto", headers=op, files={"arquivo": ("nova.png", nova, "image/png")})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/pessoas/{p['id']}/midia/foto", headers=op)).content == nova
    r = await client.put(f"/api/pessoas/{p['id']}/midia/video", headers=op, files={"arquivo": ("v.mp4", b"v" * 50, "video/mp4")})
    assert r.status_code == 403  # vídeo continua só com a permissão Pessoas
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["compras"]})
    r = await client.put(f"/api/pessoas/{p['id']}/midia/foto", headers=op, files={"arquivo": ("nova.png", nova, "image/png")})
    assert r.status_code == 403
