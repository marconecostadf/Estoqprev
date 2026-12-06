from datetime import datetime, timedelta, timezone

from app.routers.central import hoje


def dia(n):
    return (hoje() + timedelta(days=n)).isoformat()


async def test_dashboard_admin_tem_os_8_cartoes(client, admin, db):
    agora = datetime.now(timezone.utc)
    await db.mercadinhos.insert_many([
        {"_id": "P", "nome": "P", "prioritario": True, "ativo": True, "ultima_importacao_em": agora - timedelta(hours=5), "is_test": True},
        {"_id": "A", "nome": "A", "ativo": True, "ultima_importacao_em": agora - timedelta(days=3), "is_test": True},
        {"_id": "B", "nome": "B", "ativo": True, "is_test": True},
    ])
    await db.estoque_mercadinho.insert_many([
        {"_id": "1", "mercadinho_id": "P", "produto_codigo": "1", "quantidade_pedida": 4, "ativo": True, "is_test": True},
        {"_id": "2", "mercadinho_id": "P", "produto_codigo": "2", "quantidade_pedida": 0, "ativo": True, "is_test": True},
        {"_id": "3", "mercadinho_id": "P", "produto_codigo": "3", "quantidade_pedida": 1, "ativo": True, "is_test": True},
        {"_id": "4", "mercadinho_id": "P", "produto_codigo": "4", "quantidade_pedida": 5, "ativo": False, "is_test": True},
    ])
    await db.produtos.insert_one({"_id": "p1", "codigo": "1", "nome": "TESTE X", "preco_venda": 10, "is_test": True})
    await client.post("/api/central/entradas", headers=admin, json={"produto_codigo": "1", "quantidade": 4, "validade": dia(-1),
                                                                    "custo_unitario": 2.5, "motivo": "Saldo inicial"})
    await client.post("/api/lista-compra/gerar", headers=admin)
    d = (await client.get("/api/dashboard", headers=admin)).json()
    assert set(d) == {"validade", "validade_mercadinhos", "central", "movimentacoes", "lista_compra", "separacao", "importacoes", "produtos_acabando", "abastecer_central"}
    assert len(d["validade"]["vencidos"]) == 1
    assert d["central"] == {"produtos": 1, "unidades": 4, "valor_total": 10.0}
    assert len(d["movimentacoes"]) == 1
    assert d["lista_compra"]["itens"] >= 1 and d["lista_compra"]["funcionario_nome"] == "Admin Teste"
    imp = {m["mercadinho_nome"]: m for m in d["importacoes"]["mercadinhos"]}
    assert d["importacoes"]["dias_alerta"] == 2
    assert imp["P"]["alerta"] is False and imp["A"]["alerta"] is True and imp["B"]["alerta"] is True
    assert imp["P"]["abaixo_do_minimo"] == 2  # produtos com quantidade no picklist; inativo não conta


async def test_dias_de_alerta_de_importacao_e_parametro(client, admin, db):
    agora = datetime.now(timezone.utc)
    await db.mercadinhos.insert_one({"_id": "A", "nome": "A", "ativo": True, "ultima_importacao_em": agora - timedelta(days=3), "is_test": True})
    assert (await client.put("/api/parametros", headers=admin, json={"dias_alerta_importacao": 5})).status_code == 200
    d = (await client.get("/api/dashboard", headers=admin)).json()
    assert d["importacoes"]["mercadinhos"][0]["alerta"] is False
    assert (await client.put("/api/parametros", headers=admin, json={"dias_alerta_importacao": 0})).status_code == 422


async def test_dashboard_respeita_o_perfil(client, admin, criar_funcionario):
    _, token = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/dashboard", headers=token)).json() == {}
    await client.put("/api/perfis/operador_mercadinho", headers=admin, json={"permissoes": ["lista_compra"]})
    d = (await client.get("/api/dashboard", headers=token)).json()
    assert set(d) == {"lista_compra", "separacao", "importacoes", "produtos_acabando"}
    assert "central" not in d and "validade" not in d
