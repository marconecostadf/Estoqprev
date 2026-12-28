"""Quebras dos mercadinhos para a lista de compra e o aviso de produto acabando (pedido de 05/12/2026).

Regras combinadas com o Marcone:
- a compra de cada mercadinho é encerrada no botão "Finalizar compra" (Comprar no mercado), que grava data e hora;
- as quebras que contam são as faltas do Levantamento de quebras DO MERCADINHO, concluído a partir do dia seguinte
  ao da última finalização, às 00:00 (fuso do app). Ex.: finalizada 04/12 21:10 -> contam as de 05/12 00:00 em diante;
- antes da primeira finalização do mercadinho, nenhuma quebra conta;
- na geração da lista, as quebras somam ao que vem do planograma (planograma 5 + quebra 3 = 8);
  (07/12/2026: na lista só entram as quebras das OCORRÊNCIAS, ver abaixo; as faltas do levantamento ficam só no aviso
  de produto acabando);
- aviso de "produto acabando": quando as quebras do período chegam a 80% do que foi mandado ao mercadinho na última
  compra (entre a finalização anterior e a última). Ex.: compradas 10, quebras 8 -> avisa.

Quebras das ocorrências (pedido de 07/12/2026): os produtos levados sem pagar nas ocorrências do mercadinho com data e
hora DEPOIS do último Levantamento de quebras concluído daquele mercadinho também entram na próxima lista.
Ex.: levantamento concluído 06/12 18:30, ocorrência de 07/12 07:05 -> entra. O levantamento já contou o que sumiu até
a contagem; a ocorrência depois dele é quebra nova. Decisão do Marcone (07/12/2026): na lista entram SÓ as ocorrências.
- sem levantamento concluído no mercadinho, nenhuma ocorrência conta (não há marco);
- cada unidade levada conta até ser reposta, uma vez só (27/12/2026, substitui o corte pela finalização da compra):
  o que é mandado ao mercadinho (separação, compra ou transferência) abate as quebras do produto que já estavam
  registradas na hora do envio. Quebra registrada depois do envio continua pendente, e quebra que não foi
  comprada nem separada também;
- as quebras pendentes de um produto nunca passam da quantidade desejada dele;
- conta o que foi levado sem pagar (o que foi "pago no caixa" não é quebra); orçamento cancelado não conta,
  igual ao abatimento do levantamento.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import settings
from .pausas import liquido
from .transferencias import ORIGEM, SEM_SEPARACAO
from .verificacao import FORA_CANCELADO

LIMITE_ACABANDO = 0.8


def corte(finalizada_em: datetime | None) -> datetime | None:
    """Dia seguinte ao da finalização, às 00:00 no fuso do app."""
    if not finalizada_em:
        return None
    if finalizada_em.tzinfo is None:
        finalizada_em = finalizada_em.replace(tzinfo=timezone.utc)
    fuso = ZoneInfo(settings.fuso)
    dia = finalizada_em.astimezone(fuso).date() + timedelta(days=1)
    return datetime.combine(dia, time.min, fuso)


async def finalizacoes(db, mercadinho_id: str, quantas: int = 2) -> list[dict]:
    return [f async for f in db.finalizacoes_compra.find({"mercadinho_id": mercadinho_id})
            .sort("finalizada_em", -1).limit(quantas)]


async def cortes(db, mercadinhos) -> dict[str, datetime]:
    """{mercadinho_id: corte} só dos mercadinhos que já finalizaram alguma compra."""
    saida = {}
    for mid in mercadinhos:
        ult = await finalizacoes(db, mid, 1)
        if ult:
            saida[mid] = corte(ult[0]["finalizada_em"])
    return saida


async def quebras_desde(db, desde: dict[str, datetime]) -> dict[tuple, int]:
    """{(mercadinho_id, produto_codigo): unidades} das faltas dos levantamentos concluídos depois do corte."""
    total: dict[tuple, int] = {}
    for mid, inicio in desde.items():
        ids = [a["_id"] async for a in db.acertos.find(
            {"local": "mercadinho", "mercadinho_id": mid, "situacao": "fechado", "fechado_em": {"$gte": inicio}}, {"_id": 1})]
        if not ids:
            continue
        async for i in db.acerto_itens.find({"acerto_id": {"$in": ids}, "diferenca": {"$lt": 0}},
                                            {"produto_codigo": 1, "diferenca": 1}):
            k = (mid, i["produto_codigo"])
            total[k] = total.get(k, 0) - i["diferenca"]
    return total


def _utc(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d is not None and d.tzinfo is None else d


def pendentes_de_reposicao(levadas: list[tuple], envios: list[tuple], desejada: float | None = None) -> int:
    """Unidades levadas que ainda não foram repostas. `levadas` e `envios` são listas de (quando, quantidade).
    Cada envio abate só as quebras registradas até ele; o que sobra do envio não vale para quebras futuras."""
    saldo = 0
    # no mesmo instante a quebra vem antes do envio
    for _, tipo, q in sorted([(d, 0, q) for d, q in levadas] + [(d, 1, q) for d, q in envios]):
        if tipo:
            saldo = max(0, saldo - q)
        else:
            saldo += q
            if desejada is not None and desejada > 0:
                saldo = min(saldo, desejada)
    return saldo


async def _envios(db, mercadinhos: list, codigos: list) -> dict[tuple, list]:
    """{(mercadinho_id, produto_codigo): [(quando, unidades)]} mandadas aos mercadinhos. O que já está separado e
    ainda não saiu conta como envio de agora."""
    agora = datetime.now(timezone.utc)
    saida: dict[tuple, list] = {}
    async for s in db.separacoes.find(
            {"mercadinho_id": {"$in": mercadinhos}, "produto_codigo": {"$in": codigos},
             "situacao": {"$in": ["reservada", "separada", "enviada", "recebida"]}},
            {"mercadinho_id": 1, "produto_codigo": 1, "situacao": 1, "enviado_em": 1, "quantidade": 1,
             "quantidade_recebida": 1, "troca": 1}):
        quando = agora if s["situacao"] in ("reservada", "separada") else _utc(s.get("enviado_em"))
        if quando:
            saida.setdefault((s["mercadinho_id"], s["produto_codigo"]), []).append((quando, liquido(s)))
    async for t in db.transferencias.find(
            {"destino_mercadinho_id": {"$in": mercadinhos}, "produto_codigo": {"$in": codigos}, **SEM_SEPARACAO},
            {"destino_mercadinho_id": 1, "produto_codigo": 1, "data": 1, "quantidade": 1}):
        if t.get("data"):
            saida.setdefault((t["destino_mercadinho_id"], t["produto_codigo"]), []).append((_utc(t["data"]), t["quantidade"]))
    return saida


async def quebras_ocorrencias(db, mercadinhos, desejadas: dict[tuple, float] | None = None) -> tuple[dict[tuple, int], list[dict], dict[str, str]]:
    """Quebras das ocorrências que faltam repor. Devolve:
    - {(mercadinho_id, produto_codigo): unidades} das ocorrências depois do último levantamento;
    - as que a regra do levantamento deixa de fora, com o motivo: "sem_levantamento" (mercadinho sem levantamento
      concluído) ou "antes_levantamento" (registrada depois do último levantamento, com data e hora anterior a ele);
    - {produto_codigo: nome} como lançado na ocorrência.
    """
    desejadas = desejadas or {}
    grupos: dict[tuple, list] = {}  # (motivo ou None, mercadinho, produto): [(registrada em, quantidade)]
    nomes: dict[str, str] = {}
    for mid in mercadinhos:
        lev = await db.acertos.find_one({"local": "mercadinho", "mercadinho_id": mid, "situacao": "fechado"},
                                        sort=[("fechado_em", -1)])
        marco = _utc(lev.get("fechado_em")) if lev else None
        filtro = {"mercadinho_id": mid}
        if marco:
            filtro["$or"] = [{"data_hora": {"$gt": marco}}, {"criado_em": {"$gt": marco}}]
        ocs = {o["_id"]: o async for o in db.ocorrencias.find(filtro, {"data_hora": 1, "criado_em": 1})}
        if not ocs:
            continue
        async for orc in db.orcamentos.find({"ocorrencia_id": {"$in": list(ocs)}, **FORA_CANCELADO},
                                            {"itens": 1, "ocorrencia_id": 1}):
            oc = ocs[orc["ocorrencia_id"]]
            fato = _utc(oc["data_hora"])
            motivo = "sem_levantamento" if not marco else None if fato > marco else "antes_levantamento"
            for i in orc.get("itens", []):
                q = i.get("quantidade") or 0
                if i.get("tipo") != "pago" and i.get("produto_codigo") and q > 0:
                    grupos.setdefault((motivo, mid, i["produto_codigo"]), []).append((_utc(oc.get("criado_em")) or fato, q))
                    nomes[i["produto_codigo"]] = i.get("produto_nome") or nomes.get(i["produto_codigo"])
    if not grupos:
        return {}, [], {}
    envios = await _envios(db, list({k[1] for k in grupos}), list({k[2] for k in grupos}))
    contam, fora = {}, []
    for (motivo, mid, cod), levadas in grupos.items():
        q = pendentes_de_reposicao(levadas, envios.get((mid, cod), []), desejadas.get((mid, cod)))
        if q <= 0:
            continue
        if motivo is None:
            contam[(mid, cod)] = q
        else:
            fora.append({"mercadinho_id": mid, "produto_codigo": cod, "produto_nome": nomes.get(cod), "quantidade": q,
                         "motivo": motivo})
    return contam, fora, nomes


async def produtos_acabando(db) -> list[dict]:
    """Produtos cujas quebras do período chegaram a 80% do que foi mandado na última compra do mercadinho."""
    avisos = []
    async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1):
        fins = await finalizacoes(db, m["_id"], 2)
        if not fins:
            continue
        ultima = fins[0]["finalizada_em"]
        janela = {"$lte": ultima}
        if len(fins) > 1:
            janela["$gt"] = fins[1]["finalizada_em"]
        comprado: dict[str, dict] = {}
        async for s in db.separacoes.find({"mercadinho_id": m["_id"], "situacao": {"$ne": "cancelada"}, "enviado_em": janela,
                                           "origem": {"$ne": ORIGEM}},
                                          {"produto_codigo": 1, "produto_nome": 1, "quantidade": 1}):
            c = comprado.setdefault(s["produto_codigo"], {"nome": s.get("produto_nome"), "quantidade": 0})
            c["quantidade"] += s["quantidade"]
        quebras = await quebras_desde(db, {m["_id"]: corte(ultima)})
        for (_, codigo), q in quebras.items():
            c = comprado.get(codigo)
            if c and c["quantidade"] > 0 and q >= LIMITE_ACABANDO * c["quantidade"]:
                avisos.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "produto_codigo": codigo,
                               "produto_nome": c["nome"], "comprado": c["quantidade"], "quebras": q,
                               "percentual": round(100 * q / c["quantidade"])})
    avisos.sort(key=lambda a: (a["mercadinho_nome"] or "", -a["percentual"]))
    return avisos
