"""Etapa 2.1 — Rotina de geração da lista de compra.

Regras (especificação + respostas do Marcone, 29/11/2026, "pode seguir" nas recomendações):
- necessidade = "Quantidade" do picklist (desejada − atual; desde 04/12/2026 alimentado pelo planograma) − enviado ao mercadinho depois do picklist
  (com quebras das ocorrências vale o maior entre o pedido que falta enviar e as quebras que faltam repor, sem
  passar da desejada, 13 e 27/12/2026; o que não entra aparece na lista com o motivo)
  − separações ainda não enviadas para ele (para não reservar em dobro); arredondada para cima, só > 0;
- disponível no central = saldo do lote do produto − reservas ativas; lote vencido entra quando o parâmetro
  "Usar produtos vencidos do estoque central" está marcado (padrão, 13/12/2026), saindo primeiro e marcado como
  vencido na separação; desmarcado, o vencido fica retido;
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

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..calculos import custo_de_compra
from ..db import get_db, marca_teste
from ..quebras import quebras_ocorrencias
from ..avisos import itens_central_na_lista
from ..niveis_central import necessidade_central
from ..pausas import liquido, separacoes_das_pausas
from ..validades_mercadinho import registros_validade
from ..security import exige
from ..transferencias import RESERVADA_DA_LISTA, SEM_SEPARACAO
from ..util import saida
from .central import ordem_fefo, prazos_transferencia, situacao_validade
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
        total += liquido(s)  # troca da pausa (08/12/2026): o que volta não fica no mercadinho
    async for t in db.transferencias.find({"destino_mercadinho_id": mercadinho_id, "produto_codigo": produto_codigo,
                                           "data": filtro_data, **SEM_SEPARACAO}):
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
                                       "quantidade_recebida": 1, "troca": 1}):
        if depois(s["mercadinho_id"], s.get("enviado_em")):
            k = (s["mercadinho_id"], s["produto_codigo"])
            total[k] = total.get(k, 0) + liquido(s)
    async for t in db.transferencias.find({"destino_mercadinho_id": {"$in": list(mercadinhos)}, **SEM_SEPARACAO},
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


def _lotes_disponiveis(lotes: list[dict], reservado: dict[str, int], params: dict) -> tuple[list, list[dict]]:
    """([lote, situação, dias, quanto ainda dá para reservar] na ordem de saída, vencidos retidos pelo parâmetro)."""
    disponiveis, retidos = [], []
    for lote in sorted(lotes, key=ordem_fefo):
        sit, dias = situacao_validade(lote.get("validade"), params["prazo_alerta_validade_dias"])
        if sit == "vencido" and not params["usar_vencidos_central"]:
            retidos.append({"produto_codigo": lote["produto_codigo"], "validade": lote.get("validade"),
                            "quantidade": lote["quantidade"]})
            continue
        livre = max(0, lote["quantidade"] - reservado.get(lote["_id"], 0))
        if livre:
            disponiveis.append([lote, sit, dias, livre])
    return disponiveis, retidos


def _separar_dos_lotes(geracao_id: str, m: dict, e: dict, codigo: str, necessidade: int, disponiveis: list,
                       usuario: dict, agora: datetime) -> tuple[list[dict], int]:
    """Reserva do central o que der para o mercadinho (desconta de `disponiveis`). Devolve as separações e o que falta."""
    seps, atende = [], 0
    for d in disponiveis:
        if atende >= necessidade:
            break
        lote, sit, dias, livre = d
        q = min(necessidade - atende, livre)
        if q <= 0:
            continue
        d[3] -= q
        atende += q
        seps.append(marca_teste({
            "_id": str(uuid.uuid4()), "geracao_id": geracao_id, "situacao": "reservada",
            "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "prioritario": bool(m.get("prioritario")),
            "produto_codigo": codigo, "produto_nome": e.get("nome"), "codigo_barras": e.get("codigo_barras"),
            "lote_id": lote["_id"], "lote_numero": lote.get("numero") or 1, "validade": lote.get("validade"),
            "situacao_validade": sit, "dias_para_vencer": dias, "quantidade": q,
            "custo_unitario": lote["custo_unitario"],
            "criado_em": agora, "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
        }))
    return seps, necessidade - atende


async def _gerar(db, geracao_id: str, usuario: dict, modo: str = "planograma") -> dict:
    agora = datetime.now(timezone.utc)
    params = await ler_parametros()

    # 1. Substitui a lista anterior: cancela separações só reservadas (menos as transferências) e marca a geração antiga.
    canceladas = await db.separacoes.update_many(
        RESERVADA_DA_LISTA, {"$set": {"situacao": "cancelada", "cancelada_em": agora,
                                             "cancelada_por_geracao": geracao_id}})
    # lista anterior (para o resumo: o que entrou, mudou ou saiu)
    anterior = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    antes: dict[str, dict] = {}
    if anterior:
        async for i in db.itens_compra.find({"geracao_id": anterior["_id"]}, {"produto_codigo": 1, "produto_nome": 1, "quantidade": 1}):
            a = antes.setdefault(i["produto_codigo"], {"codigo": i["produto_codigo"], "nome": i.get("produto_nome"), "quantidade": 0})
            a["quantidade"] += i["quantidade"]
    await db.geracoes_lista.update_many({"ativa": True}, {"$set": {"ativa": False, "substituida_em": agora}})
    # o que não foi buscado (a comprar, não encontrado ou não comprar) é recalculado na lista nova
    await db.itens_compra.update_many({"ativa": True, "situacao": {"$in": ["a_comprar", "nao_encontrado", "nao_comprar"]}},
                                      {"$set": {"ativa": False}})

    # 2. Necessidades por mercadinho e produto ativo.
    mercadinhos = {m["_id"]: m async for m in db.mercadinhos.find({"ativo": True})}
    necessidades: dict[str, list[dict]] = {}
    pendentes: dict[tuple, int] = {}
    async for s in db.separacoes.find({"situacao": {"$in": list(RESERVA_ATIVA)}}):
        k = (s["mercadinho_id"], s["produto_codigo"])
        pendentes[k] = pendentes.get(k, 0) + liquido(s)
    precos = {(p["mercadinho_id"], p["produto_codigo"]): p["preco_venda"]
              async for p in db.precos_mercadinho.find({"mercadinho_id": {"$in": list(mercadinhos)}})}
    enviados = await enviados_por_produto(mercadinhos)
    # quebras: produtos levados sem pagar nas ocorrências depois do último levantamento de cada mercadinho.
    # Desde 07/12/2026 (decisão do Marcone) só as ocorrências somam; as faltas do levantamento não entram mais.
    # Desde 27/12/2026 cada unidade levada conta até ser reposta, e o que fica de fora sai na lista com o motivo.
    estoques = [e async for e in db.estoque_mercadinho.find({"ativo": True, "mercadinho_id": {"$in": list(mercadinhos)}})]
    de_ocorrencias, fora, nomes_ocorrencia = await quebras_ocorrencias(
        db, mercadinhos, {(e["mercadinho_id"], e["produto_codigo"]): e.get("estoque_desejado") for e in estoques})
    no_planograma = {(e["mercadinho_id"], e["produto_codigo"]) for e in estoques}
    fora += [{"mercadinho_id": mid, "produto_codigo": cod, "produto_nome": nomes_ocorrencia.get(cod), "quantidade": q,
              "motivo": "fora_planograma"}
             for (mid, cod), q in de_ocorrencias.items() if (mid, cod) not in no_planograma]
    linhas = []
    for e in estoques:
        m = mercadinhos[e["mercadinho_id"]]
        # necessidade = "Quantidade" do picklist do TouchPay (desejada − atual), menos o que já foi mandado depois dele
        q_ocorr = de_ocorrencias.get((m["_id"], e["produto_codigo"]), 0)
        desejada = e.get("estoque_desejado")
        fora_por = ("critico" if modo == "critico" and not no_critico(e)
                    else "par_zero" if desejada is not None and desejada <= 0 else None)
        if fora_por:
            if q_ocorr:
                fora.append({"mercadinho_id": m["_id"], "produto_codigo": e["produto_codigo"],
                             "produto_nome": e.get("nome"), "quantidade": q_ocorr, "motivo": fora_por})
            continue
        enviado = enviados.get((m["_id"], e["produto_codigo"]), 0)
        pend = pendentes.get((m["_id"], e["produto_codigo"]), 0)
        # 13/12/2026 (Marcone): as quebras mostram que o estoque do planograma está a mais; o estoque considerado é
        # o menor entre o do planograma e (desejada − quebras). Assim a quantidade é o maior entre o pedido do
        # planograma e as quebras, sem passar da desejada. Ex.: desejada 10, planograma 5, quebras 7 -> 7.
        # 27/12/2026: o já enviado desconta só do pedido; as quebras já vêm sem o que foi reposto depois delas.
        limite = desejada if desejada is not None else math.inf
        do_planograma = max(0, math.ceil(min(e.get("quantidade_pedida") or 0, limite) - enviado - pend - 1e-9))
        nec = max(do_planograma, math.ceil(min(q_ocorr, limite) - 1e-9))
        if nec <= 0:
            continue
        # quebra que de fato entrou: o que ela acrescentou além do pedido do planograma
        quebra = q_ocorr = nec - do_planograma
        # preço de venda: tabela de preços do mercadinho; senão o do planograma; senão o cadastro geral.
        # compra = venda x percentual dos parâmetros
        e["preco_venda"] = precos.get((m["_id"], e["produto_codigo"])) or e.get("preco_planograma")
        e["quebra"] = quebra
        e["quebra_ocorrencia"] = q_ocorr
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

    # 2b. Transferência com pausa no central (08/12/2026): envio obrigatório ao prioritário, antes dos lotes;
    #     o que ele não precisa vira troca (leva tudo, traz do prioritário o mesmo produto para o central).
    seps_pausa = await separacoes_das_pausas(db, necessidades, mercadinhos, geracao_id, usuario, agora)

    # 3. Disponível no central, por lote (um lote por validade, 07/12/2026), descontando reservas ativas.
    #    Sai primeiro o lote que vence antes; o vencido sai se o parâmetro deixar (13/12/2026), avisado na separação.
    reservado: dict[str, int] = {}
    async for s in db.separacoes.find({"situacao": {"$in": list(RESERVA_ATIVA)}}):
        reservado[s["lote_id"]] = reservado.get(s["lote_id"], 0) + s["quantidade"]
    lotes: dict[str, list] = {}
    async for l in db.lotes_central.find({"produto_codigo": {"$in": list(necessidades)}, "quantidade": {"$gt": 0}}):
        lotes.setdefault(l["produto_codigo"], []).append(l)

    separacoes, itens, vencidos_retidos = [], [], []
    for codigo, lista in necessidades.items():
        # prioritário primeiro; depois maior necessidade; empate pelo nome
        lista.sort(key=lambda n: (not n["mercadinho"].get("prioritario"), -n["necessidade"], n["mercadinho"]["nome"]))
        disponiveis, retidos = _lotes_disponiveis(lotes.get(codigo, []), reservado, params)
        vencidos_retidos += retidos
        destinos_compra = []
        for n in lista:
            e, m = n["estoque"], n["mercadinho"]
            seps, falta = _separar_dos_lotes(geracao_id, m, e, codigo, n["necessidade"], disponiveis, usuario, agora)
            separacoes += seps
            if falta > 0:
                destinos_compra.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"],
                                        "prioritario": bool(m.get("prioritario")), "quantidade": falta,
                                        "preco_compra": n["preco_compra"], "preco_venda": e.get("preco_venda"),
                                        "quebra": e.get("quebra", 0), "quebra_ocorrencia": e.get("quebra_ocorrencia", 0)})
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

    await _nomes_do_que_ficou_fora(db, fora, mercadinhos)
    separacoes = seps_pausa + separacoes
    if separacoes:
        await db.separacoes.insert_many(separacoes)
    if itens:
        await db.itens_compra.insert_many(itens)
    # estoque central no crítico ou abaixo: entra direto para o central, comprando até o estoque ideal (05/12/2026)
    para_central = await itens_central_na_lista(db, await necessidade_central(db), geracao_id, agora)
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
        "produtos_estoque_critico_central": para_central,
        "unidades_quebra": sum(n["estoque"].get("quebra", 0) for lista in necessidades.values() for n in lista),
        "unidades_quebra_ocorrencia": sum(n["estoque"].get("quebra_ocorrencia", 0) for lista in necessidades.values() for n in lista),
        "unidades_ocorrencia_fora": sum(f["quantidade"] for f in fora),
        "itens_para_comprar": len(itens), "unidades_para_comprar": sum(i["quantidade"] for i in itens),
        "separacoes": len(separacoes), "unidades_do_central": sum(s["quantidade"] for s in separacoes),
        "pausas_enviadas": len(seps_pausa), "unidades_pausa": sum(s["quantidade"] for s in seps_pausa),
        "unidades_troca": sum(s["troca"] for s in seps_pausa),
        "separacoes_anteriores_canceladas": canceladas.modified_count, "vencidos_retidos": len(vencidos_retidos),
        "vencidos_produtos": len({s["produto_codigo"] for s in separacoes if s.get("situacao_validade") == "vencido"}),
        "vencidos_unidades": sum(s["quantidade"] for s in separacoes if s.get("situacao_validade") == "vencido"),
    }
    geracao = marca_teste({
        "_id": geracao_id, "ativa": True, "data": agora, "funcionario_id": usuario["_id"],
        "funcionario_nome": usuario["nome"], "resumo": resumo, "modo": modo, "modo_nome": MODOS[modo], "vencidos_retidos": vencidos_retidos,
        "prazo_alerta_dias": params["prazo_alerta_validade_dias"], "mudancas": mudancas, "ocorrencias_fora": fora,
    })
    await db.geracoes_lista.insert_one(geracao)
    await registrar("lista_compra_gerada", usuario, "geracao_lista", geracao_id, resumo)
    return await _montar(db, geracao)


async def _nomes_do_que_ficou_fora(db, fora: list[dict], mercadinhos: dict[str, dict]) -> None:
    """Completa o nome do mercadinho e do produto nas quebras de ocorrências que não entraram na lista e ordena."""
    codigos = list({f["produto_codigo"] for f in fora if not f.get("produto_nome")})
    nomes: dict[str, str] = {}
    if codigos:
        for colecao, campo in ((db.produtos, "codigo"), (db.produtos_central, "produto_codigo")):
            async for p in colecao.find({campo: {"$in": codigos}}, {campo: 1, "nome": 1}):
                nomes[p[campo]] = p.get("nome") or nomes.get(p[campo])
    for f in fora:
        f["mercadinho_nome"] = mercadinhos[f["mercadinho_id"]]["nome"]
        f["produto_nome"] = f.get("produto_nome") or nomes.get(f["produto_codigo"]) or f["produto_codigo"]
    fora.sort(key=lambda f: (f["mercadinho_nome"], f["produto_nome"]))


async def _para_transferir_pela_validade(db, prazo: int) -> dict:
    """Produtos dos mercadinhos perto de vencer (ainda não vencidos) que outro mercadinho pede: são os que a tela
    Validade e transferências sugere transferir. (O central perto de vencer já sai pela separação, com a validade
    em destaque, e não entra aqui para não contar duas vezes.)"""
    pedem: dict[str, set] = {}
    async for e in db.estoque_mercadinho.find({"ativo": True, "quantidade_pedida": {"$gt": 0}}, {"produto_codigo": 1, "mercadinho_id": 1}):
        pedem.setdefault(e["produto_codigo"], set()).add(e["mercadinho_id"])
    produtos, unidades = set(), 0
    prazos = await prazos_transferencia(db)
    async for v in registros_validade(so_com_quantidade=True):
        if situacao_validade(v.get("validade"), prazos.get(v["produto_codigo"], prazo))[0] == "alerta" and pedem.get(v["produto_codigo"], set()) - {v["mercadinho_id"]}:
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
    return {"geracao": saida(dict(geracao)), "itens_compra": itens, "separacoes": list(por_merc.values()),
            "evolucao": await evolucao(db, gid)}


@router.get("/atual")
async def atual(_: dict = Depends(pode)):
    db = get_db()
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    if not g:
        return {"geracao": None, "itens_compra": [], "separacoes": []}
    return await _montar(db, g)


async def evolucao(db, geracao_id: str) -> dict:
    """O que da lista já andou: item do Comprar no mercado que saiu de "A comprar" (Indo buscar, Peguei, Não
    encontrado, Não comprar, finalizado) e separação do central que já foi separada ou enviada."""
    compra = await db.itens_compra.count_documents({"geracao_id": geracao_id, "situacao": {"$ne": "a_comprar"}})
    separacao = await db.separacoes.count_documents({"geracao_id": geracao_id, "origem": {"$ne": "compra"},
                                                     "situacao": {"$in": ["separada", *JA_ENVIADA]}})
    return {"compra": compra, "separacao": separacao}


class IncluirFora(BaseModel):
    geracao_id: str
    mercadinho_id: str
    produto_codigo: str
    motivo: str


@router.post("/ocorrencias-fora/incluir")
async def incluir_ocorrencia_fora(dados: IncluirFora, usuario: dict = Depends(pode)):
    """Botão "Incluir na lista" do aviso de ocorrências que ficaram fora (Marcone, 27/12/2026). Segue a mesma ordem
    da lista: o estoque central atende primeiro e o que faltar vai para o Comprar no mercado."""
    db = get_db()
    dono = str(uuid.uuid4())
    await _lock(db, dono)  # não deixa gerar outra lista (nem reservar o mesmo saldo) no meio
    try:
        return await _incluir_fora(db, dados, usuario)
    finally:
        await db.travas.delete_one({"_id": "gerar_lista", "dono": dono})


async def _incluir_fora(db, dados: IncluirFora, usuario: dict) -> dict:
    from .compras import _avisar
    agora = datetime.now(timezone.utc)
    mid, codigo = dados.mercadinho_id, dados.produto_codigo
    g = await db.geracoes_lista.find_one({"_id": dados.geracao_id, "ativa": True})
    if not g:
        raise HTTPException(409, "Esta lista já foi substituída. Atualize a tela.")
    pos = next((n for n, f in enumerate(g.get("ocorrencias_fora") or [])
                if (f["mercadinho_id"], f["produto_codigo"], f["motivo"]) == (mid, codigo, dados.motivo)), None)
    if pos is None:
        raise HTTPException(404, "Produto não encontrado no aviso desta lista.")
    fora = g["ocorrencias_fora"][pos]
    if fora.get("incluida_em"):
        raise HTTPException(409, "Este produto já foi incluído na lista.")
    m = await db.mercadinhos.find_one({"_id": mid, "ativo": True})
    if not m:
        raise HTTPException(422, "Este mercadinho não está mais ativo.")

    params = await ler_parametros()
    e = await db.estoque_mercadinho.find_one({"mercadinho_id": mid, "produto_codigo": codigo}) or {}
    produto = await db.produtos.find_one({"codigo": codigo}) or {}
    central = await db.produtos_central.find_one({"produto_codigo": codigo}) or {}
    preco = await db.precos_mercadinho.find_one({"mercadinho_id": mid, "produto_codigo": codigo}) or {}
    venda = next((v for v in (preco.get("preco_venda"), e.get("preco_planograma"), produto.get("preco_venda"),
                              central.get("preco_venda")) if v is not None), None)
    compra, _ = custo_de_compra(None, venda, params["percentual_custo"])
    ref = {"nome": e.get("nome") or fora["produto_nome"],
           "codigo_barras": e.get("codigo_barras") or produto.get("codigo_barras") or central.get("codigo_barras"),
           "categoria": e.get("categoria") or produto.get("categoria") or central.get("categoria")}

    reservado: dict[str, int] = {}
    async for s in db.separacoes.find({"produto_codigo": codigo, "situacao": {"$in": list(RESERVA_ATIVA)}}):
        reservado[s["lote_id"]] = reservado.get(s["lote_id"], 0) + s["quantidade"]
    lotes = [l async for l in db.lotes_central.find({"produto_codigo": codigo, "quantidade": {"$gt": 0}})]
    disponiveis, _ = _lotes_disponiveis(lotes, reservado, params)
    seps, falta = _separar_dos_lotes(g["_id"], m, ref, codigo, fora["quantidade"], disponiveis, usuario, agora)
    if seps:
        await db.separacoes.insert_many(seps)
    if falta > 0:
        destino = {"mercadinho_id": mid, "mercadinho_nome": m["nome"], "prioritario": bool(m.get("prioritario")),
                   "quantidade": falta, "preco_compra": compra, "preco_venda": venda,
                   "quebra": falta, "quebra_ocorrencia": falta}
        await _avisar(await _somar_na_compra(db, g["_id"], codigo, ref, destino, agora))
    await db.geracoes_lista.update_one({"_id": g["_id"]}, {"$set": {
        f"ocorrencias_fora.{pos}.incluida_em": agora, f"ocorrencias_fora.{pos}.incluida_por_nome": usuario["nome"],
        f"ocorrencias_fora.{pos}.do_central": fora["quantidade"] - falta, f"ocorrencias_fora.{pos}.para_comprar": falta}})
    await registrar("ocorrencia_incluida_na_lista", usuario, "geracao_lista", g["_id"],
                    {"mercadinho": m["nome"], "produto": codigo, "motivo": dados.motivo,
                     "do_central": fora["quantidade"] - falta, "para_comprar": falta})
    return await _montar(db, await db.geracoes_lista.find_one({"_id": g["_id"]}))


async def _somar_na_compra(db, geracao_id: str, codigo: str, ref: dict, destino: dict, agora: datetime) -> dict:
    """Soma o destino no item "A comprar" do produto; se não houver (ou alguém já estiver buscando), cria outro item."""
    item = await db.itens_compra.find_one({"geracao_id": geracao_id, "ativa": True, "situacao": "a_comprar",
                                           "produto_codigo": codigo, "destinos.0": {"$exists": True}})
    if item:
        destinos = [dict(d) for d in item["destinos"]]
        igual = next((d for d in destinos if d["mercadinho_id"] == destino["mercadinho_id"]), None)
        if igual:
            for campo in ("quantidade", "quebra", "quebra_ocorrencia"):
                igual[campo] = (igual.get(campo) or 0) + destino[campo]
        else:
            destinos.append(destino)
        muda = {"destinos": destinos, "quantidade": item["quantidade"] + destino["quantidade"]}
        for campo in ("preco_compra", "preco_venda"):
            valores = [v for v in (item.get(campo), destino[campo]) if v is not None]
            muda[campo] = max(valores) if valores else None
        r = await db.itens_compra.update_one({"_id": item["_id"], "ativa": True, "situacao": "a_comprar",
                                              "quantidade": item["quantidade"], "destinos": item["destinos"]}, {"$set": muda})
        if r.modified_count:
            return {**item, **muda}
    novo = marca_teste({
        "_id": str(uuid.uuid4()), "geracao_id": geracao_id, "ativa": True, "situacao": "a_comprar",
        "produto_codigo": codigo, "produto_nome": ref["nome"], "codigo_barras": ref["codigo_barras"],
        "categoria": ref["categoria"], "preco_compra": destino["preco_compra"], "preco_venda": destino["preco_venda"],
        "quantidade": destino["quantidade"], "destinos": [destino], "criado_em": agora})
    await db.itens_compra.insert_one(novo)
    return novo


@router.delete("/atual")
async def excluir(usuario: dict = Depends(pode)):
    """Botão "Excluir lista" (13/12/2026): apaga a lista de compra gerada e os produtos a separar do central
    (separações reservadas, cujo saldo volta a ficar livre), para gerar outra (ex.: pelo planograma).
    Só vale enquanto a lista não teve nenhuma evolução no Comprar no mercado nem na Separação (Marcone, 13/12)."""
    db = get_db()
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    if not g:
        raise HTTPException(404, "Não há lista gerada para excluir.")
    ev = await evolucao(db, g["_id"])
    if ev["compra"] or ev["separacao"]:
        partes = []
        if ev["compra"]:
            partes.append(f"{ev['compra']} item(ns) já andaram no Comprar no mercado")
        if ev["separacao"]:
            partes.append(f"{ev['separacao']} produto(s) já foram separados ou enviados")
        raise HTTPException(409, "Não dá para excluir: a lista já começou a andar (" + " e ".join(partes) + "). "
                                 "O Excluir lista só funciona antes de qualquer movimento na compra ou na separação.")
    agora = datetime.now(timezone.utc)
    itens = [i async for i in db.itens_compra.find({"geracao_id": g["_id"], "ativa": True})]
    if itens:
        await db.itens_compra.update_many({"_id": {"$in": [i["_id"] for i in itens]}}, {"$set": {
            "ativa": False, "excluido_em": agora, "excluido_por_nome": usuario["nome"]}})
    reservas = await db.separacoes.update_many({"geracao_id": g["_id"], "situacao": "reservada"}, {"$set": {
        "situacao": "cancelada", "cancelada_em": agora, "cancelada_por": "Excluir lista"}})
    await db.geracoes_lista.update_many({"ativa": True}, {"$set": {
        "ativa": False, "excluida_em": agora, "excluida_por_id": usuario["_id"], "excluida_por_nome": usuario["nome"]}})
    from .compras import _avisar  # quem estiver com o Comprar no mercado aberto vê os itens sumirem na hora
    for i in itens:
        await _avisar({**i, "ativa": False})
    res = {"itens_compra_excluidos": len(itens), "separacoes_canceladas": reservas.modified_count}
    await registrar("lista_compra_excluida", usuario, "geracao_lista", g["_id"], res)
    return res


@router.get("/geracoes")
async def geracoes(_: dict = Depends(pode)):
    cur = get_db().geracoes_lista.find({}, {"vencidos_retidos": 0}).sort("data", -1).limit(30)
    return [saida(g) async for g in cur]
