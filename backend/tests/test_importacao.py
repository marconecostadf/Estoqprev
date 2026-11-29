import io
import json
from datetime import datetime

import openpyxl
import pytest

CAB = ["Cód", "Descrição", "EAN", "Custo", "Preço", "Saldo", "Mínimo", "Validade", "Fornecedor", "NCM", "Grupo"]
MAPA_MERC = {"codigo": "Cód", "nome": "Descrição", "codigo_barras": "EAN", "preco_compra": "Custo",
             "preco_venda": "Preço", "estoque_local": "Saldo", "estoque_minimo": "Mínimo", "validade": "Validade"}
MAPA_PROD = {"codigo": "Cód", "nome": "Descrição", "codigo_barras": "EAN", "preco_venda": "Preço", "preco_compra": "Custo"}


def xlsx(linhas, cabecalho=CAB, titulo=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    if titulo:
        ws.append([titulo])
    ws.append(cabecalho)
    for l in linhas:
        ws.append(l)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def linha(cod, nome, saldo=5, minimo=10, venda=15.99, custo=9.0, validade=datetime(2027, 1, 31), ean="789000"):
    return [cod, nome, f"{ean}{cod}", custo, venda, saldo, minimo, validade, "Fornecedor X", "1234", "Bebidas"]


async def enviar(client, headers, passo, conteudo, tipo="mercadinho", mapa=MAPA_MERC, mercadinho_id=None,
                 nome="lista.xlsx", linha_cabecalho=1):
    dados = {"tipo": tipo, "mapeamento": json.dumps(mapa), "linha_cabecalho": str(linha_cabecalho)}
    if mercadinho_id:
        dados["mercadinho_id"] = mercadinho_id
    return await client.post(f"/api/importacao/{passo}", headers=headers, data=dados,
                             files={"arquivo": (nome, conteudo, "application/octet-stream")})


@pytest.fixture
async def merc(client, admin):
    r = await client.post("/api/mercadinhos", headers=admin, json={"nome": "Mercadinho Teste A"})
    return r.json()["id"]


async def importar(client, admin, merc, linhas, **kw):
    r = await enviar(client, admin, "confirmar", xlsx(linhas), mercadinho_id=merc, **kw)
    assert r.status_code == 200, r.text
    return r.json()


async def test_colunas_lista_cabecalho_e_amostra(client, admin):
    r = await client.post("/api/importacao/colunas", headers=admin, data={"tipo": "mercadinho"},
                          files={"arquivo": ("a.xlsx", xlsx([linha("1", "Coca")]), "x")})
    assert r.status_code == 200
    c = r.json()
    assert c["colunas"] == CAB
    assert c["amostra"][0][:2] == ["1", "Coca"]
    assert c["mapeamento_salvo"] == {}


async def test_colunas_extras_sao_ignoradas(client, admin, merc, db):
    await importar(client, admin, merc, [linha("1", "Coca"), linha("2", "Pipoca")])
    e = await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "1"})
    assert e["nome"] == "Coca" and e["estoque_local"] == 5 and e["estoque_minimo"] == 10
    assert e["preco_venda"] == 15.99 and e["preco_compra"] == 9.0 and e["validade"] == "2027-01-31"
    assert e["codigo_barras"] == "7890001"
    assert "Fornecedor" not in json.dumps(e, default=str) and "NCM" not in e and "Grupo" not in e


async def test_previa_mostra_resumo_sem_gravar(client, admin, merc, db):
    r = await enviar(client, admin, "previa", xlsx([linha("1", "Coca"), linha("2", "Pipoca")]), mercadinho_id=merc)
    assert r.status_code == 200
    assert r.json()["resumo"] == {"atualizados": 0, "novos": 2, "inativados": 0, "reativados": 0, "novos_no_cadastro": 2}
    assert await db.estoque_mercadinho.count_documents({}) == 0
    assert await db.produtos.count_documents({}) == 0


async def test_tres_regras_da_lista_do_mercadinho(client, admin, merc, db):
    # 1ª importação: 1, 2 e 3
    await importar(client, admin, merc, [linha("1", "Coca"), linha("2", "Pipoca"), linha("3", "Água")])
    # 2ª: 1 continua (muda quantidade e preço), 2 some, 4 é novo
    novo = [linha("1", "Coca", saldo=2, minimo=12, venda=16.49, custo=9.5), linha("3", "Água"), linha("4", "Suco")]
    r = await enviar(client, admin, "previa", xlsx(novo), mercadinho_id=merc)
    assert r.json()["resumo"] == {"atualizados": 2, "novos": 1, "inativados": 1, "reativados": 0, "novos_no_cadastro": 1}
    res = await importar(client, admin, merc, novo)
    assert res["resumo"]["inativados"] == 1

    # regra 1: atualiza quantidades e preços
    e1 = await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "1"})
    assert (e1["estoque_local"], e1["estoque_minimo"], e1["preco_venda"], e1["preco_compra"]) == (2, 12, 16.49, 9.5)
    # regra 2: novo no mercadinho e no cadastro geral
    assert await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "4", "ativo": True})
    assert await db.produtos.find_one({"codigo": "4", "nome": "Suco"})
    # regra 3: inativado só no mercadinho, sem apagar
    e2 = await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "2"})
    assert e2 is not None and e2["ativo"] is False
    assert await db.produtos.find_one({"codigo": "2"}), "o cadastro geral não pode ser apagado"


async def test_inativar_nao_afeta_outro_mercadinho(client, admin, merc, db):
    outro = (await client.post("/api/mercadinhos", headers=admin, json={"nome": "Mercadinho Teste B"})).json()["id"]
    await importar(client, admin, merc, [linha("1", "Coca"), linha("2", "Pipoca")])
    await importar(client, admin, outro, [linha("1", "Coca"), linha("2", "Pipoca")])
    await importar(client, admin, merc, [linha("1", "Coca")])
    assert (await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "2"}))["ativo"] is False
    assert (await db.estoque_mercadinho.find_one({"mercadinho_id": outro, "produto_codigo": "2"}))["ativo"] is True


async def test_produto_que_volta_e_reativado(client, admin, merc, db):
    await importar(client, admin, merc, [linha("1", "Coca"), linha("2", "Pipoca")])
    await importar(client, admin, merc, [linha("1", "Coca")])
    r = await enviar(client, admin, "previa", xlsx([linha("1", "Coca"), linha("2", "Pipoca", saldo=7)]), mercadinho_id=merc)
    assert r.json()["resumo"]["reativados"] == 1 and r.json()["resumo"]["atualizados"] == 2
    await importar(client, admin, merc, [linha("1", "Coca"), linha("2", "Pipoca", saldo=7)])
    e2 = await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "2"})
    assert e2["ativo"] is True and e2["estoque_local"] == 7
    assert await db.estoque_mercadinho.count_documents({"mercadinho_id": merc, "produto_codigo": "2"}) == 1


async def test_grava_data_e_hora_da_importacao_por_mercadinho(client, admin, merc, db):
    res = await importar(client, admin, merc, [linha("1", "Coca")])
    imp = await db.importacoes.find_one({"_id": res["id"]})
    assert imp["mercadinho_id"] == merc and imp["data"] and imp["funcionario_nome"] == "Admin Teste"
    assert imp["is_test"] is True
    m = await db.mercadinhos.find_one({"_id": merc})
    assert m["ultima_importacao_em"] == imp["data"]
    h = (await client.get("/api/importacao/historico", headers=admin, params={"mercadinho_id": merc})).json()
    assert len(h) == 1 and h[0]["resumo"]["novos"] == 1
    assert await db.auditoria.find_one({"acao": "importacao_confirmada"})


async def test_mapeamento_fica_salvo_para_o_proximo_upload(client, admin, merc):
    await importar(client, admin, merc, [linha("1", "Coca")])
    r = await client.post("/api/importacao/colunas", headers=admin, data={"tipo": "mercadinho"},
                          files={"arquivo": ("a.xlsx", xlsx([linha("1", "Coca")]), "x")})
    assert r.json()["mapeamento_salvo"] == MAPA_MERC
    r = await client.post("/api/importacao/colunas", headers=admin, data={"tipo": "produtos"},
                          files={"arquivo": ("a.xlsx", xlsx([linha("1", "Coca")]), "x")})
    assert r.json()["mapeamento_salvo"] == {}, "cada tipo de planilha tem o seu mapeamento"


async def test_cabecalho_em_outra_linha(client, admin, merc, db):
    conteudo = xlsx([linha("1", "Coca")], titulo="Relatório de estoque")
    r = await enviar(client, admin, "confirmar", conteudo, mercadinho_id=merc, linha_cabecalho=2)
    assert r.status_code == 200, r.text
    assert await db.estoque_mercadinho.count_documents({}) == 1


async def test_coluna_faltando_mostra_mensagem_clara(client, admin, merc, db):
    sem_minimo = [c for c in CAB if c != "Mínimo"]
    conteudo = xlsx([["1", "Coca", "789", 9, 15.99, 5, None, "x", "y", "z"]], cabecalho=sem_minimo)
    r = await enviar(client, admin, "previa", conteudo, mercadinho_id=merc)
    assert r.json()["ok"] is False
    assert r.json()["erros"] == ['Coluna faltando: "Mínimo" (usada para "Estoque mínimo") não existe neste arquivo.']
    r = await enviar(client, admin, "confirmar", conteudo, mercadinho_id=merc)
    assert r.status_code == 422
    assert r.json()["detail"]["mensagem"] == "A planilha tem erros. Nada foi importado."
    assert await db.estoque_mercadinho.count_documents({}) == 0


async def test_campo_obrigatorio_sem_coluna(client, admin, merc):
    mapa = {k: v for k, v in MAPA_MERC.items() if k != "preco_venda"}
    r = await enviar(client, admin, "previa", xlsx([linha("1", "Coca")]), mercadinho_id=merc, mapa=mapa)
    assert 'O campo "Preço de venda" é obrigatório: escolha a coluna correspondente.' in r.json()["erros"]


async def test_valor_invalido_mostra_linha_e_coluna_e_nao_grava_nada(client, admin, merc, db):
    linhas = [linha("1", "Coca"), linha("2", "Pipoca", venda="abc"), linha("3", "Água", saldo="muito"),
              linha("4", "Suco", validade="31/02/2027"), linha("5", "", saldo=1)]
    r = await enviar(client, admin, "previa", xlsx(linhas), mercadinho_id=merc)
    erros = r.json()["erros"]
    assert 'Linha 3: valor inválido em "Preço" (Preço de venda): "abc".' in erros
    assert 'Linha 4: valor inválido em "Saldo" (Estoque local): "muito".' in erros
    assert 'Linha 5: valor inválido em "Validade" (Data de validade): "31/02/2027".' in erros
    assert 'Linha 6: "Descrição" (Nome) está vazio.' in erros
    r = await enviar(client, admin, "confirmar", xlsx(linhas), mercadinho_id=merc)
    assert r.status_code == 422
    assert await db.estoque_mercadinho.count_documents({}) == 0 and await db.produtos.count_documents({}) == 0


async def test_codigo_repetido_no_arquivo(client, admin, merc):
    r = await enviar(client, admin, "previa", xlsx([linha("1", "Coca"), linha("1", "Coca 2")]), mercadinho_id=merc)
    assert "Linha 3: código 1 repetido (já aparece na linha 2)." in r.json()["erros"]


async def test_valores_em_formato_brasileiro_e_codigo_numerico(client, admin, merc, db):
    await importar(client, admin, merc, [[123.0, "Coca", 7891234567895, "R$ 9,50", "1.015,99", "3", 10, "15/03/2027", "", "", ""]])
    e = await db.estoque_mercadinho.find_one({"produto_codigo": "123"})
    assert e["preco_compra"] == 9.5 and e["preco_venda"] == 1015.99 and e["estoque_local"] == 3
    assert e["codigo_barras"] == "7891234567895" and e["validade"] == "2027-03-15"


async def test_sem_mercadinho_e_arquivo_invalido(client, admin, merc):
    r = await enviar(client, admin, "previa", xlsx([linha("1", "Coca")]))
    assert r.status_code == 422 and r.json()["detail"] == "Escolha o mercadinho desta planilha."
    r = await enviar(client, admin, "previa", b"isto nao e excel", mercadinho_id=merc)
    assert r.status_code == 422 and "Não foi possível ler o arquivo" in r.json()["detail"]
    r = await enviar(client, admin, "previa", b"a;b;c", mercadinho_id=merc, nome="lista.csv")
    assert r.status_code == 422 and "Formato não aceito" in r.json()["detail"]


async def test_importacao_do_cadastro_de_produtos(client, admin, db):
    linhas = [linha("1", "Coca", custo=None), linha("2", "Pipoca")]
    r = await enviar(client, admin, "previa", xlsx(linhas), tipo="produtos", mapa=MAPA_PROD)
    assert r.json()["resumo"]["novos"] == 2
    r = await enviar(client, admin, "confirmar", xlsx(linhas), tipo="produtos", mapa=MAPA_PROD)
    assert r.status_code == 200, r.text
    p1 = await db.produtos.find_one({"codigo": "1"})
    assert p1["nome"] == "Coca" and p1["preco_venda"] == 15.99 and p1["preco_compra"] is None
    assert p1["codigo_barras"] == "7890001" and p1["is_test"] is True
    assert await db.estoque_mercadinho.count_documents({}) == 0, "cadastro de produtos não mexe nos mercadinhos"
    # reimportação: atualiza o existente e acrescenta o novo, nada é apagado
    r = await enviar(client, admin, "confirmar", xlsx([linha("1", "Coca Cola", venda=16.0), linha("3", "Água")]),
                     tipo="produtos", mapa=MAPA_PROD)
    assert r.json()["resumo"]["atualizados"] == 1 and r.json()["resumo"]["novos"] == 1
    assert (await db.produtos.find_one({"codigo": "1"}))["nome"] == "Coca Cola"
    assert await db.produtos.count_documents({}) == 3


async def test_lista_do_mercadinho_nao_duplica_produto_do_cadastro(client, admin, merc, db):
    await enviar(client, admin, "confirmar", xlsx([linha("1", "Coca")]), tipo="produtos", mapa=MAPA_PROD)
    await importar(client, admin, merc, [linha("1", "Coca"), linha("9", "Novo")])
    assert await db.produtos.count_documents({"codigo": "1"}) == 1
    assert await db.produtos.find_one({"codigo": "9"})


async def test_importacao_exige_permissao(client, criar_funcionario, merc):
    _, token = await criar_funcionario("comprador")
    r = await enviar(client, token, "previa", xlsx([linha("1", "Coca")]), mercadinho_id=merc)
    assert r.status_code == 403
    r = await client.get("/api/importacao/historico", headers=token)
    assert r.status_code == 403




async def test_arquivo_xls_antigo(client, admin, merc, db):
    xlwt = pytest.importorskip("xlwt")
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Plan1")
    estilo_data = xlwt.easyxf(num_format_str="DD/MM/YYYY")
    for c, v in enumerate(CAB):
        ws.write(0, c, v)
    for c, v in enumerate(linha("1", "Coca")):
        ws.write(1, c, v, estilo_data) if isinstance(v, datetime) else ws.write(1, c, v)
    buf = io.BytesIO()
    wb.save(buf)
    r = await enviar(client, admin, "confirmar", buf.getvalue(), mercadinho_id=merc, nome="lista.xls")
    assert r.status_code == 200, r.text
    e = await db.estoque_mercadinho.find_one({"produto_codigo": "1"})
    assert e["validade"] == "2027-01-31" and e["preco_venda"] == 15.99


async def test_lista_de_mercadinhos_para_quem_so_importa(client, admin, criar_funcionario, merc):
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["importacao"]})
    _, token = await criar_funcionario("operador_mercadinho")
    r = await client.get("/api/importacao/mercadinhos", headers=token)
    assert r.status_code == 200 and [m["nome"] for m in r.json()] == ["Mercadinho Teste A"]
    assert (await client.get("/api/mercadinhos", headers=token)).status_code == 403


async def test_estoque_negativo_e_considerado_zerado(client, admin, merc, db):
    await importar(client, admin, merc, [linha("1", "Coca", saldo=-3), linha("2", "Pipoca", saldo="-1,5")])
    for cod in ("1", "2"):
        e = await db.estoque_mercadinho.find_one({"produto_codigo": cod})
        assert e["estoque_local"] == 0


async def test_lista_do_mercadinho_nao_altera_precos_do_cadastro_geral(client, admin, merc, db):
    await enviar(client, admin, "confirmar", xlsx([linha("1", "Coca", venda=5.99, custo=3.0)]), tipo="produtos", mapa=MAPA_PROD)
    await importar(client, admin, merc, [linha("1", "Coca", venda=7.49, custo=3.5)])
    p = await db.produtos.find_one({"codigo": "1"})
    assert (p["preco_venda"], p["preco_compra"]) == (5.99, 3.0)
    e = await db.estoque_mercadinho.find_one({"mercadinho_id": merc, "produto_codigo": "1"})
    assert (e["preco_venda"], e["preco_compra"]) == (7.49, 3.5)
