"""Refaz, uma vez, as fotos de rosto das ocorrências e das pessoas com a ampliação nova (13/12/2026).

Uso (na pasta backend):
    python -m scripts.refazer_fotos_rostos

Pode rodar de novo sem problema: ocorrência já refeita é pulada. Ver app/refazer_fotos.py.
"""
import asyncio

from app.db import conectar, desconectar
from app.refazer_fotos import refazer


async def main() -> None:
    db = await conectar()
    try:
        t = await refazer(db)
        print(f"Ocorrências refeitas: {t['ocorrencias']} | rostos: {t['rostos']} | fotos de pessoas trocadas: {t['pessoas']}")
    finally:
        await desconectar()


if __name__ == "__main__":
    asyncio.run(main())
