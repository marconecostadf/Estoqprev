"""Pix copia e cola ESTÁTICO (BR Code / EMV do Banco Central), montado pelo próprio app, sem banco nem Asaas.

Pedido do Marcone (15/12/2026): enquanto a conta da Asaas não existe, a cobrança em lote gera o Pix copia e cola
com a chave, o nome e a cidade de quem recebe (Parâmetros), o valor e um identificador. O Pix estático não avisa
quando foi pago: a baixa é manual.
"""
import re
import unicodedata

NOME_MAX = 25
CIDADE_MAX = 15
TXID_MAX = 25


def _campo(id_: str, valor: str) -> str:
    return f"{id_}{len(valor):02d}{valor}"


def _crc16(texto: str) -> str:
    crc = 0xFFFF
    for b in texto.encode("utf-8"):
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn")


def normalizar_chave(chave: str) -> str:
    """CPF/CNPJ só com números; e-mail em minúsculas; celular com +55; chave aleatória como veio."""
    c = (chave or "").strip()
    if "@" in c:
        return c.lower()
    if c.startswith("+"):
        return "+" + re.sub(r"\D", "", c)
    if re.fullmatch(r"[\d.\-/ ]+", c):
        return re.sub(r"\D", "", c)
    return c.lower()


def txid(texto: str) -> str:
    """Identificador: só letras e números, até 25."""
    return re.sub(r"[^A-Za-z0-9]", "", sem_acento(texto))[:TXID_MAX] or "***"


def copia_e_cola(chave: str, nome: str, cidade: str, valor: float | None = None, identificador: str = "***") -> str:
    conta = _campo("00", "br.gov.bcb.pix") + _campo("01", normalizar_chave(chave))
    texto = (_campo("00", "01") + _campo("26", conta) + _campo("52", "0000") + _campo("53", "986")
             + (_campo("54", f"{valor:.2f}") if valor else "") + _campo("58", "BR")
             + _campo("59", sem_acento(nome).strip()[:NOME_MAX]) + _campo("60", sem_acento(cidade).strip()[:CIDADE_MAX])
             + _campo("62", _campo("05", identificador or "***")) + "6304")
    return texto + _crc16(texto)
