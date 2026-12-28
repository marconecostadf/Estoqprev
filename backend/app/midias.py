"""Fotos e vídeos das pessoas (Fase 4), guardados no próprio MongoDB (GridFS, bucket "midias").

Foto: obrigatória no cadastro, até 10 MB (imagem). Vídeo do momento: opcional, até 50 MB (enviado pelo PC).
São apagados depois do prazo dos Parâmetros contado do pagamento da dívida (LGPD).

Miniatura (28/12/2026): as listas mostram a foto em até 96 px, então recebem uma cópia pequena, feita na primeira vez
que é pedida e guardada na coleção "miniaturas" (mesmo id da foto). Some junto com a foto.
"""
import asyncio

from fastapi import HTTPException, UploadFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from .config import settings
from .db import get_db

LIMITES = {"foto": 10 * 1024 * 1024, "video": 50 * 1024 * 1024}
TIPOS = {"foto": ("image/",), "video": ("video/",)}
MINIATURA_LADO = 240  # lado menor, em px: 96 px na tela continuam nítidos em celular com tela de alta definição


def _bucket() -> AsyncIOMotorGridFSBucket:
    return AsyncIOMotorGridFSBucket(get_db(), bucket_name="midias")


async def ler_upload(arquivo: UploadFile, tipo: str) -> tuple[bytes, str]:
    """Confere o tipo e o tamanho e devolve (conteúdo, content-type)."""
    conteudo_tipo = (arquivo.content_type or "").lower()
    if not conteudo_tipo.startswith(TIPOS[tipo]):
        raise HTTPException(422, "Envie uma imagem (foto)." if tipo == "foto" else "Envie um arquivo de vídeo.")
    dados = await arquivo.read(LIMITES[tipo] + 1)
    if not dados:
        raise HTTPException(422, "O arquivo está vazio.")
    if len(dados) > LIMITES[tipo]:
        raise HTTPException(413, f"O arquivo passa de {LIMITES[tipo] // (1024 * 1024)} MB.")
    return dados, conteudo_tipo


async def guardar(dados: bytes, nome: str, conteudo_tipo: str, tipo: str, is_test: bool | None = None, **dono) -> str:
    """Grava no GridFS. `dono` vai para os metadados (pessoa_id ou ocorrencia_id).
    `is_test` só é passado quando o arquivo substitui outro de um registro que já existe (segue a marca do registro)."""
    teste = bool(settings.modo_teste) if is_test is None else bool(is_test)
    fid = await _bucket().upload_from_stream(
        nome or tipo, dados,
        metadata={**dono, "tipo": tipo, "content_type": conteudo_tipo, "is_test": teste})
    return str(fid)


async def salvar(arquivo: UploadFile, tipo: str, pessoa_id: str) -> str:
    dados, conteudo_tipo = await ler_upload(arquivo, tipo)
    return await guardar(dados, arquivo.filename or tipo, conteudo_tipo, tipo, pessoa_id=pessoa_id)


async def ler(fid: str) -> tuple[bytes, str]:
    from bson import ObjectId
    try:
        stream = await _bucket().open_download_stream(ObjectId(fid))
    except Exception:
        raise HTTPException(404, "Arquivo não encontrado (pode já ter sido apagado pelo prazo).")
    dados = await stream.read()
    return dados, (stream.metadata or {}).get("content_type", "application/octet-stream")


def _reduzir(dados: bytes) -> bytes | None:
    """Cópia pequena em JPEG, ou None se a imagem não abre ou não fica menor."""
    try:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(dados, dtype="uint8"), cv2.IMREAD_COLOR)
        f = min(1.0, MINIATURA_LADO / min(img.shape[:2]))
        if f < 1:
            img = cv2.resize(img, (max(1, round(img.shape[1] * f)), max(1, round(img.shape[0] * f))), interpolation=cv2.INTER_AREA)
        pequena = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
    except Exception:
        return None
    return pequena if len(pequena) < len(dados) else None


async def ler_miniatura(fid: str) -> tuple[bytes, str]:
    """Foto pequena para as listas. Se não der para reduzir, devolve a original."""
    from bson import ObjectId
    db = get_db()
    m = await db.miniaturas.find_one({"_id": fid})
    if m:
        return bytes(m["dados"]), "image/jpeg"
    dados, tipo = await ler(fid)
    pequena = await asyncio.to_thread(_reduzir, dados)
    if not pequena:
        return dados, tipo
    arquivo = await db["midias.files"].find_one({"_id": ObjectId(fid)}, {"metadata.is_test": 1})
    teste = bool(((arquivo or {}).get("metadata") or {}).get("is_test"))
    await db.miniaturas.update_one({"_id": fid}, {"$set": {"dados": pequena, "is_test": teste}}, upsert=True)
    if not await db["midias.files"].find_one({"_id": ObjectId(fid)}, {"_id": 1}):  # a foto foi apagada enquanto isso
        await db.miniaturas.delete_one({"_id": fid})
    return pequena, "image/jpeg"


async def apagar(fid: str | None) -> None:
    if not fid:
        return
    from bson import ObjectId
    try:
        await _bucket().delete(ObjectId(fid))
    except Exception:
        pass
    await get_db().miniaturas.delete_one({"_id": fid})  # depois da foto: ler_miniatura confere se a foto ainda existe
