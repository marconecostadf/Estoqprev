"""Fotos e vídeos das pessoas (Fase 4), guardados no próprio MongoDB (GridFS, bucket "midias").

Foto: obrigatória no cadastro, até 10 MB (imagem). Vídeo do momento: opcional, até 50 MB (enviado pelo PC).
São apagados depois do prazo dos Parâmetros contado do pagamento da dívida (LGPD).
"""
from fastapi import HTTPException, UploadFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from .config import settings
from .db import get_db

LIMITES = {"foto": 10 * 1024 * 1024, "video": 50 * 1024 * 1024}
TIPOS = {"foto": ("image/",), "video": ("video/",)}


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


async def apagar(fid: str | None) -> None:
    if not fid:
        return
    from bson import ObjectId
    try:
        await _bucket().delete(ObjectId(fid))
    except Exception:
        pass
