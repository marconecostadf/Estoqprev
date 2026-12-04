import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import conectar, desconectar
from .routers import acertos, auditoria, auth, central, cobranca, compras, conferencia, critica, dashboard, lista_compra, funcionarios, importacao, mercadinhos, ocorrencias, parametros, perfis, pesquisa, pessoas, planograma, separacao, sindicos, validade
from .seed import garantir_dados_iniciais


@asynccontextmanager
async def lifespan(app: FastAPI):
    await conectar()
    await garantir_dados_iniciais()
    await pessoas.numerar_pessoas_antigas()
    tarefa = asyncio.create_task(pessoas.rotina_midias())  # apaga foto/vídeo vencidos (LGPD)
    yield
    tarefa.cancel()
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
    for r in (auth, funcionarios, perfis, mercadinhos, parametros, auditoria, importacao, central, lista_compra, dashboard, compras, separacao, validade, conferencia, critica, pessoas, ocorrencias, pesquisa, cobranca, planograma, acertos, sindicos):
        app.include_router(r.router, prefix="/api")

    app.add_api_websocket_route("/api/ws/compras", compras.tempo_real)

    @app.get("/api/saude")
    async def saude():
        return {"ok": True}

    return app


app = criar_app()
