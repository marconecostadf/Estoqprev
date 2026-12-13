"""Levantamento de quebras do estoque central (antes "Acerto de estoque").

Regras combinadas com o Marcone:
- 30/11/2026: vale só para o estoque central e é separado da Conferência física (não é contagem cega);
  o saldo só muda quando o levantamento é CONCLUÍDO (fechado); no central não é preciso motivo
  (no histórico aparece "Acerto: para mais" ou "Acerto: para menos");
- 03/12/2026: passou a se chamar "Levantamento de quebras" e substitui o Acerto de estoque. A lista já abre
  com a quantidade editável (começa no saldo) e os botões − e +; tem 3 abas: "Todos os produtos" (sem
  diferença), "Menor" (contou menos que o saldo) e "Maior" (contou mais). Ao mudar a quantidade o produto vai
  para a aba certa. O que foi mexido é salvo ao sair da tela (vários produtos de uma vez).

- 03/12/2026 (pedido revisado): o levantamento tem a escolha do local: um mercadinho ou o Estoque central.
  Só o central tem o saldo ajustado ao concluir; no mercadinho o levantamento só registra (o estoque dele é a
  cópia do TouchPay; a quantidade do sistema é a "Qtd. Atual" do último picklist, como na Conferência física).
- Abatimento pelas ocorrências: os produtos que entram numa ocorrência (o que a pessoa levou sem pagar) abatem
  a falta ("Menor") do levantamento mais recente do MESMO mercadinho; o que sobrar abate do levantamento
  anterior, e assim por diante. É calculado na hora: se a ocorrência for alterada ou descartada, ou o orçamento
  cancelado, o abatimento acompanha.

A diferença de cada produto é a quantidade informada menos o saldo no momento em que o produto foi salvo.
Assim, uma entrada ou um envio feitos entre salvar e concluir não são apagados pelo levantamento.
- 08/12/2026: cada operador abre o SEU levantamento (antes era um aberto por local, compartilhado). Ao abrir, ele
  aparece "em andamento" para todos, com o nome de quem abriu. Só quem abriu mexe, conclui ou cancela (o
  administrador também pode cancelar o de outro, para limpar um esquecido); os outros só veem. Um operador tem
  no máximo um aberto por local. ASSUMIDO: um produto já lançado (com quebra) no levantamento aberto de outro
  operador do mesmo local não pode ser lançado de novo, para a quebra não ser contada duas vezes.
Nomes internos (acertos, acerto_itens, permissão acerto_estoque) mantidos
para não perder os dados já gravados.
"""
import re
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..calculos import custo_de_compra
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..validades_mercadinho import registros_validade
from ..security import exige
from ..verificacao import cruzar
from ..util import saida
from ..reservas_central import acertar_reservas
from .central import LOCAL as LOCAL_CENTRAL, entrar_no_central, ordem_fefo, sair_por_validade
from .parametros import ler_parametros

router = APIRouter(prefix="/acertos", tags=["acerto de estoque"])
pode = exige("acerto_estoque")


class ItemAcerto(BaseModel):
    """Um produto mexido na tela. Desde 04/12/2026 a tela manda a `diferenca` (a quebra digitada: negativa no −,
    positiva no +; 0 desfaz). `quantidade` (o que foi contado) continua aceita."""
    produto_codigo: str
    quantidade: int | None = Field(default=None, ge=0)
    diferenca: int | None = None


class ItensAcerto(BaseModel):
    itens: list[ItemAcerto] = Field(min_length=1)


class NovoLevantamento(BaseModel):
    local: Literal["central", "mercadinho"] = "central"
    mercadinho_id: str | None = None


ABERTOS = ["aberto", "fechando"]


def _local(a: dict) -> str:
    return a.get("local") or "central"  # os acertos antigos são todos do central


def _filtro_local(a: dict) -> dict:
    if _local(a) == "central":
        return {"local": {"$in": [None, "central"]}}
    return {"local": "mercadinho", "mercadinho_id": a["mercadinho_id"]}


def nome_local(a: dict) -> str:
    return LOCAL_CENTRAL if _local(a) == "central" else a.get("mercadinho_nome") or "Mercadinho"


async def _acerto(aid: str, aberto: bool = False) -> dict:
    a = await get_db().acertos.find_one({"_id": aid})
    if not a:
        raise HTTPException(404, "Levantamento não encontrado.")
    if aberto and a["situacao"] != "aberto":
        textos = {"fechando": "está sendo concluído", "fechado": "já foi concluído", "cancelado": "foi cancelado"}
        raise HTTPException(409, f"Este levantamento {textos.get(a['situacao'], 'não está aberto')}.")
    return a


def _eh_dono(a: dict, usuario: dict) -> bool:
    return a.get("criado_por_id") == usuario["_id"]


async def _meu_aberto(aid: str, usuario: dict) -> dict:
    """O levantamento aberto, desde que seja de quem está mexendo."""
    a = await _acerto(aid, aberto=True)
    if not _eh_dono(a, usuario):
        raise HTTPException(403, f"Este levantamento é de {a.get('criado_por_nome') or 'outro operador'}. "
                                 "Abra o seu para lançar as quebras.")
    return a


async def _lancados_por_outros(a: dict) -> dict[str, dict]:
    """{produto: levantamento} dos produtos com quebra salva nos levantamentos abertos de OUTROS operadores do
    mesmo local."""
    db = get_db()
    outros = {o["_id"]: o async for o in db.acertos.find({**_filtro_local(a), "situacao": {"$in": ABERTOS},
                                                          "_id": {"$ne": a["_id"]}})}
    if not outros:
        return {}
    res: dict[str, dict] = {}
    async for i in db.acerto_itens.find({"acerto_id": {"$in": list(outros)}, "diferenca": {"$ne": 0}}):
        o = outros[i["acerto_id"]]
        res[i["produto_codigo"]] = {"numero": o["numero"], "criado_por_nome": o.get("criado_por_nome")}
    return res


async def _produtos_do_central() -> dict[str, dict]:
    """Produtos do central: os do cadastro do central (planograma) e os que têm saldo, com o saldo atual."""
    db = get_db()
    res: dict[str, dict] = {}
    async for p in db.produtos_central.find({"ativo": {"$ne": False}}):
        res[p["produto_codigo"]] = {"produto_codigo": p["produto_codigo"], "produto_nome": p.get("nome"), "saldo": 0}
    async for lote in db.lotes_central.find({"quantidade": {"$gt": 0}}):
        d = res.setdefault(lote["produto_codigo"], {"produto_codigo": lote["produto_codigo"],
                                                    "produto_nome": lote.get("produto_nome"), "saldo": 0})
        d["saldo"] += lote["quantidade"]
        d["produto_nome"] = d["produto_nome"] or lote.get("produto_nome")
    if res:
        async for p in db.produtos.find({"codigo": {"$in": list(res)}}):
            d = res[p["codigo"]]
            d["produto_nome"] = d["produto_nome"] or p.get("nome")
            d["codigo_barras"] = p.get("codigo_barras")
    return res


async def _saldo(codigo: str) -> int:
    total = 0
    async for lote in get_db().lotes_central.find({"produto_codigo": codigo, "quantidade": {"$gt": 0}}):
        total += lote["quantidade"]
    return total


async def _produtos_do_mercadinho(mid: str) -> dict[str, dict]:
    """Produtos ativos do mercadinho com a quantidade do sistema: a do último picklist ("Qtd. Atual"); na falta,
    a soma do "Produtos a vencer"; sem nenhuma, 0."""
    db = get_db()
    res: dict[str, dict] = {}
    async for e in db.estoque_mercadinho.find({"mercadinho_id": mid, "ativo": True}):
        res[e["produto_codigo"]] = {"produto_codigo": e["produto_codigo"], "produto_nome": e.get("nome"),
                                    "codigo_barras": e.get("codigo_barras"), "saldo": e.get("estoque_local")}
    async for v in registros_validade(mid):
        d = res.setdefault(v["produto_codigo"], {"produto_codigo": v["produto_codigo"], "produto_nome": v.get("nome"),
                                                 "codigo_barras": None, "saldo": None, "_vencer": 0})
        if "_vencer" in d:
            d["_vencer"] += v.get("quantidade") or 0
    for d in res.values():
        vencer = d.pop("_vencer", None)
        if d["saldo"] is None:
            d["saldo"] = vencer or 0
    faltam = [c for c, d in res.items() if not d["produto_nome"] or not d["codigo_barras"]]
    if faltam:
        async for p in db.produtos.find({"codigo": {"$in": faltam}}):
            d = res[p["codigo"]]
            d["produto_nome"] = d["produto_nome"] or p.get("nome")
            d["codigo_barras"] = d["codigo_barras"] or p.get("codigo_barras")
    return res


async def _produtos_do_local(a: dict) -> dict[str, dict]:
    return await _produtos_do_central() if _local(a) == "central" else await _produtos_do_mercadinho(a["mercadinho_id"])


async def _saldo_local(a: dict, codigo: str) -> int:
    if _local(a) == "central":
        return await _saldo(codigo)
    p = (await _produtos_do_mercadinho(a["mercadinho_id"])).get(codigo)
    return p["saldo"] if p else 0


async def abatimentos(mercadinho_id: str) -> dict[str, int]:
    """{item do levantamento: unidades achadas em ocorrências} para os levantamentos do mercadinho.

    Desde 07/12/2026 usa o mesmo cruzamento do "verificado" das ocorrências (app.verificacao): a contagem só acha
    o que a ocorrência registrou ANTES dela, e cada falta é usada uma vez, do levantamento mais antigo ao mais novo."""
    return (await cruzar(get_db(), mercadinho_id))[0]


def aba_de(diferenca: int | None) -> str:
    if diferenca is None or diferenca == 0:
        return "todos"
    return "menor" if diferenca < 0 else "maior"


async def montar(a: dict, usuario: dict | None = None) -> dict:
    """Todos os produtos do local com a aba de cada um. Aberto: inclui os ainda não mexidos (quantidade começa
    no saldo). Fechado/cancelado: só os que foram salvos. No mercadinho, a falta mostra o que já foi achado em
    ocorrências."""
    db = get_db()
    achados = await abatimentos(a["mercadinho_id"]) if _local(a) == "mercadinho" else {}
    salvos = [saida(i) async for i in db.acerto_itens.find({"acerto_id": a["_id"]})]
    por_codigo = {i["produto_codigo"]: i for i in salvos}
    produtos: list[dict] = []
    for i in salvos:
        d = {**i, "saldo": i["saldo_ao_salvar"], "salvo": True, "aba": aba_de(i["diferenca"])}
        if d["aba"] == "menor":
            d["achado_ocorrencia"] = achados.get(i["id"], 0)
            d["quebra_restante"] = -i["diferenca"] - d["achado_ocorrencia"]
        produtos.append(d)
    if a["situacao"] == "aberto":
        for c, p in (await _produtos_do_local(a)).items():
            if c not in por_codigo:
                produtos.append({**p, "quantidade": p["saldo"], "diferenca": 0, "salvo": False, "aba": "todos"})
        outros = await _lancados_por_outros(a)
        for p in produtos:
            if p["produto_codigo"] in outros and not p.get("diferenca"):
                p["em_outro"] = outros[p["produto_codigo"]]
    produtos.sort(key=lambda p: (p.get("produto_nome") or "").lower())
    menor = [p for p in produtos if p["aba"] == "menor"]
    maior = [p for p in produtos if p["aba"] == "maior"]
    anterior = await db.acertos.find_one({**_filtro_local(a), "situacao": "fechado", "_id": {"$ne": a["_id"]},
                                          "fechado_em": {"$lt": a.get("criado_em")}}, sort=[("fechado_em", -1)])
    return {
        "acerto": saida(dict(a)) | {"local": _local(a), "local_nome": nome_local(a),
                                    "meu": bool(usuario) and _eh_dono(a, usuario)}, "produtos": produtos,
        "ultima_contagem": anterior["fechado_em"] if anterior else None,
        "resumo": {
            "salvos": len(salvos), "todos": len(produtos) - len(menor) - len(maior),
            "menor": len(menor), "maior": len(maior),
            "para_menos": -sum(p["diferenca"] for p in menor), "para_mais": sum(p["diferenca"] for p in maior),
            "achado_ocorrencia": sum(p.get("achado_ocorrencia", 0) for p in menor),
        },
    }


@router.get("")
async def listar(usuario: dict = Depends(pode)):
    """Os locais (Estoque central e mercadinhos ativos), cada um com o levantamento aberto de quem pede (`aberto`),
    os abertos de todos (`em_andamento`) e a data da última contagem; os em andamento de todos os locais e os
    últimos concluídos."""
    db = get_db()
    locais = [{"local": "central", "mercadinho_id": None, "nome": LOCAL_CENTRAL}]
    async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1):
        locais.append({"local": "mercadinho", "mercadinho_id": m["_id"], "nome": m["nome"]})
    for l in locais:
        f = _filtro_local(l)
        abertos = [saida(a) | {"meu": _eh_dono(a, usuario)}
                   async for a in db.acertos.find({**f, "situacao": {"$in": ABERTOS}}).sort("criado_em", 1)]
        ultimo = await db.acertos.find_one({**f, "situacao": "fechado"}, sort=[("fechado_em", -1)])
        l["em_andamento"] = abertos
        l["aberto"] = next((a for a in abertos if a["meu"]), None)
        l["ultima_contagem"] = ultimo["fechado_em"] if ultimo else None
    fechados = [saida(a) | {"local_nome": nome_local(a)}
                async for a in db.acertos.find({"situacao": "fechado"}).sort("fechado_em", -1).limit(20)]
    em_andamento = [a | {"local_nome": l["nome"]} for l in locais for a in l["em_andamento"]]
    return {"locais": locais, "em_andamento": em_andamento, "fechados": fechados}


@router.post("", status_code=201)
async def criar(dados: NovoLevantamento | None = None, usuario: dict = Depends(pode)):
    db = get_db()
    dados = dados or NovoLevantamento()
    doc = {"local": dados.local, "mercadinho_id": None, "mercadinho_nome": None}
    if dados.local == "mercadinho":
        m = await db.mercadinhos.find_one({"_id": dados.mercadinho_id, "ativo": True}) if dados.mercadinho_id else None
        if not m:
            raise HTTPException(422, "Escolha um mercadinho ativo.")
        doc.update(mercadinho_id=m["_id"], mercadinho_nome=m["nome"])
    if await db.acertos.find_one({**_filtro_local(doc), "situacao": {"$in": ABERTOS}, "criado_por_id": usuario["_id"]}):
        raise HTTPException(409, f"Você já tem um levantamento em andamento em {nome_local(doc)}. Continue o seu ou cancele-o.")
    ultimo = await db.acertos.find_one({}, sort=[("numero", -1)])
    a = marca_teste({
        **doc, "_id": str(uuid.uuid4()), "numero": (ultimo or {}).get("numero", 0) + 1, "situacao": "aberto",
        "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"],
    })
    await db.acertos.insert_one(a)
    await registrar("acerto_aberto", usuario, "acerto", a["_id"], {"numero": a["numero"], "local": nome_local(a)})
    return await montar(a, usuario)


@router.get("/{aid}")
async def ver(aid: str, usuario: dict = Depends(pode)):
    return await montar(await _acerto(aid), usuario)


@router.get("/{aid}/buscar")
async def buscar(aid: str, busca: str, usuario: dict = Depends(pode)):
    """Acha um produto do cadastro geral para incluir no levantamento (por nome, código ou código de barras)."""
    a = await _meu_aberto(aid, usuario)
    termo = busca.strip()
    if len(termo) < 2:
        return []
    rx = {"$regex": re.escape(termo), "$options": "i"}
    db = get_db()
    res = []
    async for p in db.produtos.find({"$or": [{"nome": rx}, {"codigo": rx}, {"codigo_barras": rx}]}).sort("nome", 1).limit(20):
        res.append({"produto_codigo": p["codigo"], "produto_nome": p.get("nome"),
                    "codigo_barras": p.get("codigo_barras"), "saldo": await _saldo_local(a, p["codigo"])})
    return res


@router.put("/{aid}/itens")
async def salvar_itens(aid: str, dados: ItensAcerto, usuario: dict = Depends(pode)):
    """Salva de uma vez as quantidades mexidas na tela (é chamado ao sair). O saldo ainda não muda."""
    a = await _meu_aberto(aid, usuario)
    db = get_db()
    agora = datetime.now(timezone.utc)
    ultimos = {i.produto_codigo.strip(): i for i in dados.itens}  # se repetir, vale o último
    if any(i.quantidade is None and i.diferenca is None for i in ultimos.values()):
        raise HTTPException(422, "Informe a quantidade da quebra.")
    do_local = await _produtos_do_local(a)
    cadastro = {p["codigo"]: p async for p in db.produtos.find({"codigo": {"$in": list(ultimos)}})}
    faltando = [c for c in ultimos if c not in do_local and c not in cadastro]
    if faltando:  # valida tudo antes de gravar
        raise HTTPException(422, f"Produto {', '.join(faltando)} não encontrado.")
    outros = await _lancados_por_outros(a)
    repetidos = [c for c, i in ultimos.items() if c in outros and (i.diferenca != 0 or i.quantidade is not None)]
    if repetidos:
        c = repetidos[0]
        nome = (do_local.get(c) or {}).get("produto_nome") or (cadastro.get(c) or {}).get("nome") or c
        o = outros[c]
        raise HTTPException(409, f"{nome} já foi lançado no levantamento nº {o['numero']} de {o['criado_por_nome']}. "
                                 "Nada foi salvo; tire esse produto e saia de novo.")
    for codigo, item in ultimos.items():
        local, produto = do_local.get(codigo) or {}, cadastro.get(codigo) or {}
        saldo = local.get("saldo") or 0
        if item.quantidade is None and saldo + item.diferenca < 0:
            nome = local.get("produto_nome") or produto.get("nome") or codigo
            raise HTTPException(422, f"{nome}: a quebra ({-item.diferenca}) é maior que o estoque ({saldo}).")
    for codigo, item in ultimos.items():
        local, produto = do_local.get(codigo) or {}, cadastro.get(codigo) or {}
        saldo = local.get("saldo") or 0
        if item.quantidade is None and item.diferenca == 0:  # desfez: volta para "Todos os produtos"
            await db.acerto_itens.delete_one({"acerto_id": aid, "produto_codigo": codigo})
            continue
        quantidade = item.quantidade if item.quantidade is not None else saldo + item.diferenca
        campos = {
            "produto_nome": local.get("produto_nome") or produto.get("nome"),
            "codigo_barras": local.get("codigo_barras") or produto.get("codigo_barras"),
            "saldo_ao_salvar": saldo, "quantidade": quantidade, "diferenca": quantidade - saldo,
            "conferido_por_id": usuario["_id"], "conferido_por_nome": usuario["nome"], "conferido_em": agora,
        }
        await db.acerto_itens.update_one(
            {"acerto_id": aid, "produto_codigo": codigo},
            {"$set": campos, "$setOnInsert": marca_teste({"_id": str(uuid.uuid4())})}, upsert=True)
    await db.acertos.update_one({"_id": aid}, {"$set": {"atualizado_em": agora}})
    return await montar(await _acerto(aid), usuario)


@router.delete("/{aid}/itens/{codigo}")
async def voltar_item(aid: str, codigo: str, usuario: dict = Depends(pode)):
    """Desfaz o que foi salvo do produto (ele volta ao saldo, na aba "Todos os produtos")."""
    await _meu_aberto(aid, usuario)
    await get_db().acerto_itens.delete_one({"acerto_id": aid, "produto_codigo": codigo})
    return await montar(await _acerto(aid), usuario)


async def _custo(codigo: str) -> float:
    """Custo para uma entrada: o do lote do produto; sem lote, o do cadastro (ou o percentual sobre a venda)."""
    db = get_db()
    lote = await db.lotes_central.find_one({"produto_codigo": codigo}, sort=[("atualizado_em", -1)])
    if lote and lote.get("custo_unitario"):
        return lote["custo_unitario"]
    produto = await db.produtos.find_one({"codigo": codigo}) or {}
    pct = (await ler_parametros())["percentual_custo"]
    return custo_de_compra(produto.get("preco_compra"), produto.get("preco_venda"), pct)[0] or 0


@router.post("/{aid}/fechar")
async def fechar(aid: str, usuario: dict = Depends(pode)):
    """Conclui o levantamento. No central, aplica no saldo a diferença de cada produto salvo; no mercadinho só
    registra (o ajuste do estoque dele é feito no TouchPay)."""
    a = await _meu_aberto(aid, usuario)
    db = get_db()
    itens = [i async for i in db.acerto_itens.find({"acerto_id": aid})]
    if not itens:
        raise HTTPException(422, "Mexa em pelo menos um produto antes de concluir o levantamento.")
    if _local(a) == "mercadinho":
        menos = -sum(i["diferenca"] for i in itens if i["diferenca"] < 0)
        mais = sum(i["diferenca"] for i in itens if i["diferenca"] > 0)
        r = await db.acertos.update_one({"_id": aid, "situacao": "aberto"}, {"$set": {
            "situacao": "fechado", "fechado_em": datetime.now(timezone.utc), "fechado_por_id": usuario["_id"],
            "fechado_por_nome": usuario["nome"], "ajustes": 0, "unidades_para_mais": mais, "unidades_para_menos": menos}})
        if not r.modified_count:
            raise HTTPException(409, "Este levantamento já está sendo concluído.")
        await registrar("acerto_fechado", usuario, "acerto", aid, {"numero": a["numero"], "local": nome_local(a),
                                                                  "conferidos": len(itens), "para_mais": mais, "para_menos": menos})
        return await montar(await _acerto(aid), usuario)
    r = await db.acertos.update_one({"_id": aid, "situacao": "aberto"}, {"$set": {"situacao": "fechando"}})
    if not r.modified_count:
        raise HTTPException(409, "Este levantamento já está sendo concluído.")
    motivo = f"Levantamento de quebras nº {a['numero']}"
    ajustes, mais, menos = 0, 0, 0
    try:
        for i in itens:
            if i.get("aplicado_em"):
                continue  # já aplicado numa tentativa anterior
            dif = i["diferenca"]
            aplicado = 0
            extra = {"acerto_id": aid, "acerto_item_id": i["_id"]}
            if dif < 0:
                # baixa pelo lote que vence primeiro, começando pelos vencidos (07/12/2026); nunca deixa negativo
                baixado = await sair_por_validade(usuario, i["produto_codigo"], -dif, "acerto_saida", motivo,
                                                  "Levantamento de quebras", extra)
                if baixado:
                    aplicado = -baixado
                    menos += baixado
                    await acertar_reservas(db, i["produto_codigo"], usuario)  # 13/12/2026: falta vai para a compra
            elif dif > 0:
                produto = await db.produtos.find_one({"codigo": i["produto_codigo"]}) or \
                    {"codigo": i["produto_codigo"], "nome": i["produto_nome"]}
                lotes = sorted([x async for x in db.lotes_central.find({"produto_codigo": i["produto_codigo"], "quantidade": {"$gt": 0}})],
                               key=ordem_fefo)
                lote = lotes[0] if lotes else None
                await entrar_no_central(usuario, produto, dif, lote.get("validade") if lote else None,
                                        await _custo(i["produto_codigo"]), motivo,
                                        tipo="acerto_entrada", origem="Levantamento de quebras", extra=extra)
                aplicado = dif
                mais += dif
            if aplicado:
                ajustes += 1
            await db.acerto_itens.update_one({"_id": i["_id"]}, {"$set": {
                "aplicado": aplicado, "aplicado_em": datetime.now(timezone.utc)}})
    except Exception:
        await db.acertos.update_one({"_id": aid}, {"$set": {"situacao": "aberto"}})
        raise
    agora = datetime.now(timezone.utc)
    await db.acertos.update_one({"_id": aid}, {"$set": {
        "situacao": "fechado", "fechado_em": agora, "fechado_por_id": usuario["_id"], "fechado_por_nome": usuario["nome"],
        "ajustes": ajustes, "unidades_para_mais": mais, "unidades_para_menos": menos}})
    await registrar("acerto_fechado", usuario, "acerto", aid, {"numero": a["numero"], "conferidos": len(itens),
                                                              "ajustes": ajustes, "para_mais": mais, "para_menos": menos})
    return await montar(await _acerto(aid), usuario)


@router.post("/{aid}/cancelar")
async def cancelar(aid: str, usuario: dict = Depends(pode)):
    """Descarta o levantamento aberto sem mexer no saldo. Só quem abriu ou o administrador."""
    a = await _acerto(aid, aberto=True)
    if not _eh_dono(a, usuario) and usuario.get("perfil_id") != PERFIL_ADMIN:
        raise HTTPException(403, f"Só {a.get('criado_por_nome') or 'quem abriu'} ou o administrador pode cancelar este levantamento.")
    await get_db().acertos.update_one({"_id": aid}, {"$set": {
        "situacao": "cancelado", "cancelado_em": datetime.now(timezone.utc), "cancelado_por_nome": usuario["nome"]}})
    await registrar("acerto_cancelado", usuario, "acerto", aid, {"numero": a["numero"]})
    return {"ok": True}
