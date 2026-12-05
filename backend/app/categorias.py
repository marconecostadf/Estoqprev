"""Base de categorias montada a partir do cadastro de produtos (pedido de 05/12/2026).

A categoria vem do planograma de cada produto. A mesma categoria pode chegar escrita de jeitos diferentes
("Congelados" e "congelados"); aqui elas viram uma só: a chave ignora maiúsculas, acentos e espaços extras,
e o nome mostrado é a forma mais usada (no empate, a que começa com maiúscula).
"""
import re
import unicodedata
from collections import Counter, defaultdict

SEM_CATEGORIA = "Sem categoria"


def limpar(nome: str | None) -> str:
    return re.sub(r"\s+", " ", str(nome or "")).strip()


def chave(nome: str | None) -> str:
    sem_acento = unicodedata.normalize("NFKD", limpar(nome)).encode("ascii", "ignore").decode()
    return sem_acento.casefold()


async def base_categorias(db) -> list[dict]:
    """Categorias dos produtos cadastrados, com quantos produtos há em cada uma, em ordem alfabética."""
    formas: dict[str, Counter] = defaultdict(Counter)
    produtos: dict[str, set] = defaultdict(set)
    async for p in db.produtos.find({}, {"codigo": 1, "categoria": 1}):
        nome = limpar(p.get("categoria"))
        if not nome:
            continue
        k = chave(nome)
        formas[k][nome] += 1
        produtos[k].add(p.get("codigo") or p["_id"])
    base = []
    for k, cont in formas.items():
        nome = max(cont, key=lambda n: (cont[n], n[:1].isupper(), n))
        base.append({"nome": nome, "chave": k, "produtos": len(produtos[k])})
    base.sort(key=lambda c: c["chave"])
    return base


def canonica(nome: str | None, base: list[dict]) -> str | None:
    """Nome da categoria como está na base (ou o próprio nome limpo, se não estiver)."""
    if not limpar(nome):
        return None
    k = chave(nome)
    return next((c["nome"] for c in base if c["chave"] == k), limpar(nome))
