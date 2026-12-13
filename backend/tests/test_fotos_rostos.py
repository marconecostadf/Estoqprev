"""Fotos de rosto mais nítidas (13/12/2026): recorte da imagem original, ampliado sem inventar traços,
e o passo que refaz as fotos já gravadas."""
import cv2
import numpy as np

from app import midias, rostos
from app.refazer_fotos import refazer

from .test_cobranca import base  # noqa: F401
from .test_lista_compra import cenario  # noqa: F401
from .test_ocorrencias import ASTRONAUTA, nova_ocorrencia


def _img(dados: bytes):
    return cv2.imdecode(np.frombuffer(dados, "uint8"), cv2.IMREAD_COLOR)


def quadro_de_camera() -> bytes:
    """Rosto pequeno num quadro grande (2560 px), como sai das câmeras."""
    rosto = cv2.resize(_img(ASTRONAUTA), (300, 300))
    quadro = np.full((1440, 2560, 3), 90, "uint8")
    quadro[600:900, 1200:1500] = rosto
    return cv2.imencode(".jpg", quadro, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def _lado(dados: bytes) -> int:
    return max(_img(dados).shape[:2])


async def test_rosto_pequeno_sai_da_imagem_original_e_ampliado():
    achados = await rostos.extrair([(quadro_de_camera(), "foto")])
    assert len(achados) == 1
    rec = _img(achados[0]["recorte"])
    assert rostos.RECORTE_LADO_MINIMO <= max(rec.shape[:2]) <= rostos.RECORTE_LADO_MAXIMO
    # a ampliação não deixa a foto em blocos: vizinhos quase nunca são iguais (pixel "estourado")
    cinza = cv2.cvtColor(rec, cv2.COLOR_BGR2GRAY).astype(int)
    assert (np.abs(np.diff(cinza, axis=1)) == 0).mean() < 0.5


def test_recorte_grande_so_reduz():
    grande = np.random.default_rng(1).integers(0, 255, (900, 700, 3), dtype="uint8")
    assert max(rostos._melhorar(grande).shape[:2]) == rostos.RECORTE_LADO_MAXIMO
    medio = grande[:400, :300]
    assert rostos._melhorar(medio).shape == medio.shape


async def test_refazer_fotos_antigas(client, admin, base, db):
    o = (await nova_ocorrencia(client, admin, ("a.jpg", quadro_de_camera(), "image/jpeg")))["ocorrencia"]
    d = (await client.post(f"/api/ocorrencias/{o['id']}/pessoa", headers=admin, json={})).json()
    pid = d["pessoa"]["id"]
    # simula o que estava gravado antes: recorte pequeno, e a foto da pessoa como cópia dele
    pequeno = cv2.imencode(".jpg", cv2.resize(_img(ASTRONAUTA), (60, 60)))[1].tobytes()
    oc = await db.ocorrencias.find_one({"_id": o["id"]})
    p = await db.pessoas.find_one({"_id": pid})
    for fid in (oc["rostos"][0]["recorte_id"], p["foto_id"]):
        await midias.apagar(fid)
    rec_velho = await midias.guardar(pequeno, "r.jpg", "image/jpeg", "foto", ocorrencia_id=o["id"])
    foto_velha = await midias.guardar(pequeno, "foto.jpg", "image/jpeg", "foto", pessoa_id=pid)
    await db.ocorrencias.update_one({"_id": o["id"]}, {"$set": {"rostos.0.recorte_id": rec_velho}})
    await db.pessoas.update_one({"_id": pid}, {"$set": {"foto_id": foto_velha}})
    # outra pessoa da mesma ocorrência com foto trocada à mão: não pode mudar
    await db.pessoas.insert_one({"_id": "manual", "is_test": True, "foto_da_ocorrencia": o["id"],
                                 "foto_id": await midias.guardar(ASTRONAUTA, "m.jpg", "image/jpeg", "foto", pessoa_id="manual")})
    foto_manual = (await db.pessoas.find_one({"_id": "manual"}))["foto_id"]

    assert await refazer(db) == {"ocorrencias": 1, "rostos": 1, "pessoas": 1}
    p = await db.pessoas.find_one({"_id": pid})
    assert p["foto_id"] != foto_velha and _lado((await midias.ler(p["foto_id"]))[0]) >= rostos.RECORTE_LADO_MINIMO
    r = await client.get(f"/api/ocorrencias/{o['id']}/rostos/{o['rostos'][0]['id']}", headers=admin)
    assert r.status_code == 200 and _lado(r.content) >= rostos.RECORTE_LADO_MINIMO
    assert (await db.pessoas.find_one({"_id": "manual"}))["foto_id"] == foto_manual
    arq = await db["midias.files"].find_one({"metadata.pessoa_id": pid})
    assert arq["metadata"]["is_test"] is True
    # rodar de novo não refaz nada
    assert await refazer(db) == {"ocorrencias": 0, "rostos": 0, "pessoas": 0}
