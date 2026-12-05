"""Etapa 2.1 — Rotina de geração da lista de compra.

Regras (especificação + respostas do Marcone, 29/11/2026, "pode seguir" nas recomendações):
- necessidade = "Quantidade" do picklist (desejada − atual; desde 04/12/2026 alimentado pelo planograma) − enviado ao mercadinho depois do picklist
  − separações ainda não enviadas para ele (para não reservar em dobro); arredondada para cima, só > 0;
- disponível no central = saldo do lote do produto − reservas ativas; lote vencido não é enviado;
- o central atende primeiro o prioritário, depois os demais pela maior necessidade;
- o que o central atende vira separação reservada (validade em destaque); o resto vai para a compra;
- gerar de novo substitui a lista anterior e cancela as separações ainda só reservadas;
- lista de compra: um item por produto com a divisão por mercadinho; preço de compra = o do Excel
  do mercadinho ou, na falta, o percentual sobre o preço de venda dele; juntando vários, o maior.
"""
import math
import uuid
from datetime import datetime, timedelta, timezone

from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..calculos import custo_de_compra
from ..config import settings
from ..db import get_db, marca_teste
from ..validades_mercadinho import registros_validade
from ..security import exige
from ..util import saida
from .central import situacao_validade
from .parametros import ler_parametros

router = APIRouter(prefix="/lista-compra", tags=["lista de compra"])
pode = exige("lista_compra")

# Situações de separação que ainda seguram o saldo no central (2.3 acrescenta "separada").
RESERVA_ATIVA = ("reservada", "separada")
# Situações que já saíram do central rumo ao mercadinho (usadas a partir da 2.3).
JA_ENVIADA = ("enviada", "recebida")


async def enviado_apos_excel(mercadinho_id: str, produto_codigo: str, desde: datetime | None) -> int:
    """Quantidade enviada ao mercadinho (pelo central ou por transferência) depois da data do último Excel."""
    db = get_db()
    filtro_data = {"$gt": desde} if desde else {"$exists": True}
    total = 0
    async for s in db.separacoes.find({"mercadinho_id": mercadinho_id, "produto_codigo": produto_codigo,
                                       "situacao": {"$in": list(JA_ENVIADA)}, "enviado_em": filtro_data}):
        # recebido: vale o que o mercadinho conferiu; ainda em trânsito: o que foi enviado
        total += s["quantidade_recebida"] if s.get("quantidade_recebida") is not None else s["quantidade"]
    async for t in db.transferencias.find({"destino_mercadinho_id": mercadinho_id, "produto_codigo": produto_codigo,
                                           "data": filtro_data}):
        total += t["quantidade"]
    return total


async def enviados_por_produto(mercadinhos: dict[str, dict]) -> dict[tuple, int]:
    """O mesmo que enviado_apos_excel, para todos os mercadinhos e produtos de uma vez (2 consultas no banco em vez
    de 2 por produto: é o que deixava a geração da lista lenta)."""
    db = get_db()
    desde = {mid: m.get("data_picklist") or m.get("ultima_importacao_em") for mid, m in mercadinhos.items()}
    total: dict[tuple, int] = {}

    def depois(mid, quando) -> bool:
        d = desde.get(mid)
        return quando is not None and (d is None or _utc(quando) > _utc(d))

    async for s in db.separacoes.find({"mercadinho_id": {"$in": list(mercadinhos)}, "situacao": {"$in": list(JA_ENVIADA)}},
                                      {"mercadinho_id": 1, "produto_codigo": 1, "enviado_em": 1, "quantidade": 1,
                                       "quantidade_recebida": 1}):
        if depois(s["mercadinho_id"], s.get("enviado_em")):
            k = (s["mercadinho_id"], s["produto_codigo"])
            q = s["quantidade_recebida"] if s.get("quantidade_recebida") is not None else s["quantidade"]
            total[k] = total.get(k, 0) + q
    async for t in db.transferencias.find({"destino_mercadinho_id": {"$in": list(mercadinhos)}},
                                          {"destino_mercadinho_id": 1, "produto_codigo": 1, "data": 1, "quantidade": 1}):
        if depois(t["destino_mercadinho_id"], t.get("data")):
            k = (t["destino_mercadinho_id"], t["produto_codigo"])
            total[k] = total.get(k, 0) + t["quantidade"]
    return total


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def _lock(db, dono: str) -> None:
    agora = datetime.now(timezone.utc)
    await db.travas.delete_one({"_id": "gerar_lista", "desde": {"$lt": agora - timedelta(minutes=2)}})  # trava esquecida
    try:
        await db.travas.insert_one({"_id": "gerar_lista", "dono": dono, "desde": agora})
    except Exception:
        raise HTTPException(409, "Já tem uma lista sendo gerada agora. Aguarde alguns segundos e tente de novo.")


class Geracao(BaseModel):
    # "planograma": todos os produtos abaixo do nível de par; "critico": só os que estão com a quantidade atual
    # igual ou abaixo do Mínimo crítico do planograma (04/12/2026)
    modo: Literal["planograma", "critico"] = "planograma"


MODOS = {"planograma": "Produtos do planograma", "critico": "Estoque crítico"}


def no_critico(e: dict) -> bool:
    minimo, atual = e.get("minimo_critico"), e.get("estoque_local")
    return minimo is not None and max(0, atual or 0) <= minimo


@router.post("/gerar", status_code=201)
async def gerar(dados: Geracao | None = None, usuario: dict = Depends(pode)):
    db = get_db()
    geracao_id = str(uuid.uuid4())
    await _lock(db, geracao_id)
    try:
        return await _gerar(db, geracao_id, usuario, (dados or Geracao()).modo)
    finally:
        await db.travas.delete_one({"_id": "gerar_lista", "dono": geracao_id})


async def _gerar(db, geracao_id: str, usuario: dict, modo: str = "planograma") -> dict:
    agora = datetime.now(timezone.utc)
    params = await ler_parametros()

    # 1. Substitui a lista anterior: cancela separações só reservadas e marca a geração antiga.
    canceladas = await db.separacoes.update_many(
        {"situacao": "reservada"}, {"$set": {"situacao": "cancelada", "cancelada_em": agora,
                                             "cancelada_por_geracao": geracao_id}})
    # lista anterior (para o resumo: o que entrou, mudou ou saiu)
    anterior = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    antes: dict[str, dict] = {}
    if anterior:
        async for i in db.itens_compra.find({"geracao_id": anterior["_id"]}, {"produto_codigo": 1, "produto_nome": 1, "quantidade": 1}):
            a = antes.setdefault(i["produto_codigo"], {"codigo": i["produto_codigo"], "nome": i.get("produto_nome"), "quantidade": 0})
            a["quantidade"] += i["quantidade"]
    await db.geracoes_lista.update_many({"ativa": True}, {"$set": {"ativa": False, "substituida_em": agora}})
    # o que não foi buscado (a comprar ou não encontrado) é recalculado na lista nova
    await db.itens_compra.update_many({"ativa": True, "situacao": {"$in": ["a_comprar", "nao_encontrado"]}},
                                      {"$set": {"ativa": False}})

    # 2. Necessidades por mercadinho e produto ativo.
    mercadinhos = {m["_id"]: m async for m in db.mercadinhos.find({"ativo": True})}
    necessidades: dict[str, list[dict]] = {}
    pendentes: dict[tuple, int] = {}
    async for s in db.separacoes.find({"situacao": {"$in": list(RESERVA_ATIVA)}}):
        k = (s["mercadinho_id"], s["produto_codigo"])
        pendentes[k] = pendentes.get(k, 0) + s["quantidade"]
    precos = {(p["mercadinho_id"], p["produto_codigo"]): p["preco_venda"]
              async for p in db.precos_mercadinho.find({"mercadinho_id": {"$in": list(mercadinhos)}})}
    enviados = await enviados_por_produto(mercadinhos)
    linhas = []
    async for e in db.estoque_mercadinho.find({"ativo": True, "mercadinho_id": {"$in": list(mercadinhos)}}):
        m = mercadinhos[e["mercadinho_id"]]
        # necessidade = "Quantidade" do picklist do TouchPay (desejada − atual), menos o que já foi mandado depois dele
        if modo == "critico" and not no_critico(e):
            continue
        pedida = e.get("quantidade_pedida") or 0
        if pedida <= 0:
            continue
        enviado = enviados.get((m["_id"], e["produto_codigo"]), 0)
        pend = pendentes.get((m["_id"], e["produto_codigo"]), 0)
        nec = math.ceil(pedida - enviado - pend - 1e-9)
        if nec <= 0:
            continue
        # preço de venda: tabela de preços do mercadinho; senão o do planograma; senão o cadastro geral.
        # compra = venda x percentual dos parâmetros
        e["preco_venda"] = precos.get((m["_id"], e["produto_codigo"])) or e.get("preco_planograma")
        linhas.append((m, e, nec, enviado, pend))
    # produtos sem preço no mercadinho nem no planograma: preço do cadastro geral, numa consulta só
    sem_preco = list({e["produto_codigo"] for _, e, *_ in linhas if e["preco_venda"] is None})
    venda_cadastro = {p["codigo"]: p.get("preco_venda") async for p in
                      db.produtos.find({"codigo": {"$in": sem_preco}}, {"codigo": 1, "preco_venda": 1})} if sem_preco else {}
    for m, e, nec, enviado, pend in linhas:
        if e["preco_venda"] is None:
            e["preco_venda"] = venda_cadastro.get(e["produto_codigo"])
        preco_compra, _ = custo_de_compra(None, e["preco_venda"], params["percentual_custo"])
        necessidades.setdefault(e["produto_codigo"], []).append({
            "mercadinho": m, "necessidade": nec, "estoque": e, "preco_compra": preco_compra,
            "enviado_apos_excel": enviado, "pendente": pend,
        })

    # 3. Disponível no central (um lote por produto), descontando reservas ativas; vencido não sai.
    reservado: dict[str, int] = {}
    async for s in db.separacoes.find({"situacao": {"$in": list(RESERVA_ATIVA)}}):
        reservado[s["lote_id"]] = reservado.get(s["lote_id"], 0) + s["quantidade"]
    lotes = {l["produto_codigo"]: l async for l in db.lotes_central.find(
        {"produto_codigo": {"$in": list(necessidades)}, "quantidade": {"$gt": 0}})}

    separacoes, itens, vencidos_retidos = [], [], []
    for codigo, lista in necessidades.items():
        # prioritário primeiro; depois maior necessidade; empate pelo nome
        lista.sort(key=lambda n: (not n["mercadinho"].get("prioritario"), -n["necessidade"], n["mercadinho"]["nome"]))
        lote = lotes.get(codigo)
        disponivel, sit, dias = 0, None, None
        if lote:
            sit, dias = situacao_validade(lote.get("validade"), params["prazo_alerta_validade_dias"])
            if sit == "vencido":
                vencidos_retidos.append({"produto_codigo": codigo, "validade": lote.get("validade"),
                                         "quantidade": lote["quantidade"]})
            else:
                disponivel = max(0, lote["quantidade"] - reservado.get(lote["_id"], 0))
        destinos_compra = []
        for n in lista:
            atende = min(n["necessidade"], disponivel)
            disponivel -= atende
            e, m = n["estoque"], n["mercadinho"]
            if atende > 0:
                separacoes.append(marca_teste({
                    "_id": str(uuid.uuid4()), "geracao_id": geracao_id, "situacao": "reservada",
                    "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "prioritario": bool(m.get("prioritario")),
                    "produto_codigo": codigo, "produto_nome": e.get("nome"), "codigo_barras": e.get("codigo_barras"),
                    "lote_id": lote["_id"], "validade": lote.get("validade"), "situacao_validade": sit,
                    "dias_para_vencer": dias, "quantidade": atende, "custo_unitario": lote["custo_unitario"],
                    "criado_em": agora, "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
                }))
            falta = n["necessidade"] - atende
            if falta > 0:
                destinos_compra.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"],
                                        "prioritario": bool(m.get("prioritario")), "quantidade": falta,
                                        "preco_compra": n["preco_compra"], "preco_venda": e.get("preco_venda")})
        if destinos_compra:
            ref = lista[0]["estoque"]
            precos_c = [d["preco_compra"] for d in destinos_compra if d["preco_compra"] is not None]
            precos_v = [d["preco_venda"] for d in destinos_compra if d["preco_venda"] is not None]
            itens.append(marca_teste({
                "_id": str(uuid.uuid4()), "geracao_id": geracao_id, "ativa": True, "situacao": "a_comprar",
                "produto_codigo": codigo, "produto_nome": ref.get("nome"), "codigo_barras": ref.get("codigo_barras"),
                "categoria": ref.get("categoria"), "preco_compra": max(precos_c) if precos_c else None, "preco_venda": max(precos_v) if precos_v else None,
                "quantidade": sum(d["quantidade"] for d in destinos_compra), "destinos": destinos_compra,
                "criado_em": agora,
            }))

    if separacoes:
        await db.separacoes.insert_many(separacoes)
    if itens:
        await db.itens_compra.insert_many(itens)
    # resumo do que mudou em relação à lista anterior (04/12/2026)
    agora_q = {i["produto_codigo"]: i for i in itens}
    incluidos = [{"codigo": c, "nome": i["produto_nome"], "quantidade": i["quantidade"]}
                 for c, i in agora_q.items() if c not in antes]
    alterados = [{"codigo": c, "nome": i["produto_nome"], "antes": antes[c]["quantidade"], "depois": i["quantidade"]}
                 for c, i in agora_q.items() if c in antes and antes[c]["quantidade"] != i["quantidade"]]
    sairam = [a for c, a in antes.items() if c not in agora_q]
    por_nome = lambda x: x["nome"] or ""  # noqa: E731
    mudancas = {"tinha_lista_anterior": bool(anterior), "incluidos": sorted(incluidos, key=por_nome),
                "alterados": sorted(alterados, key=por_nome), "sairam": sorted(sairam, key=por_nome)}
    transferir = await _para_transferir_pela_validade(db, params["prazo_alerta_validade_dias"])
    resumo = {
        "produtos_incluidos": len(incluidos), "produtos_alterados": len(alterados), "produtos_sairam": len(sairam),
        "produtos_do_central": len({s["produto_codigo"] for s in separacoes}),
        "transferir_validade_produtos": transferir["produtos"], "transferir_validade_unidades": transferir["unidades"],
        "produtos_com_necessidade": len(necessidades),
        "itens_para_comprar": len(itens), "unidades_para_comprar": sum(i["quantidade"] for i in itens),
        "separacoes": len(separacoes), "unidades_do_central": sum(s["quantidade"] for s in separacoes),
        "separacoes_anteriores_canceladas": canceladas.modified_count, "vencidos_retidos": len(vencidos_retidos),
    }
    geracao = marca_teste({
        "_id": geracao_id, "ativa": True, "data": agora, "funcionario_id": usuario["_id"],
        "funcionario_nome": usuario["nome"], "resumo": resumo, "modo": modo, "modo_nome": MODOS[modo], "vencidos_retidos": vencidos_retidos,
        "prazo_alerta_dias": params["prazo_alerta_validade_dias"], "mudancas": mudancas,
    })
    await db.geracoes_lista.insert_one(geracao)
    await _gravar_historico(db, geracao, mercadinhos, itens, separacoes)
    await registrar("lista_compra_gerada", usuario, "geracao_lista", geracao_id, resumo)
    return await _montar(db, geracao)


async def _gravar_historico(db, geracao: dict, mercadinhos: dict, itens: list, separacoes: list) -> None:
    """Histórico da lista por mercadinho, um registro por dia (pedido de 05/12/2026).

    A chave é mercadinho + dia (fuso do app): gerar de novo no mesmo dia substitui o registro daquele dia.
    Fica guardado mesmo com "Limpar base" e com listas novas; só some com a limpeza dos dados de teste.
    """
    dia = geracao["data"].astimezone(ZoneInfo(settings.fuso)).date().isoformat()
    por_merc: dict[str, dict] = {mid: {} for mid in mercadinhos}
    for i in itens:
        for d in i["destinos"]:
            linha = por_merc.setdefault(d["mercadinho_id"], {}).setdefault(i["produto_codigo"], {
                "produto_codigo": i["produto_codigo"], "produto_nome": i.get("produto_nome"), "categoria": i.get("categoria"),
                "comprar": 0, "do_central": 0, "preco_compra": d.get("preco_compra"), "preco_venda": d.get("preco_venda")})
            linha["comprar"] += d["quantidade"]
    for sep in separacoes:
        linha = por_merc.setdefault(sep["mercadinho_id"], {}).setdefault(sep["produto_codigo"], {
            "produto_codigo": sep["produto_codigo"], "produto_nome": sep.get("produto_nome"), "categoria": None,
            "comprar": 0, "do_central": 0, "preco_compra": None, "preco_venda": None})
        linha["do_central"] += sep["quantidade"]
    for mid, linhas in por_merc.items():
        m = mercadinhos.get(mid, {})
        lista = sorted(linhas.values(), key=lambda x: x["produto_nome"] or "")
        await db.historico_lista_compra.replace_one({"_id": f"{mid}:{dia}"}, marca_teste({
            "_id": f"{mid}:{dia}", "mercadinho_id": mid, "mercadinho_nome": m.get("nome"), "dia": dia,
            "data": geracao["data"], "geracao_id": geracao["_id"], "modo_nome": geracao.get("modo_nome"),
            "funcionario_nome": geracao.get("funcionario_nome"), "itens": lista, "produtos": len(lista),
            "unidades_comprar": sum(x["comprar"] for x in lista), "unidades_central": sum(x["do_central"] for x in lista),
            "valor_compra": round(sum(x["comprar"] * (x["preco_compra"] or 0) for x in lista), 2),
        }), upsert=True)


async def _para_transferir_pela_validade(db, prazo: int) -> dict:
    """Produtos dos mercadinhos perto de vencer (ainda não vencidos) que outro mercadinho pede: são os que a tela
    Validade e transferências sugere transferir. (O central perto de vencer já sai pela separação, com a validade
    em destaque, e não entra aqui para não contar duas vezes.)"""
    pedem: dict[str, set] = {}
    async for e in db.estoque_mercadinho.find({"ativo": True, "quantidade_pedida": {"$gt": 0}}, {"produto_codigo": 1, "mercadinho_id": 1}):
        pedem.setdefault(e["produto_codigo"], set()).add(e["mercadinho_id"])
    produtos, unidades = set(), 0
    async for v in registros_validade(so_com_quantidade=True):
        if situacao_validade(v.get("validade"), prazo)[0] == "alerta" and pedem.get(v["produto_codigo"], set()) - {v["mercadinho_id"]}:
            produtos.add(v["produto_codigo"])
            unidades += v["quantidade"]
    return {"produtos": len(produtos), "unidades": unidades}


async def _montar(db, geracao: dict) -> dict:
    gid = geracao["_id"]
    itens = [saida(i) async for i in db.itens_compra.find({"geracao_id": gid}).sort("produto_nome", 1)]
    seps = [saida(s) async for s in db.separacoes.find({"geracao_id": gid, "situacao": {"$ne": "cancelada"}})
            .sort([("prioritario", -1), ("mercadinho_nome", 1), ("produto_nome", 1)])]
    por_merc: dict[str, dict] = {}
    for s in seps:
        g = por_merc.setdefault(s["mercadinho_id"], {"mercadinho_id": s["mercadinho_id"], "mercadinho_nome": s["mercadinho_nome"],
                                                    "prioritario": s["prioritario"], "itens": []})
        g["itens"].append(s)
    return {"geracao": saida(dict(geracao)), "itens_compra": itens, "separacoes": list(por_merc.values())}


@router.get("/atual")
async def atual(_: dict = Depends(pode)):
    db = get_db()
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    if not g:
        return {"geracao": None, "itens_compra": [], "separacoes": []}
    return await _montar(db, g)


@router.get("/geracoes")
async def geracoes(_: dict = Depends(pode)):
    cur = get_db().geracoes_lista.find({}, {"vencidos_retidos": 0}).sort("data", -1).limit(30)
    return [saida(g) async for g in cur]


@router.get("/historico")
async def historico(mercadinho_id: str | None = None, _: dict = Depends(pode)):
    """Listas guardadas por mercadinho, uma por dia, da mais nova para a mais antiga."""
    filtro = {"mercadinho_id": mercadinho_id} if mercadinho_id else {}
    cur = get_db().historico_lista_compra.find(filtro).sort([("dia", -1), ("mercadinho_nome", 1)]).limit(200)
    return [saida(h) async for h in cur]
