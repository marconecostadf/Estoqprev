"""Transferência com pausa no estoque central (pedido de 08/12/2026).

Regras confirmadas pelo Marcone:
- produto com validade próxima (prazo de transferência do produto ou, sem ele, o dos Parâmetros), de um mercadinho
  ou de um lote do central, fica EM PAUSA no estoque central, reservado para o mercadinho PRIORITÁRIO
  (fora do saldo livre: não vai para outro mercadinho nem entra na conta do central);
- na próxima geração da lista de compra o envio ao prioritário é obrigatório e vai antes dos lotes do central;
- se o prioritário não precisa de tudo, vira TROCA (total ou parcial): leva tudo o que está em pausa e traz
  do prioritário a mesma quantidade do mesmo produto para o central; se ele tiver menos, traz só o que tiver;
- o que volta entra pelo Recebimento estoque central (lá se digita a validade).
"""
import uuid

from .db import marca_teste

# a separação de uma pausa ainda segura a pausa (não gera outra) nestas situações
ATIVA = ("reservada", "separada")


def liquido(s: dict) -> int:
    """Quanto a separação realmente deixa no mercadinho: o que foi levado menos o que volta na troca."""
    levado = s["quantidade_recebida"] if s.get("quantidade_recebida") is not None else s["quantidade"]
    return max(0, levado - (s.get("troca") or 0))


async def pausas_para_enviar(db) -> list[dict]:
    """Pausas que ainda não têm separação ativa (as reservadas da lista anterior já foram canceladas)."""
    pausas = [p async for p in db.pausas_central.find({"situacao": "em_pausa"}).sort("criado_em", 1)]
    ids = [p["separacao_id"] for p in pausas if p.get("separacao_id")]
    ativas = {s["_id"] async for s in db.separacoes.find({"_id": {"$in": ids}, "situacao": {"$in": list(ATIVA)}}, {"_id": 1})} if ids else set()
    return [p for p in pausas if p.get("separacao_id") not in ativas]


async def separacoes_das_pausas(db, necessidades: dict[str, list[dict]], mercadinhos: dict, geracao_id: str,
                                usuario: dict, agora) -> list[dict]:
    """Monta a separação obrigatória de cada pausa e desconta da necessidade do prioritário o que ela já cobre
    (o resto da necessidade segue para os lotes do central e para a compra)."""
    pausas = await pausas_para_enviar(db)
    if not pausas:
        return []
    atual = {(e["mercadinho_id"], e["produto_codigo"]): e.get("estoque_local")
             async for e in db.estoque_mercadinho.find(
                 {"ativo": True, "produto_codigo": {"$in": list({p["produto_codigo"] for p in pausas})}},
                 {"mercadinho_id": 1, "produto_codigo": 1, "estoque_local": 1})}
    trazidos: dict[tuple, int] = {}  # várias pausas do mesmo produto não podem trazer mais do que o mercadinho tem
    seps = []
    for p in pausas:
        merc = mercadinhos.get(p["destino_mercadinho_id"])
        if not merc:  # prioritário desativado: fica em pausa até voltar
            continue
        chave = (merc["_id"], p["produto_codigo"])
        nec = next((n for n in necessidades.get(p["produto_codigo"], []) if n["mercadinho"]["_id"] == merc["_id"]), None)
        reab = min(p["quantidade"], nec["necessidade"]) if nec else 0
        if nec:
            nec["necessidade"] -= reab
            if nec["necessidade"] <= 0:
                necessidades[p["produto_codigo"]].remove(nec)
                if not necessidades[p["produto_codigo"]]:
                    del necessidades[p["produto_codigo"]]
        troca_prevista = p["quantidade"] - reab
        tem = atual.get(chave)
        if tem is None:  # sem a quantidade atual no planograma: conta com a troca inteira
            troca = troca_prevista
        else:
            troca = max(0, min(troca_prevista, max(0, tem) - trazidos.get(chave, 0)))
        trazidos[chave] = trazidos.get(chave, 0) + troca
        s = marca_teste({
            "_id": str(uuid.uuid4()), "geracao_id": geracao_id, "situacao": "reservada", "origem": "pausa",
            "pausa_id": p["_id"], "lote_id": None, "lote_numero": None,
            "mercadinho_id": merc["_id"], "mercadinho_nome": merc["nome"], "prioritario": bool(merc.get("prioritario")),
            "produto_codigo": p["produto_codigo"], "produto_nome": p.get("produto_nome"), "codigo_barras": p.get("codigo_barras"),
            "validade": p.get("validade"), "quantidade": p["quantidade"], "custo_unitario": p.get("custo_unitario"),
            "reabastecimento": reab, "troca": troca, "troca_prevista": troca_prevista,
            "criado_em": agora, "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
        })
        seps.append(s)
        await db.pausas_central.update_one({"_id": p["_id"]}, {"$set": {"separacao_id": s["_id"], "geracao_id": geracao_id}})
    return seps
