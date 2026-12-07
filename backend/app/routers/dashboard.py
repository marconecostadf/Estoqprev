"""Dashboard da tela inicial: cada cartão só vem para quem tem a permissão da tela correspondente."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from ..calculos import valor
from ..db import get_db
from ..quebras import produtos_acabando
from ..niveis_central import necessidade_central
from ..validades_mercadinho import registros_validade
from ..security import usuario_atual
from ..util import saida
from .central import alertas as alertas_validade, situacao_validade
from .lista_compra import RESERVA_ATIVA
from .parametros import ler_parametros

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def dashboard(usuario: dict = Depends(usuario_atual)):
    perms = set(usuario["permissoes"])
    db = get_db()
    params = await ler_parametros()
    cards: dict = {}

    if "validade" in perms:  # arquivo "Produtos a vencer" do TouchPay
        prazo = params["prazo_alerta_validade_dias"]
        ativos = [m["_id"] async for m in db.mercadinhos.find({"ativo": True}, {"_id": 1})]
        venc, alerta = 0, 0
        async for v in registros_validade(ativos, so_com_quantidade=True):
            sit = situacao_validade(v.get("validade"), prazo)[0]
            venc += sit == "vencido"
            alerta += sit == "alerta"
        cards["validade_mercadinhos"] = {"vencidos": venc, "vencendo": alerta, "prazo_alerta_dias": prazo}

    if "estoque_central" in perms:
        cards["validade"] = await alertas_validade(usuario)
        codigos, unidades, total = set(), 0, 0.0
        async for l in db.lotes_central.find({"quantidade": {"$gt": 0}}):
            codigos.add(l["produto_codigo"])  # vários lotes (validades) contam um produto só
            unidades += l["quantidade"]
            total += valor(l["quantidade"], l["custo_unitario"])
        cards["central"] = {"produtos": len(codigos), "unidades": unidades, "valor_total": round(total, 2)}
        nec = await necessidade_central(db)
        ultimo = await db.avisos.find_one({"tipo": "abastecer_central"}, sort=[("criado_em", -1)])
        cards["abastecer_central"] = {"itens": nec, "unidades": sum(n["comprar"] for n in nec),
                                      "ultimo_aviso_em": ultimo["criado_em"] if ultimo else None}
        cards["movimentacoes"] = [saida(m) async for m in db.movimentacoes_central.find({}).sort("data", -1).limit(5)]

    if "lista_compra" in perms:
        g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
        if g:
            itens = [i async for i in db.itens_compra.find({"geracao_id": g["_id"]})]
            cards["lista_compra"] = {
                "data": g["data"], "funcionario_nome": g["funcionario_nome"], "itens": len(itens),
                "unidades": sum(i["quantidade"] for i in itens),
                "a_comprar": sum(1 for i in itens if i.get("situacao", "a_comprar") != "comprado"),
                "valor_estimado": round(sum(valor(i["quantidade"], i["preco_compra"] or 0) for i in itens), 2),
            }
        else:
            cards["lista_compra"] = None

    if perms & {"lista_compra", "compras"}:
        cards["produtos_acabando"] = await produtos_acabando(db)

    if perms & {"lista_compra", "estoque_central", "separacao"}:
        por_merc: dict[str, dict] = {}
        async for s in db.separacoes.find({"situacao": {"$in": list(RESERVA_ATIVA)}}):
            g = por_merc.setdefault(s["mercadinho_id"], {"mercadinho_nome": s.get("mercadinho_nome"),
                                                         "prioritario": bool(s.get("prioritario")), "unidades": 0, "itens": 0})
            g["unidades"] += s["quantidade"]
            g["itens"] += 1
        cards["separacao"] = sorted(por_merc.values(), key=lambda g: (not g["prioritario"], g["mercadinho_nome"] or ""))

    if perms & {"planograma", "lista_compra", "mercadinhos"}:
        agora = datetime.now(timezone.utc)
        limite = params["dias_alerta_importacao"]
        mercs = []
        async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1):
            ult = m.get("ultima_importacao_em")
            dias = (agora - ult).days if ult else None
            abaixo = await db.estoque_mercadinho.count_documents(
                {"mercadinho_id": m["_id"], "ativo": True, "quantidade_pedida": {"$gt": 0}})  # no picklist do TouchPay
            mercs.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "prioritario": bool(m.get("prioritario")),
                          "ultima_importacao_em": ult, "dias_sem_importar": dias,
                          "alerta": ult is None or (agora - ult).total_seconds() > limite * 86400,
                          "abaixo_do_minimo": abaixo})
        cards["importacoes"] = {"dias_alerta": limite, "mercadinhos": mercs}

    return cards
