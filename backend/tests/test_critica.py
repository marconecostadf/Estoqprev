"""Crítica de perdas depois que a Conferência física saiu (05/12/2026): as conferências já feitas continuam aqui."""
from datetime import datetime, timezone


async def test_conferencia_fisica_saiu_e_as_antigas_seguem_na_critica(client, admin, db):
    assert (await client.post("/api/conferencias", headers=admin, json={"local": "central"})).status_code in (404, 405)
    catalogo = [c["chave"] for c in (await client.get("/api/perfis", headers=admin)).json()["catalogo"]]
    assert "conferencia" not in catalogo
    agora = datetime.now(timezone.utc)
    await db.orcamentos.insert_many([{"_id": "o1", "situacao": "aberto", "is_test": True},
                                     {"_id": "o2", "situacao": "pago", "is_test": True}])
    await db.conferencia_itens.insert_many([
        {"_id": "c1", "conferencia_id": "conf1", "produto_codigo": "1001", "produto_nome": "TESTE Coca", "local": "mercadinho",
         "mercadinho_id": "P", "mercadinho_nome": "Mercadinho P", "quantidade_sistema": 10, "quantidade_contada": 5, "diferenca": -5,
         "quantidade_perda": 5, "motivo": "furto", "custo_unitario": 6.0, "contado_por_id": "f1", "contado_por_nome": "Ana",
         "finalizada_em": agora, "atribuicoes": [{"orcamento_id": "o1", "quantidade": 2}, {"orcamento_id": "o2", "quantidade": 1}],
         "is_test": True},
        {"_id": "c2", "conferencia_id": "conf1", "produto_codigo": "2002", "produto_nome": "TESTE Agua", "local": "central",
         "quantidade_sistema": 3, "quantidade_contada": 4, "diferenca": 1, "quantidade_sobra": 1, "custo_unitario": 2.0,
         "contado_por_id": "f1", "contado_por_nome": "Ana", "finalizada_em": agora, "is_test": True},
    ])
    crit = (await client.get("/api/critica", headers=admin)).json()
    assert {l["motivo"]: l["quantidade"] for l in crit["linhas"]} == {"furto": -2, "furto_pendente": -2, "recuperado": -1, "sobra": 1}
    assert crit["resumo"]["unidades_perdidas"] == 4 and crit["totais"]["sobra"]["unidades"] == 1
    assert [l["motivo_nome"] for l in crit["linhas"] if l["motivo"] == "furto_pendente"] == ["Evento/pendente"]
    so_central = (await client.get("/api/critica?local=central", headers=admin)).json()
    assert [l["produto_codigo"] for l in so_central["linhas"]] == ["2002"]


async def test_seed_tira_a_permissao_antiga_dos_perfis(db):
    from app.seed import garantir_dados_iniciais
    await db.perfis.update_one({"_id": "operador_mercadinho"}, {"$set": {"permissoes": ["compras", "conferencia"]}}, upsert=True)
    await garantir_dados_iniciais()
    assert (await db.perfis.find_one({"_id": "operador_mercadinho"}))["permissoes"] == ["compras"]
