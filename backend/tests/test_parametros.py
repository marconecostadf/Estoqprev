from app.calculos import custo_pelo_percentual


def test_custo_exemplo_da_especificacao():
    assert custo_pelo_percentual(15.99, 60) == 9.59


def test_custo_arredonda_meio_para_cima():
    assert custo_pelo_percentual(10.0, 60) == 6.0
    assert custo_pelo_percentual(0.25, 50) == 0.13  # 0,125 -> 0,13


async def test_parametros_padrao(client, admin):
    r = await client.get("/api/parametros", headers=admin)
    assert r.json() == {"percentual_custo": 60.0, "prazo_alerta_validade_dias": 30, "dias_alerta_importacao": 2,
                       "percentual_acrescimo_cobranca": 10.0, "dias_apagar_midia": 90, "endereco_cameras": "",
                       "semelhanca_minima": 75, "dias_apagar_nao_identificado": 180, "usar_vencidos_central": True,
                           "pix_chave": "", "pix_nome": "", "pix_cidade": "", "modelo_prevencao": "novo"}


async def test_alterar_parametros_e_persistir(client, admin):
    r = await client.put("/api/parametros", headers=admin, json={"percentual_custo": 55, "prazo_alerta_validade_dias": 40})
    assert r.status_code == 200
    r = await client.get("/api/parametros", headers=admin)
    assert r.json() == {"percentual_custo": 55.0, "prazo_alerta_validade_dias": 40, "dias_alerta_importacao": 2,
                       "percentual_acrescimo_cobranca": 10.0, "dias_apagar_midia": 90, "endereco_cameras": "",
                       "semelhanca_minima": 75, "dias_apagar_nao_identificado": 180, "usar_vencidos_central": True,
                           "pix_chave": "", "pix_nome": "", "pix_cidade": "", "modelo_prevencao": "novo"}


async def test_custo_exemplo_usa_percentual_salvo(client, admin):
    r = await client.get("/api/parametros/custo-exemplo", params={"valor_venda": 15.99}, headers=admin)
    assert r.json()["custo"] == 9.59
    await client.put("/api/parametros", headers=admin, json={"percentual_custo": 50})
    r = await client.get("/api/parametros/custo-exemplo", params={"valor_venda": 15.99}, headers=admin)
    assert r.json()["custo"] == 8.0  # 7,995 -> 8,00


async def test_prazo_so_aceita_30_ou_40(client, admin):
    r = await client.put("/api/parametros", headers=admin, json={"prazo_alerta_validade_dias": 35})
    assert r.status_code == 422
    assert "30 ou 40" in r.json()["detail"]


async def test_percentual_invalido(client, admin):
    for v in (0, -5, 120):
        r = await client.put("/api/parametros", headers=admin, json={"percentual_custo": v})
        assert r.status_code == 422, v


async def test_alteracao_de_parametros_grava_auditoria(client, admin, db):
    await client.put("/api/parametros", headers=admin, json={"percentual_custo": 65})
    a = await db.auditoria.find_one({"acao": "parametros_alterados"})
    assert a["detalhes"] == {"antes": {"percentual_custo": 60.0}, "depois": {"percentual_custo": 65.0}}
    assert a["funcionario_nome"] == "Admin Teste"


async def test_sem_permissao_nao_altera_parametros(client, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    r = await client.put("/api/parametros", headers=token, json={"percentual_custo": 10})
    assert r.status_code == 403


async def test_parametros_da_cobranca(client, admin):
    r = await client.put("/api/parametros", headers=admin, json={"percentual_acrescimo_cobranca": 15, "dias_apagar_midia": 120})
    assert r.status_code == 200 and r.json()["percentual_acrescimo_cobranca"] == 15 and r.json()["dias_apagar_midia"] == 120
    assert (await client.put("/api/parametros", headers=admin, json={"percentual_acrescimo_cobranca": 150})).status_code == 422
    assert (await client.put("/api/parametros", headers=admin, json={"dias_apagar_midia": 0})).status_code == 422


async def test_endereco_das_cameras(client, admin):
    r = await client.put("/api/parametros", headers=admin, json={"endereco_cameras": " https://cameras.exemplo.com.br "})
    assert r.status_code == 200 and r.json()["endereco_cameras"] == "https://cameras.exemplo.com.br"
    assert (await client.put("/api/parametros", headers=admin, json={"endereco_cameras": "javascript:alert(1)"})).status_code == 422
    assert "cameras" not in (await client.get("/api/dashboard", headers=admin)).json()  # cartão Câmeras saiu do Início (03/12)
    assert (await client.put("/api/parametros", headers=admin, json={"endereco_cameras": ""})).json()["endereco_cameras"] == ""
