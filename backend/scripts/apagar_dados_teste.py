"""Apaga todos os dados de teste (is_test: true), em todas as coleções.

Uso (na pasta backend):
    python -m scripts.apagar_dados_teste          # mostra o que será apagado e pede confirmação
    python -m scripts.apagar_dados_teste --sim    # confirma direto (para rodar sem ninguém digitar)

Não apaga parâmetros, perfis, mapeamentos de colunas nem qualquer registro sem a marca is_test: true.
"""
import asyncio
import sys

from app.db import conectar, desconectar
from app.limpeza import apagar, contar


def _tabela(cont: dict) -> None:
    print(f"{'Coleção':<26}{'Teste (apagar)':>16}{'Reais (ficam)':>16}")
    for nome, c in cont.items():
        if c["teste"] or c["reais"]:
            print(f"{nome:<26}{c['teste']:>16}{c['reais']:>16}")


async def main(confirmado: bool) -> int:
    db = await conectar()
    try:
        antes = await contar(db)
        total = sum(c["teste"] for c in antes.values())
        print(f"Banco: {db.name}\n")
        _tabela(antes)
        if not total:
            print("\nNenhum dado de teste encontrado. Nada foi apagado.")
            return 0
        print(f"\nTotal a apagar: {total} registro(s) de teste.")
        if not confirmado:
            resp = input('Digite APAGAR para confirmar: ').strip()
            if resp != "APAGAR":
                print("Cancelado. Nada foi apagado.")
                return 1
        apagados = await apagar(db)
        print(f"\nApagados: {sum(apagados.values())} registro(s).")
        depois = await contar(db)
        sobrou = sum(c["teste"] for c in depois.values())
        mudou = [n for n in antes if antes[n]["reais"] != depois.get(n, {"reais": 0})["reais"]]
        print(f"Dados de teste restantes: {sobrou}. Dados reais intactos: {'sim' if not mudou else 'NÃO: ' + ', '.join(mudou)}.")
        return 0 if not sobrou and not mudou else 2
    finally:
        await desconectar()


if __name__ == "__main__":
    sys.exit(asyncio.run(main("--sim" in sys.argv)))
