"""Cria dados para o teste manual, todos com is_test: true.

Uso (na pasta backend):  python -m scripts.criar_dados_teste
Cria um funcionário de cada perfil (senha: teste123) e quatro mercadinhos de teste.
"""
import asyncio
import uuid
from datetime import datetime, timezone

from app.db import conectar, desconectar
from app.security import hash_senha
from app.seed import garantir_dados_iniciais

FUNCIONARIOS = [
    ("Teste Administrador", "teste.admin", "administrador"),
    ("Teste Operador Mercadinho", "teste.operador", "operador_mercadinho"),
    ("Teste Comprador", "teste.comprador", "comprador"),
    ("Teste Operador Central", "teste.central", "operador_central"),
]
MERCADINHOS = [("Teste Mercadinho 1", True), ("Teste Mercadinho 2", False),
               ("Teste Mercadinho 3", False), ("Teste Mercadinho 4", False)]


async def main() -> None:
    db = await conectar()
    await garantir_dados_iniciais()
    agora = datetime.now(timezone.utc)
    for nome, login, perfil in FUNCIONARIOS:
        if not await db.funcionarios.find_one({"login": login}):
            await db.funcionarios.insert_one({"_id": str(uuid.uuid4()), "nome": nome, "login": login,
                                              "senha_hash": hash_senha("teste123"), "perfil_id": perfil,
                                              "ativo": True, "criado_em": agora, "is_test": True})
            print(f"funcionário {login} ({perfil}) criado")
    for nome, prio in MERCADINHOS:
        if not await db.mercadinhos.find_one({"nome": nome}):
            await db.mercadinhos.insert_one({"_id": str(uuid.uuid4()), "nome": nome, "endereco": "",
                                             "prioritario": prio, "ativo": True, "criado_em": agora, "is_test": True})
            print(f"mercadinho {nome} criado")
    await desconectar()


if __name__ == "__main__":
    asyncio.run(main())
