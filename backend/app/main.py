import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import conectar, desconectar
from .avisos import rotina_avisos
from .routers import acertos, desempenho_pesquisa, niveis_central, push, auditoria, auth, central, cobranca, compras, critica, dashboard, lista_compra, funcionarios, menu, mercadinhos, ocorrencias, parametros, perdas, perfis, pesquisa, pessoas, planograma, recebimento_central, separacao, sindicos, validade
from .seed import garantir_dados_iniciais


@asynccontextmanager
async def lifespan(app: FastAPI):
    await conectar()
    await garantir_dados_iniciais()
    await pessoas.numerar_pessoas_antigas()
    tarefa = asyncio.create_task(pessoas.rotina_midias())  # apaga foto/vídeo vencidos (LGPD)
    avisos = asyncio.create_task(rotina_avisos())  # toda segunda: abastecer o estoque central
    yield
    tarefa.cancel()
    avisos.cancel()
    await desconectar()


def criar_app(com_lifespan: bool = True) -> FastAPI:
    app = FastAPI(title="ESTOQPREV", lifespan=lifespan if com_lifespan else None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (auth, funcionarios, perfis, mercadinhos, parametros, auditoria, central, lista_compra, dashboard, compras, separacao, validade, critica, pessoas, ocorrencias, perdas, pesquisa, cobranca, planograma, acertos, sindicos, menu, niveis_central, push, recebimento_central, desempenho_pesquisa):
        app.include_router(r.router, prefix="/api")

    app.add_api_websocket_route("/api/ws/compras", compras.tempo_real)

    @app.get("/api/saude")
    async def saude():
        return {"ok": True}

    return app


app = criar_app()
