"""Atualização em tempo real (WebSocket) por canal. Um processo só: os avisos vão para quem está conectado nele."""
import asyncio
import json

from fastapi import WebSocket

from .util import encurtar_nomes


class Canais:
    def __init__(self) -> None:
        self._conexoes: dict[str, set[WebSocket]] = {}

    async def entrar(self, canal: str, ws: WebSocket) -> None:
        await ws.accept()
        self._conexoes.setdefault(canal, set()).add(ws)

    def sair(self, canal: str, ws: WebSocket) -> None:
        self._conexoes.get(canal, set()).discard(ws)

    def conectados(self, canal: str) -> int:
        return len(self._conexoes.get(canal, set()))

    async def avisar(self, canal: str, mensagem: dict) -> None:
        texto = json.dumps(encurtar_nomes(mensagem), default=str)
        mortos = []
        for ws in list(self._conexoes.get(canal, set())):
            try:
                await asyncio.wait_for(ws.send_text(texto), timeout=5)
            except Exception:
                mortos.append(ws)
        for ws in mortos:
            self.sair(canal, ws)


canais = Canais()
