"""Notificações push pelo navegador (Web Push, RFC 8291 com aes128gcm e VAPID, RFC 8292).

Feito só com `cryptography` e `pyjwt` (já usados no app). As chaves VAPID ficam nas variáveis de ambiente
VAPID_CHAVE_PUBLICA e VAPID_CHAVE_PRIVADA (base64url, formato do `web-push generate-vapid-keys`).
Sem as chaves, o app funciona normalmente e só não manda push.
"""
import base64
import json
import os
import struct
import time
from urllib.parse import urlparse

import httpx
import jwt
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import settings


def b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _publica_bytes(chave: ec.EllipticCurvePublicKey) -> bytes:
    return chave.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def gerar_chaves() -> tuple[str, str]:
    """(pública, privada) em base64url."""
    priv = ec.generate_private_key(ec.SECP256R1())
    return b64e(_publica_bytes(priv.public_key())), b64e(priv.private_numbers().private_value.to_bytes(32, "big"))


def _hmac(chave: bytes, dados: bytes) -> bytes:
    h = hmac.HMAC(chave, hashes.SHA256())
    h.update(dados)
    return h.finalize()


def cifrar(mensagem: bytes, p256dh: str, auth: str, salt: bytes | None = None,
           privada: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """Corpo cifrado (aes128gcm) para a inscrição do navegador."""
    ua_pub = b64d(p256dh)
    segredo = b64d(auth)
    privada = privada or ec.generate_private_key(ec.SECP256R1())
    as_pub = _publica_bytes(privada.public_key())
    ecdh = privada.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = _hmac(_hmac(segredo, ecdh), b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
    salt = salt or os.urandom(16)
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    cifrado = AESGCM(cek).encrypt(nonce, mensagem + b"\x02", None)
    return salt + struct.pack("!L", 4096) + bytes([len(as_pub)]) + as_pub + cifrado


def _vapid(endpoint: str) -> str:
    u = urlparse(endpoint)
    numero = int.from_bytes(b64d(settings.vapid_privada), "big")
    priv = ec.derive_private_key(numero, ec.SECP256R1())
    token = jwt.encode({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": settings.vapid_contato},
                       priv, algorithm="ES256")
    return f"vapid t={token}, k={settings.vapid_publica}"


def configurado() -> bool:
    return bool(settings.vapid_publica and settings.vapid_privada)


async def enviar(inscricao: dict, dados: dict) -> int:
    """Manda uma notificação para uma inscrição. Devolve o status HTTP (404/410 = inscrição vencida)."""
    corpo = cifrar(json.dumps(dados, ensure_ascii=False).encode(), inscricao["keys"]["p256dh"], inscricao["keys"]["auth"])
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(inscricao["endpoint"], content=corpo, headers={
            "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "86400",
            "Urgency": "normal", "Authorization": _vapid(inscricao["endpoint"])})
    return r.status_code
