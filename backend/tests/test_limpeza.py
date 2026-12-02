from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from app.limpeza import apagar, contar


async def test_apaga_so_o_que_e_teste_e_preserva_configuracao(db):
    await db.mercadinhos.insert_many([{"_id": "real", "nome": "Real", "is_test": False}, {"_id": "t", "nome": "T", "is_test": True}])
    await db.produtos.insert_many([{"_id": "p-real", "codigo": "1", "nome": "Sem marca"}, {"_id": "p-t", "codigo": "2", "nome": "T", "is_test": True}])
    await db.perfis.insert_one({"_id": "perfil-teste", "nome": "X", "permissoes": [], "is_test": True})
    await db.parametros.update_one({"_id": "geral"}, {"$set": {"is_test": True}})
    await db.mapeamentos.insert_one({"_id": "m", "is_test": True})
    midias = AsyncIOMotorGridFSBucket(db, bucket_name="midias")
    id_teste = await midias.upload_from_stream("t.jpg", b"x" * 300_000, metadata={"is_test": True})
    id_real = await midias.upload_from_stream("r.jpg", b"y", metadata={"is_test": False})

    antes = await contar(db)
    assert antes["mercadinhos"] == {"teste": 1, "reais": 1}
    assert antes["produtos"] == {"teste": 1, "reais": 1}
    assert antes["midias.files"] == {"teste": 1, "reais": 1}
    assert antes["midias.chunks"]["teste"] > 1  # foto grande = vários pedaços
    assert "perfis" not in antes and "parametros" not in antes and "mapeamentos" not in antes

    apagados = await apagar(db)
    assert apagados["mercadinhos"] == 1 and apagados["produtos"] == 1 and apagados["midias.files"] == 1

    assert await db.mercadinhos.distinct("_id") == ["real"]
    assert await db.produtos.distinct("_id") == ["p-real"]
    assert await db.perfis.find_one({"_id": "perfil-teste"}) and await db.mapeamentos.find_one({"_id": "m"})
    assert await db.parametros.find_one({"_id": "geral"})
    assert await db["midias.files"].distinct("_id") == [id_real]
    assert await db["midias.chunks"].count_documents({"files_id": id_teste}) == 0
    assert await db["midias.chunks"].count_documents({"files_id": id_real}) == 1
    depois = await contar(db)
    assert sum(c["teste"] for c in depois.values()) == 0


async def test_dados_criados_pelo_app_em_modo_teste_sao_apagados(client, admin, db):
    r = await client.post("/api/mercadinhos", headers=admin, json={"nome": "Criado no teste"})
    assert r.status_code == 201
    assert (await contar(db))["mercadinhos"]["teste"] == 1
    await apagar(db)
    assert await db.mercadinhos.count_documents({}) == 0
    assert await db.funcionarios.count_documents({"is_test": True}) == 0
