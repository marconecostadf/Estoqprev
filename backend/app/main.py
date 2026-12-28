import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from . import rostos
from .config import settings
from .db import conectar, desconectar
from .avisos import rotina_avisos
from .routers import acertos, desempenho_pesquisa, niveis_central, push, auditoria, auth, central, cobranca, compras, critica, dashboard, lista_compra, funcionarios, menu, mercadinhos, ocorrencias, parametros, perdas, perfis, pesquisa, pessoas, planograma, prevencao, recebimento_central, separacao, sindicos, validade
from .seed import garantir_dados_iniciais
from .util import encurtar_nomes


@asynccontextmanager
async def lifespan(app: FastAPI):
    await conectar()
    await garantir_dados_iniciais()
    await pessoas.numerar_pessoas_antigas()
    tarefa = asyncio.create_task(pessoas.rotina_midias())  # apaga foto/vídeo vencidos (LGPD)
    avisos = asyncio.create_task(rotina_avisos())  # toda segunda: abastecer o estoque central
    # o modelo de rostos carrega na subida, numa thread: antes a primeira abertura de Câmeras é que esperava
    modelo_rostos = asyncio.create_task(asyncio.to_thread(rostos.disponivel))
    yield
    tarefa.cancel()
    avisos.cancel()
    await modelo_rostos
    await desconectar()


class RespostaJSON(JSONResponse):
    """Resposta padrão: nomes de operadores com só os dois primeiros nomes (pedido 08/12/2026)."""
    def render(self, content) -> bytes:
        return super().render(encurtar_nomes(content))


def criar_app(com_lifespan: bool = True) -> FastAPI:
    app = FastAPI(title="ESTOQPREV", lifespan=lifespan if com_lifespan else None, default_response_class=RespostaJSON)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (auth, funcionarios, perfis, mercadinhos, parametros, auditoria, central, lista_compra, dashboard, compras, separacao, validade, critica, pessoas, ocorrencias, perdas, pesquisa, cobranca, planograma, acertos, sindicos, menu, niveis_central, push, recebimento_central, desempenho_pesquisa, prevencao):
        app.include_router(r.router, prefix="/api")

    app.add_api_websocket_route("/api/ws/compras", compras.tempo_real)

    @app.get("/api/saude")
    async def saude():
        return {"ok": True}

    return app


app = criar_app()
