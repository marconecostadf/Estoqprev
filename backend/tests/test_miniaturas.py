"""Foto pequena das listas (28/12/2026): menor que a original, some junto com a foto e com os dados de teste."""
import cv2
import numpy as np

from app import midias
from app.limpeza import apagar, contar

from .test_cobranca import base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401


def foto(cor: int) -> bytes:
    img = np.random.default_rng(cor).integers(0, 255, (900, 1200, 3), dtype="uint8")
    return cv2.imencode(".jpg", img)[1].tobytes()


async def pessoa(client, admin, dados: bytes) -> dict:
    r = await client.post("/api/pessoas", headers=admin, data={"mercadinho_id": "P", "nome": "TESTE Foto"},
                          files={"foto": ("f.jpg", dados, "image/jpeg")})
    assert r.status_code == 201, r.text
    return r.json()


async def test_lista_recebe_a_foto_pequena_e_a_pessoa_aberta_a_original(client, admin, base, db):  # noqa: F811
    original = foto(1)
    p = await pessoa(client, admin, original)
    url = f"/api/pessoas/{p['id']}/midia/foto"
    assert (await client.get(url, headers=admin)).content == original
    for _ in range(2):  # a segunda vez vem da miniatura guardada
        r = await client.get(url, headers=admin, params={"mini": "true", "v": p["foto_v"]})
        img = cv2.imdecode(np.frombuffer(r.content, "uint8"), cv2.IMREAD_COLOR)
        assert r.status_code == 200 and img.shape[:2] == (240, 320) and len(r.content) < len(original) / 5
        assert r.headers["cache-control"] == "private, no-store"
    assert await db.miniaturas.count_documents({"is_test": True}) == 1
    assert (await client.get(url, params={"mini": "true"})).status_code == 401
    # foto trocada: versão nova, miniatura nova e a antiga apagada
    r = await client.put(url, headers=admin, files={"arquivo": ("g.jpg", foto(2), "image/jpeg")})
    assert r.status_code == 200 and r.json()["foto_v"] != p["foto_v"]
    assert await db.miniaturas.count_documents({}) == 0
    assert (await client.get(url, headers=admin, params={"mini": "true"})).content != b""


async def test_miniatura_some_com_a_foto_e_com_os_dados_de_teste(db):
    fid = await midias.guardar(foto(3), "f.jpg", "image/jpeg", "foto", pessoa_id="x")
    await midias.ler_miniatura(fid)
    assert await db.miniaturas.count_documents({"_id": fid}) == 1
    await midias.apagar(fid)
    assert await db.miniaturas.count_documents({}) == 0
    await midias.ler_miniatura(await midias.guardar(foto(4), "f.jpg", "image/jpeg", "foto", pessoa_id="x"))
    assert (await contar(db))["miniaturas"] == {"teste": 1, "reais": 0}
    await apagar(db)
    assert await db.miniaturas.count_documents({}) == 0


async def test_imagem_que_nao_abre_devolve_a_original(db):
    fid = await midias.guardar(b"nao e imagem", "f.heic", "image/heic", "foto", pessoa_id="x")
    assert await midias.ler_miniatura(fid) == (b"nao e imagem", "image/heic")
    assert await db.miniaturas.count_documents({}) == 0
