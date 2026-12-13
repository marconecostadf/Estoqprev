"""Etapa 2.2 — Lista de compra compartilhada (uso no mercado), com atualização em tempo real.

Estados do item: a_comprar -> indo_buscar (mostra quem foi buscar) -> comprado. Dá para voltar um passo.
Atalhos (pedido de 03/12/2026): "Comprado" direto de "A comprar" (pula o "Indo buscar") e "Não encontrado"
(o item fica separado, com as mesmas ações, para o operador tentar em outro mercado).
Ao marcar comprado:
- a parte que atende a necessidade vai para os mercadinhos (prioritário primeiro) como entrega "enviada",
  que o mercadinho confere na Etapa 2.3 (recebimento) e que desconta a necessidade da próxima lista;
- o excedente entra no estoque central (lote do produto: soma, validade mais antiga, custo médio) com o custo real;
- item "direto para o central": tudo entra no central.
O custo real (valor pago ou, sem ele, o preço de compra calculado) fica sempre gravado.

07/12/2026: a quantidade comprada é livre. O que passar do pedido vai para onde o operador escolher: um mercadinho
(vira entrega no Recebimento dele) ou o estoque central, que NÃO entra no saldo na hora: vai para o Recebimento
estoque central, onde se confere e digita a validade. Item direto para o central e o Abastecimento do estoque
central também passam por lá. Situação nova `nao_comprar` (aba "Não comprar"). Peguei de item que outro operador
está indo buscar é barrado. Valor pago acima da compra prevista entra na lista "Acertar preço" (acertado no
outro sistema).

08/12/2026: Acertar preço já mostra o preço de venda calculado pelo preço de compra (venda = compra / percentual de
custo dos Parâmetros); o preço de compra pode ser editado e a venda é recalculada. Os dois ficam gravados no acerto
(o preço continua sendo lançado no outro sistema).
Finalizar compra passa a ser POR OPERADOR: cada um finaliza a sua compra. Os itens que ele comprou saem da lista e vão
para o Histórico de compras, com as transferências (entregas aos mercadinhos e o que foi para o estoque central) e os
abastecimentos do central que ele registrou. Na lista ficam só os itens não comprados, para conferência (voltam pelo
planograma na próxima lista); o que ele estava indo buscar volta para "A comprar". Os mercadinhos que receberam algo
nessa compra ganham a marca de finalização que conta as quebras (app/quebras.py). Se outro operador ainda tem compra
em andamento na lista, pede a confirmação "Deseja encerrar? O outro operador está ciente?".
"""
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..categorias import base_categorias, canonica
from ..quebras import corte, finalizacoes
from ..calculos import custo_de_compra, venda_pelo_percentual
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..security import exige, usuario_do_token
from ..tempo_real import canais
from ..util import dois_nomes, saida
from .central import sair_do_central
from .recebimento_central import criar_pendente, desfazer_pendente
from .parametros import ler_parametros

router = APIRouter(prefix="/compras", tags=["compras"])
pode = exige("compras")
CANAL = "compras"
DIAS_HISTORICO = 90  # o Histórico de compras guarda só os últimos 90 dias
ORDEM = {"a_comprar": 0, "nao_encontrado": 1, "indo_buscar": 2, "comprado": 3, "nao_comprar": 4}
PODE_COMPRAR = ("a_comprar", "indo_buscar", "nao_encontrado")
SEM_INDO = {"indo_buscar_por_id": "", "indo_buscar_por_nome": "", "indo_buscar_em": ""}
SEM_NAO_ENCONTRADO = {"nao_encontrado_por_id": "", "nao_encontrado_por_nome": "", "nao_encontrado_em": ""}


class Compra(BaseModel):
    quantidade_comprada: int | None = Field(default=None, gt=0)
    valor_real_unitario: float | None = Field(default=None, gt=0)
    validade: date | None = None
    sem_validade: bool = False
    de: str | None = None  # estado que a pessoa estava vendo; se mudou, 409 (evita pular dois passos)
    mercadinho_id: str | None = None  # Peguei com o filtro de mercadinho: compra só a parte dele
    destino_excedente: str | None = None  # quantidade a mais: "central" ou o id de um mercadinho


class Finalizar(BaseModel):
    outros_cientes: bool = False  # mais de um operador na compra: quem finaliza confirma que o outro está ciente


class PrecoAcertado(BaseModel):
    preco_compra: float | None = Field(default=None, gt=0)  # sem ele vale o valor pago na compra


class NovaQuantidade(BaseModel):
    quantidade: int = Field(gt=0)


class Abastecimento(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0)
    valor_unitario: float = Field(gt=0)


class ItemCentral(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0)


class DestinoFora(BaseModel):
    destino: str  # "central" ou o id de um mercadinho
    quantidade: int | None = Field(default=None, gt=0)  # com um destino só, vai tudo para ele


class ForaDaLista(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0)
    valor_unitario: float = Field(gt=0)
    destinos: list[DestinoFora] = Field(min_length=1)


class FinalizarOutro(BaseModel):
    operador_id: str
    justificativa: str = Field(min_length=1)


def _quem(item: dict) -> str:
    return item.get("comprado_por_nome") or item.get("indo_buscar_por_nome") or item.get("nao_encontrado_por_nome") \
        or "outra pessoa"


def _conferir_de(item: dict, de: str | None) -> None:
    if de and de != item["situacao"]:
        raise HTTPException(409, f"Este item acabou de ser atualizado por {_quem(item)}. A lista foi atualizada.")


def _barrar_outro_indo(item: dict, usuario: dict) -> None:
    """Item em "Indo buscar" só pode ser comprado por quem foi buscar (ou depois de alguém tocar em Voltar)."""
    if item["situacao"] == "indo_buscar" and item.get("indo_buscar_por_id") and item["indo_buscar_por_id"] != usuario["_id"]:
        raise HTTPException(409, f"Outro operador ({dois_nomes(item.get('indo_buscar_por_nome')) or 'outra pessoa'}) está indo buscar este produto.")


async def _avisar(item: dict) -> None:
    await canais.avisar(CANAL, {"tipo": "item", "item": saida(dict(item))})


async def _item(item_id: str) -> dict:
    item = await get_db().itens_compra.find_one({"_id": item_id, "ativa": True})
    if not item:
        raise HTTPException(404, "Item não está na lista atual (a lista pode ter sido gerada de novo).")
    return item


async def _trocar(item: dict, de: str, mudancas: dict) -> dict:
    """Muda o estado só se ninguém mudou antes (duas pessoas clicando ao mesmo tempo)."""
    db = get_db()
    r = await db.itens_compra.update_one({"_id": item["_id"], "situacao": de}, mudancas)
    if r.modified_count == 0:
        atual = await db.itens_compra.find_one({"_id": item["_id"]})
        quem = _quem(atual)
        raise HTTPException(409, f"Este item acabou de ser atualizado por {quem}. A lista foi atualizada.")
    novo = await db.itens_compra.find_one({"_id": item["_id"]})
    await _avisar(novo)
    return novo


@router.get("/lista")
async def lista(_: dict = Depends(pode)):
    db = get_db()
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    itens = [saida(i) async for i in db.itens_compra.find({"ativa": True})]
    itens.sort(key=lambda i: (ORDEM.get(i["situacao"], 9), i["produto_nome"] or ""))
    base = await base_categorias(db)
    for i in itens:
        i["categoria"] = canonica(i.get("categoria"), base)
    return {"geracao": saida(g) if g else None, "itens": itens, "categorias": base}


@router.get("/finalizacoes")
async def ultimas_finalizacoes(_: dict = Depends(pode)):
    """Última compra finalizada de cada mercadinho ativo e a partir de quando as quebras contam."""
    db = get_db()
    saida_ = []
    async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1):
        ult = await finalizacoes(db, m["_id"], 1)
        f = ult[0] if ult else None
        saida_.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"],
                       "finalizada_em": f["finalizada_em"] if f else None, "finalizada_por_nome": f["finalizada_por_nome"] if f else None,
                       "quebras_desde": corte(f["finalizada_em"]) if f else None})
    return saida_


async def _minha_compra(db, usuario: dict) -> dict:
    """O que entra na finalização do operador e quem mais está com compra em andamento na lista."""
    comprados = [i async for i in db.itens_compra.find({"ativa": True, "situacao": "comprado", "comprado_por_id": usuario["_id"]})]
    indo = [i async for i in db.itens_compra.find({"ativa": True, "situacao": "indo_buscar", "indo_buscar_por_id": usuario["_id"]})]
    abast = [r async for r in db.recebimentos_central.find({"origem": "abastecimento", "comprado_por_id": usuario["_id"],
                                                            "compra_finalizada_id": {"$exists": False}})]
    outros: set[str] = set()
    async for i in db.itens_compra.find({"ativa": True, "situacao": {"$in": ["comprado", "indo_buscar"]}}):
        k = "comprado" if i["situacao"] == "comprado" else "indo_buscar"
        if i.get(f"{k}_por_id") and i[f"{k}_por_id"] != usuario["_id"]:
            outros.add(dois_nomes(i.get(f"{k}_por_nome")) or "outro operador")
    return {"comprados": comprados, "indo": indo, "abastecimentos": abast, "outros": sorted(outros)}


@router.get("/minha-compra")
async def antes_de_finalizar(usuario: dict = Depends(pode)):
    """Antes do Finalizar compra: o que o operador comprou e se outro operador está com compra em andamento."""
    db = get_db()
    c = await _minha_compra(db, usuario)
    ult = await db.compras_finalizadas.find_one({"operador_id": usuario["_id"]}, sort=[("finalizada_em", -1)])
    return {"comprados": len(c["comprados"]), "indo_buscar": len(c["indo"]), "abastecimentos": len(c["abastecimentos"]),
            "outros_operadores": c["outros"], "ultima_finalizada_em": ult["finalizada_em"] if ult else None}


@router.post("/finalizar", status_code=201)
async def finalizar(dados: Finalizar | None = None, usuario: dict = Depends(pode)):
    """Botão "Finalizar compra" do operador (08/12/2026): os comprados dele vão para o Histórico de compras."""
    db = get_db()
    dados = dados or Finalizar()
    c = await _minha_compra(db, usuario)
    if not c["comprados"] and not c["abastecimentos"]:
        raise HTTPException(422, "Você não tem itens comprados para finalizar.")
    if c["outros"] and not dados.outros_cientes:
        raise HTTPException(409, f"Outro operador também está comprando ({', '.join(c['outros'])}). "
                                 "Deseja encerrar? O outro operador está ciente?")
    return await _finalizar(db, usuario, c, usuario)


async def _compras_abertas(db, menos_id: str | None = None) -> dict:
    """Operadores com compra não finalizada (comprados na lista ou abastecimentos do central)."""
    abertas: dict[str, dict] = {}

    def conta(oid, nome, campo):
        if not oid or oid == menos_id:
            return
        a = abertas.setdefault(oid, {"operador_id": oid, "operador_nome": dois_nomes(nome) or "Operador",
                                     "nome_completo": nome, "comprados": 0, "abastecimentos": 0})
        a[campo] += 1
    async for i in db.itens_compra.find({"ativa": True, "situacao": "comprado"}):
        conta(i.get("comprado_por_id"), i.get("comprado_por_nome"), "comprados")
    async for r in db.recebimentos_central.find({"origem": "abastecimento", "compra_finalizada_id": {"$exists": False}}):
        conta(r.get("comprado_por_id"), r.get("comprado_por_nome"), "abastecimentos")
    return abertas


def _so_admin(usuario: dict) -> None:
    if usuario.get("perfil_id") != PERFIL_ADMIN:
        raise HTTPException(403, "Só o administrador pode finalizar a compra de outro operador.")


@router.get("/compras-abertas")
async def compras_abertas(usuario: dict = Depends(pode)):
    """Compras de outros operadores que ainda não foram finalizadas (para o Finalizar compra de outro operador)."""
    _so_admin(usuario)
    abertas = await _compras_abertas(get_db(), usuario["_id"])
    return sorted(({k: v for k, v in a.items() if k != "nome_completo"} for a in abertas.values()),
                  key=lambda a: a["operador_nome"])


@router.post("/finalizar-outro", status_code=201)
async def finalizar_de_outro(dados: FinalizarOutro, usuario: dict = Depends(pode)):
    """Finalizar a compra de outro operador que não finalizou (13/12/2026), com justificativa obrigatória.
    No Histórico a compra fica no nome do operador, com quem finalizou e a justificativa."""
    _so_admin(usuario)
    db = get_db()
    justificativa = dados.justificativa.strip()
    if len(justificativa) < 5:
        raise HTTPException(422, "Escreva a justificativa (pelo menos 5 letras).")
    if dados.operador_id == usuario["_id"]:
        raise HTTPException(422, "Para a sua própria compra use \"Finalizar minha compra\".")
    aberta = (await _compras_abertas(db)).get(dados.operador_id)
    if not aberta:
        raise HTTPException(422, "Este operador não tem compra em aberto (pode já ter sido finalizada).")
    operador = {"_id": dados.operador_id, "nome": aberta["nome_completo"] or aberta["operador_nome"]}
    c = await _minha_compra(db, operador)
    return await _finalizar(db, operador, c, usuario, justificativa)


async def _finalizar(db, operador: dict, c: dict, quem: dict, justificativa: str | None = None) -> dict:
    """Grava a compra do operador no Histórico. `quem` é quem tocou no botão (outro operador, com justificativa)."""
    usuario = operador
    agora = datetime.now(timezone.utc)
    cid = str(uuid.uuid4())
    itens, mercs, total = [], {}, 0.0
    for i in sorted(c["comprados"], key=lambda x: x.get("produto_nome") or ""):
        entregas = [{"mercadinho_id": e["mercadinho_id"], "mercadinho_nome": e["mercadinho_nome"], "quantidade": e["quantidade"]}
                    async for e in db.separacoes.find({"_id": {"$in": i.get("entregas_ids") or []}})]
        for e in entregas:
            mercs[e["mercadinho_id"]] = e["mercadinho_nome"]
        custo = i.get("custo_real_unitario") or 0
        total += custo * (i.get("quantidade_comprada") or 0)
        itens.append({"item_compra_id": i["_id"], "produto_codigo": i["produto_codigo"], "produto_nome": i.get("produto_nome"),
                      "codigo_barras": i.get("codigo_barras"), "categoria": i.get("categoria"),
                      "quantidade_pedida": i.get("quantidade"), "quantidade_comprada": i.get("quantidade_comprada"),
                      "valor_pago_unitario": i.get("valor_real_unitario"), "custo_unitario": custo,
                      "preco_previsto": i.get("preco_compra"), "comprado_em": i.get("comprado_em"),
                      "entregas": entregas, "estoque_central": i.get("excedente_central") or 0,
                      "fora_da_lista": bool(i.get("fora_da_lista"))})
    abast = [{"recebimento_id": r["_id"], "produto_codigo": r["produto_codigo"], "produto_nome": r.get("produto_nome"),
              "codigo_barras": r.get("codigo_barras"), "quantidade": r["quantidade"], "custo_unitario": r["custo_unitario"],
              "criado_em": r.get("criado_em")} for r in c["abastecimentos"]]
    total += sum(a["quantidade"] * a["custo_unitario"] for a in abast)
    doc = marca_teste({"_id": cid, "operador_id": usuario["_id"], "operador_nome": usuario["nome"], "finalizada_em": agora,
                       "itens": itens, "abastecimentos": abast, "total": round(total, 2),
                       "mercadinhos": [{"mercadinho_id": k, "mercadinho_nome": v} for k, v in sorted(mercs.items(), key=lambda x: x[1])],
                       "outros_operadores": c["outros"]})
    if quem["_id"] != operador["_id"]:  # finalizada por outro operador
        doc.update({"finalizada_por_id": quem["_id"], "finalizada_por_nome": quem["nome"], "justificativa": justificativa,
                    "outros_operadores": [o for o in c["outros"] if o != dois_nomes(quem["nome"])]})
    await db.compras_finalizadas.insert_one(doc)
    # marca de finalização dos mercadinhos que receberam algo (as quebras do dia seguinte entram na próxima lista)
    for mid, nome in mercs.items():
        await db.finalizacoes_compra.insert_one(marca_teste({
            "_id": str(uuid.uuid4()), "mercadinho_id": mid, "mercadinho_nome": nome, "finalizada_em": agora,
            "finalizada_por_id": usuario["_id"], "finalizada_por_nome": usuario["nome"], "compra_finalizada_id": cid}))
    for i in c["comprados"]:
        await db.itens_compra.update_one({"_id": i["_id"]}, {"$set": {"ativa": False, "finalizada_em": agora, "compra_finalizada_id": cid}})
        await _avisar({**i, "ativa": False})
    for i in c["indo"]:  # estava indo buscar e encerrou: volta para "A comprar"
        r = await db.itens_compra.update_one({"_id": i["_id"], "situacao": "indo_buscar"},
                                             {"$set": {"situacao": "a_comprar"}, "$unset": SEM_INDO})
        if r.modified_count:
            await _avisar(await db.itens_compra.find_one({"_id": i["_id"]}))
    if abast:
        await db.recebimentos_central.update_many({"_id": {"$in": [a["recebimento_id"] for a in abast]}},
                                                  {"$set": {"compra_finalizada_id": cid}})
    detalhe = {"itens": len(itens), "abastecimentos": len(abast), "mercadinhos": list(mercs.values()), "outros_operadores": c["outros"]}
    if quem["_id"] != operador["_id"]:
        detalhe.update({"operador": operador["nome"], "justificativa": justificativa})
    await registrar("compra_finalizada" if quem["_id"] == operador["_id"] else "compra_finalizada_por_outro",
                    quem, "compra_finalizada", cid, detalhe)
    return {**saida(doc), "quebras_desde": corte(agora), "voltaram_a_comprar": len(c["indo"])}


@router.get("/historico")
async def historico(limite: int = Query(50, ge=1, le=200), _: dict = Depends(pode)):
    """Histórico de compras finalizadas (todas as pessoas), da mais recente para a mais antiga. Fica só 90 dias:
    o que passou disso é apagado (aqui e pelo índice TTL do banco)."""
    db = get_db()
    await db.compras_finalizadas.delete_many({"finalizada_em": {"$lt": datetime.now(timezone.utc) - timedelta(days=DIAS_HISTORICO)}})
    return [saida(c) async for c in db.compras_finalizadas.find().sort("finalizada_em", -1).limit(limite)]


@router.get("/categorias")
async def categorias(_: dict = Depends(pode)):
    """Base de categorias montada a partir do cadastro de produtos."""
    return await base_categorias(get_db())


@router.post("/itens/{item_id}/avancar")
async def avancar(item_id: str, dados: Compra | None = None, usuario: dict = Depends(pode)):
    item = await _item(item_id)
    agora = datetime.now(timezone.utc)
    dados = dados or Compra()
    _conferir_de(item, dados.de)
    if item["situacao"] in ("a_comprar", "nao_encontrado"):
        return saida(await _trocar(item, item["situacao"], {"$set": {
            "situacao": "indo_buscar", "indo_buscar_por_id": usuario["_id"], "indo_buscar_por_nome": usuario["nome"],
            "indo_buscar_em": agora}, "$unset": SEM_NAO_ENCONTRADO}))
    if item["situacao"] != "indo_buscar":
        raise HTTPException(422, "Este item já está comprado.")
    _barrar_outro_indo(item, usuario)
    return saida(await _comprar(item, dados, usuario))


@router.post("/itens/{item_id}/comprado")
async def comprado(item_id: str, dados: Compra, usuario: dict = Depends(pode)):
    """Marca comprado de qualquer estado em aberto (de "A comprar" ou "Não encontrado" pula o "Indo buscar")."""
    item = await _item(item_id)
    _conferir_de(item, dados.de)
    if item["situacao"] not in PODE_COMPRAR:
        raise HTTPException(422, "Este item já está comprado." if item["situacao"] == "comprado"
                            else "Este item está em \"Não comprar\". Toque em Voltar antes de comprar.")
    _barrar_outro_indo(item, usuario)
    if dados.mercadinho_id and len(item.get("destinos") or []) > 1:
        item = await _separar_parte(item, dados.mercadinho_id, usuario)
    return saida(await _comprar(item, dados, usuario))


async def _separar_parte(item: dict, mercadinho_id: str, usuario: dict) -> dict:
    """Peguei com um mercadinho escolhido no filtro (04/12/2026): a parte dele vira um item próprio (que é o
    comprado) e o resto do produto continua na lista para os outros mercadinhos."""
    db = get_db()
    parte = next((d for d in item["destinos"] if d["mercadinho_id"] == mercadinho_id), None)
    if not parte:
        raise HTTPException(422, "Este produto não tem pedido para o mercadinho escolhido.")
    resto = [d for d in item["destinos"] if d["mercadinho_id"] != mercadinho_id]
    r = await db.itens_compra.update_one(
        {"_id": item["_id"], "situacao": item["situacao"], "quantidade": item["quantidade"]},
        {"$set": {"destinos": resto, "quantidade": max(1, item["quantidade"] - parte["quantidade"])}})
    if r.modified_count == 0:
        raise HTTPException(409, f"Este item acabou de ser atualizado por {_quem(item)}. A lista foi atualizada.")
    novo = marca_teste({**{k: v for k, v in item.items() if k != "_id"}, "_id": str(uuid.uuid4()),
                        "destinos": [parte], "quantidade": parte["quantidade"], "separado_de": item["_id"],
                        "criado_em": datetime.now(timezone.utc)})
    await db.itens_compra.insert_one(novo)
    await registrar("compra_parte_separada", usuario, "item_compra", item["_id"],
                    {"mercadinho": parte["mercadinho_nome"], "quantidade": parte["quantidade"], "novo_item": novo["_id"]})
    await _avisar(await db.itens_compra.find_one({"_id": item["_id"]}))
    await _avisar(novo)
    return novo


@router.post("/itens/{item_id}/nao-encontrado")
async def nao_encontrado(item_id: str, dados: Compra | None = None, usuario: dict = Depends(pode)):
    """O operador não achou o produto neste mercado: o item fica em "Não encontrado" para tentar em outro."""
    item = await _item(item_id)
    _conferir_de(item, (dados or Compra()).de)
    if item["situacao"] not in ("a_comprar", "indo_buscar"):
        raise HTTPException(422, "Só dá para marcar \"Não encontrado\" em item a comprar ou indo buscar.")
    novo = await _trocar(item, item["situacao"], {"$set": {
        "situacao": "nao_encontrado", "nao_encontrado_por_id": usuario["_id"], "nao_encontrado_por_nome": usuario["nome"],
        "nao_encontrado_em": datetime.now(timezone.utc)}, "$unset": SEM_INDO})
    await registrar("compra_nao_encontrada", usuario, "item_compra", item_id, {"produto": item["produto_codigo"]})
    return saida(novo)


@router.post("/nao-encontrados/transferir")
async def transferir_nao_encontrados(usuario: dict = Depends(pode)):
    """Botão "Transferir todos para A comprar" da aba Não encontrados (07/12/2026): devolve todos os itens não
    encontrados da lista atual para "A comprar". Só funciona com a aba "A comprar" vazia (lista inteira, sem filtro)."""
    db = get_db()
    pendentes = await db.itens_compra.count_documents({"ativa": True, "situacao": "a_comprar"})
    if pendentes:
        raise HTTPException(422, f"A aba \"A comprar\" ainda tem {pendentes} {'item' if pendentes == 1 else 'itens'}. "
                            "Para transferir os não encontrados, ela precisa estar vazia. Como resolver: abra a aba "
                            "\"A comprar\" (com Todos os mercadinhos e Todas as categorias) e, em cada item, toque em "
                            "Peguei, Vou buscar, Não encontrado ou Não comprar. Depois volte aqui e toque no botão de novo.")
    itens = [i async for i in db.itens_compra.find({"ativa": True, "situacao": "nao_encontrado"})]
    if not itens:
        raise HTTPException(422, "Não há itens em \"Não encontrados\" para transferir.")
    movidos = []
    for item in itens:
        r = await db.itens_compra.update_one({"_id": item["_id"], "situacao": "nao_encontrado"},
                                             {"$set": {"situacao": "a_comprar"}, "$unset": SEM_NAO_ENCONTRADO})
        if r.modified_count:
            novo = await db.itens_compra.find_one({"_id": item["_id"]})
            await _avisar(novo)
            movidos.append(saida(novo))
    await registrar("compra_nao_encontrados_transferidos", usuario, "item_compra", None,
                    {"quantidade": len(movidos), "produtos": [i["produto_codigo"] for i in movidos]})
    return {"transferidos": len(movidos), "itens": movidos}


@router.post("/itens/{item_id}/nao-comprar")
async def nao_comprar(item_id: str, dados: Compra | None = None, usuario: dict = Depends(pode)):
    """O item não vai ser comprado agora: vai para a aba "Não comprar" (Voltar devolve para "A comprar")."""
    item = await _item(item_id)
    _conferir_de(item, (dados or Compra()).de)
    if item["situacao"] not in PODE_COMPRAR:
        raise HTTPException(422, "Só dá para marcar \"Não comprar\" em item ainda não comprado.")
    novo = await _trocar(item, item["situacao"], {"$set": {
        "situacao": "nao_comprar", "nao_comprar_por_id": usuario["_id"], "nao_comprar_por_nome": usuario["nome"],
        "nao_comprar_em": datetime.now(timezone.utc)}, "$unset": {**SEM_INDO, **SEM_NAO_ENCONTRADO}})
    await registrar("compra_nao_comprar", usuario, "item_compra", item_id, {"produto": item["produto_codigo"]})
    return saida(novo)


async def _acerto_de_preco(usuario: dict, produto: dict, previsto: float | None, pago: float | None, quantidade: int,
                           origem: str, item_compra_id: str | None = None) -> None:
    """Valor pago acima da compra prevista: entra na lista "Acertar preço" (o preço é acertado no outro sistema)."""
    if not previsto or not pago or round(pago, 2) <= round(previsto, 2):
        return
    await get_db().acertos_preco.insert_one(marca_teste({
        "_id": str(uuid.uuid4()), "situacao": "pendente", "origem": origem, "item_compra_id": item_compra_id,
        "produto_codigo": produto.get("codigo") or produto.get("produto_codigo"),
        "produto_nome": produto.get("nome") or produto.get("produto_nome"), "codigo_barras": produto.get("codigo_barras"),
        "categoria": produto.get("categoria"), "preco_previsto": round(previsto, 4), "valor_pago": round(pago, 4),
        "quantidade": quantidade, "comprado_por_nome": usuario["nome"], "criado_em": datetime.now(timezone.utc)}))


async def _comprar(item: dict, dados: Compra, usuario: dict) -> dict:
    db = get_db()
    agora = datetime.now(timezone.utc)
    qtd = dados.quantidade_comprada or item["quantidade"]
    custo_calc = item.get("preco_compra")
    if not custo_calc:
        prod = await db.produtos.find_one({"codigo": item["produto_codigo"]}) or {}
        custo_calc, _ = custo_de_compra(prod.get("preco_compra"), prod.get("preco_venda") or item.get("preco_venda"),
                                        (await ler_parametros())["percentual_custo"])
    custo_real = dados.valor_real_unitario or custo_calc
    if not custo_real:
        raise HTTPException(422, "Informe o valor pago por unidade.")
    destinos = [] if item.get("destino") == "central" else \
        sorted(item.get("destinos", []), key=lambda d: (not d.get("prioritario"), -d["quantidade"]))
    restante, entregas = qtd, []
    for d in destinos:
        q = min(d["quantidade"], restante)
        restante -= q
        if q > 0:
            entregas.append((d, q))
    excedente = restante
    validade = None  # a validade do que vai para o central é digitada no Recebimento estoque central
    destino_exc = "central" if item.get("destino") == "central" else dados.destino_excedente
    merc_exc = None
    if excedente > 0 and not destino_exc:
        raise HTTPException(422, f"Você comprou {excedente} un a mais que o pedido. Escolha para onde vão: "
                                 "um mercadinho ou o estoque central.")
    if excedente > 0 and destino_exc != "central":
        merc_exc = await db.mercadinhos.find_one({"_id": destino_exc, "ativo": True})
        if not merc_exc:
            raise HTTPException(422, "Mercadinho escolhido para a quantidade a mais não encontrado.")
        ja = next((i for i, (d, _) in enumerate(entregas) if d["mercadinho_id"] == merc_exc["_id"]), None)
        if ja is not None:
            entregas[ja] = (entregas[ja][0], entregas[ja][1] + excedente)
        else:
            entregas.append(({"mercadinho_id": merc_exc["_id"], "mercadinho_nome": merc_exc["nome"],
                              "prioritario": bool(merc_exc.get("prioritario"))}, excedente))

    # 1) muda o estado primeiro (trava contra clique duplo); 2) gera entregas e entrada no central
    novo = await _trocar(item, item["situacao"], {"$set": {
        "situacao": "comprado", "comprado_de": item["situacao"], "comprado_por_id": usuario["_id"], "comprado_por_nome": usuario["nome"],
        "comprado_em": agora, "quantidade_comprada": qtd, "valor_real_unitario": dados.valor_real_unitario,
        "custo_real_unitario": round(custo_real, 4), "validade_compra": validade,
        "excedente_central": excedente if destino_exc == "central" else 0,
        "excedente_mercadinho": excedente if merc_exc else 0, "excedente_mercadinho_nome": merc_exc["nome"] if merc_exc else None,
        "recebimento_central": True}})
    ids_entregas = []
    for d, q in entregas:
        doc = marca_teste({
            "_id": str(uuid.uuid4()), "origem": "compra", "item_compra_id": item["_id"], "geracao_id": item.get("geracao_id"),
            "situacao": "enviada", "mercadinho_id": d["mercadinho_id"], "mercadinho_nome": d["mercadinho_nome"],
            "prioritario": bool(d.get("prioritario")), "produto_codigo": item["produto_codigo"],
            "produto_nome": item["produto_nome"], "codigo_barras": item.get("codigo_barras"), "lote_id": None,
            "validade": validade, "quantidade": q, "custo_unitario": round(custo_real, 4), "criado_em": agora,
            "enviado_em": agora, "enviado_por_id": usuario["_id"], "enviado_por_nome": usuario["nome"],
        })
        await db.separacoes.insert_one(doc)
        ids_entregas.append(doc["_id"])
    produto = await db.produtos.find_one({"codigo": item["produto_codigo"]}) or \
        {"codigo": item["produto_codigo"], "nome": item["produto_nome"], "codigo_barras": item.get("codigo_barras")}
    if excedente > 0 and destino_exc == "central":
        await criar_pendente(usuario, {**produto, "categoria": produto.get("categoria") or item.get("categoria")}, excedente,
                             custo_real, "compra_central" if item.get("destino") == "central" else "compra_excedente", item["_id"])
    await _acerto_de_preco(usuario, {**produto, "nome": item["produto_nome"], "categoria": produto.get("categoria") or item.get("categoria")},
                           custo_calc, dados.valor_real_unitario, qtd, "compra", item["_id"])
    await db.itens_compra.update_one({"_id": item["_id"]}, {"$set": {"entregas_ids": ids_entregas}})
    await registrar("compra_registrada", usuario, "item_compra", item["_id"], {
        "produto": item["produto_codigo"], "quantidade": qtd, "custo_real": custo_real, "excedente": excedente,
        "destino_excedente": destino_exc if excedente else None,
        "entregas": [{"mercadinho": d["mercadinho_nome"], "quantidade": q} for d, q in entregas]})
    novo = await db.itens_compra.find_one({"_id": item["_id"]})
    await _avisar(novo)
    return novo


@router.post("/itens/{item_id}/voltar")
async def voltar(item_id: str, usuario: dict = Depends(pode)):
    db = get_db()
    item = await _item(item_id)
    if item["situacao"] in ("indo_buscar", "nao_encontrado", "nao_comprar"):
        novo = await _trocar(item, item["situacao"], {"$set": {"situacao": "a_comprar"}, "$unset": {
            **SEM_INDO, **SEM_NAO_ENCONTRADO, "nao_comprar_por_id": "", "nao_comprar_por_nome": "", "nao_comprar_em": ""}})
        await registrar("compra_voltou", usuario, "item_compra", item_id, {"para": "a_comprar"})
        return saida(novo)
    if item["situacao"] != "comprado":
        raise HTTPException(422, "O item já está em \"A comprar\".")
    ids = item.get("entregas_ids", [])
    if ids and await db.separacoes.count_documents({"_id": {"$in": ids}, "situacao": {"$ne": "enviada"}}):
        raise HTTPException(422, "Não dá para voltar: o mercadinho já conferiu o recebimento desta compra.")
    if item.get("recebimento_central"):
        await desfazer_pendente(item_id)
    if item.get("fora_da_lista"):  # compra fora da lista desfeita: o item sai da lista
        r = await db.itens_compra.update_one({"_id": item_id, "situacao": "comprado", "ativa": True},
                                             {"$set": {"ativa": False, "desfeita_em": datetime.now(timezone.utc)}})
        if r.modified_count == 0:
            raise HTTPException(409, "Este item acabou de ser atualizado. A lista foi atualizada.")
        await db.acertos_preco.delete_many({"item_compra_id": item_id, "situacao": "pendente"})
        if ids:
            await db.separacoes.delete_many({"_id": {"$in": ids}, "situacao": "enviada"})
        await registrar("compra_fora_lista_desfeita", usuario, "item_compra", item_id,
                        {"produto": item["produto_codigo"], "quantidade": item.get("quantidade_comprada")})
        novo = {**item, "ativa": False}
        await _avisar(novo)
        return saida(novo)
    if not item.get("recebimento_central") and item.get("lote_central_id") and item.get("excedente_central"):  # compras antigas: excedente entrou direto
        lote = await db.lotes_central.find_one({"_id": item["lote_central_id"]})
        if not lote or lote["quantidade"] < item["excedente_central"]:
            raise HTTPException(422, "Não dá para voltar: o excedente desta compra já saiu do estoque central.")
    # volta para onde estava antes do "Comprado" (quem pulou o "Indo buscar" volta para "A comprar"/"Não encontrado")
    para = item.get("comprado_de") or "indo_buscar"
    novo = await _trocar(item, "comprado", {"$set": {"situacao": para}, "$unset": {
        "comprado_de": "", "comprado_por_id": "", "comprado_por_nome": "", "comprado_em": "", "quantidade_comprada": "",
        "valor_real_unitario": "", "custo_real_unitario": "", "validade_compra": "", "entregas_ids": "",
        "lote_central_id": "", "movimentacao_central_id": "", "excedente_central": "", "excedente_mercadinho": "",
        "excedente_mercadinho_nome": "", "recebimento_central": ""}})
    await db.acertos_preco.delete_many({"item_compra_id": item_id, "situacao": "pendente"})
    if ids:
        await db.separacoes.delete_many({"_id": {"$in": ids}, "situacao": "enviada"})
    if not item.get("recebimento_central") and item.get("lote_central_id") and item.get("excedente_central"):
        await sair_do_central(usuario, item["lote_central_id"], item["excedente_central"], "estorno_compra",
                              "Compra desfeita na lista de compra", "Estorno de compra", {"item_compra_id": item_id})
    await registrar("compra_voltou", usuario, "item_compra", item_id, {"para": para, "desfez": item.get("quantidade_comprada")})
    return saida(novo)


@router.put("/itens/{item_id}/quantidade")
async def ajustar_quantidade(item_id: str, dados: NovaQuantidade, usuario: dict = Depends(pode)):
    item = await _item(item_id)
    if item["situacao"] in ("comprado", "nao_comprar"):
        raise HTTPException(422, "Volte o item antes de ajustar a quantidade.")
    novo = await _trocar(item, item["situacao"], {"$set": {"quantidade": dados.quantidade}})
    await registrar("compra_quantidade_ajustada", usuario, "item_compra", item_id,
                    {"antes": item["quantidade"], "depois": dados.quantidade})
    return saida(novo)


@router.get("/produtos")
async def buscar_produtos(busca: str = Query(min_length=1), _: dict = Depends(pode)):
    """Busca no cadastro geral por nome, código ou código de barras (para montar a compra do estoque central)."""
    termo = busca.strip()
    filtro = {"ativo": {"$ne": False}, "$or": [{"codigo": termo}, {"codigo_barras": termo},
                                                {"nome": {"$regex": re.escape(termo), "$options": "i"}}]}
    return [{"codigo": p["codigo"], "nome": p["nome"], "codigo_barras": p.get("codigo_barras"), "categoria": p.get("categoria")}
            async for p in get_db().produtos.find(filtro).sort("nome", 1).limit(20)]


@router.post("/itens-central", status_code=201)
async def comprar_para_o_central(dados: ItemCentral, usuario: dict = Depends(pode)):
    db = get_db()
    prod = await db.produtos.find_one({"codigo": dados.produto_codigo})
    if not prod:
        raise HTTPException(422, "Produto não encontrado no cadastro geral.")
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    vendas = [p["preco_venda"] async for p in db.precos_mercadinho.find({"produto_codigo": prod["codigo"]})]
    venda = max(vendas) if vendas else prod.get("preco_venda")  # maior preço de venda entre as tabelas dos mercadinhos
    preco, _ = custo_de_compra(None, venda, (await ler_parametros())["percentual_custo"])
    item = marca_teste({
        "_id": str(uuid.uuid4()), "geracao_id": g["_id"] if g else None, "ativa": True, "situacao": "a_comprar",
        "destino": "central", "produto_codigo": prod["codigo"], "produto_nome": prod["nome"],
        "codigo_barras": prod.get("codigo_barras"), "categoria": prod.get("categoria"), "preco_compra": preco,
        "preco_venda": venda, "quantidade": dados.quantidade, "destinos": [], "criado_em": datetime.now(timezone.utc),
        "criado_por_nome": usuario["nome"],
    })
    await db.itens_compra.insert_one(item)
    await registrar("compra_central_incluida", usuario, "item_compra", item["_id"],
                    {"produto": prod["codigo"], "quantidade": dados.quantidade})
    await _avisar(item)
    return saida(item)


@router.post("/fora-da-lista", status_code=201)
async def comprar_fora_da_lista(dados: ForaDaLista, usuario: dict = Depends(pode)):
    """Botão "Fora da lista" (13/12/2026): compra de produto que não está na lista. O operador pesquisa o produto,
    digita a quantidade e o valor pago e marca um ou mais destinos (mercadinhos e/ou estoque central). Com mais de um
    destino, digita a quantidade de cada um: a soma tem de ser igual à quantidade comprada. O item entra direto em
    Comprados, no nome do operador, e segue o fluxo normal (Recebimento, Acertar preço, Finalizar, Histórico)."""
    db = get_db()
    prod = await db.produtos.find_one({"codigo": dados.produto_codigo})
    if not prod:
        raise HTTPException(422, "Produto não encontrado no cadastro de produtos.")
    vistos: set[str] = set()
    for d in dados.destinos:
        if d.destino in vistos:
            raise HTTPException(422, "O mesmo destino foi marcado duas vezes.")
        vistos.add(d.destino)
    if len(dados.destinos) == 1:
        partes = [(dados.destinos[0].destino, dados.quantidade)]
    else:
        if any(not d.quantidade for d in dados.destinos):
            raise HTTPException(422, "Com mais de um destino, informe a quantidade de cada um.")
        partes = [(d.destino, d.quantidade) for d in dados.destinos]
        soma = sum(q for _, q in partes)
        if soma > dados.quantidade:
            raise HTTPException(422, f"A soma dos destinos ({soma} un) não pode ser maior que a quantidade comprada "
                                     f"({dados.quantidade} un).")
        if soma < dados.quantidade:
            falta = dados.quantidade - soma
            raise HTTPException(422, f"Faltam {falta} un para distribuir: a soma dos destinos ({soma} un) tem de ser "
                                     f"igual à quantidade comprada ({dados.quantidade} un).")
    destinos, central = [], 0
    for destino, q in partes:
        if destino == "central":
            central = q
            continue
        m = await db.mercadinhos.find_one({"_id": destino, "ativo": True})
        if not m:
            raise HTTPException(422, "Mercadinho escolhido como destino não encontrado.")
        destinos.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"],
                         "prioritario": bool(m.get("prioritario")), "quantidade": q})
    vendas = [p["preco_venda"] async for p in db.precos_mercadinho.find({"produto_codigo": prod["codigo"]})]
    venda = max(vendas) if vendas else prod.get("preco_venda")
    previsto, _ = custo_de_compra(prod.get("preco_compra"), venda, (await ler_parametros())["percentual_custo"])
    g = await db.geracoes_lista.find_one({"ativa": True}, sort=[("data", -1)])
    agora = datetime.now(timezone.utc)
    item = marca_teste({
        "_id": str(uuid.uuid4()), "geracao_id": g["_id"] if g else None, "ativa": True, "situacao": "comprado",
        "fora_da_lista": True, "destino": "central" if not destinos else None,
        "produto_codigo": prod["codigo"], "produto_nome": prod["nome"], "codigo_barras": prod.get("codigo_barras"),
        "categoria": prod.get("categoria"), "preco_compra": previsto, "preco_venda": venda,
        "quantidade": dados.quantidade, "destinos": destinos, "criado_em": agora, "criado_por_nome": usuario["nome"],
        "comprado_por_id": usuario["_id"], "comprado_por_nome": usuario["nome"], "comprado_em": agora,
        "quantidade_comprada": dados.quantidade, "valor_real_unitario": dados.valor_unitario,
        "custo_real_unitario": round(dados.valor_unitario, 4), "validade_compra": None,
        "excedente_central": central, "excedente_mercadinho": 0, "excedente_mercadinho_nome": None,
        "recebimento_central": True, "entregas_ids": [],
    })
    await db.itens_compra.insert_one(item)
    for d in destinos:
        doc = marca_teste({
            "_id": str(uuid.uuid4()), "origem": "compra", "item_compra_id": item["_id"], "geracao_id": item["geracao_id"],
            "situacao": "enviada", "mercadinho_id": d["mercadinho_id"], "mercadinho_nome": d["mercadinho_nome"],
            "prioritario": d["prioritario"], "produto_codigo": prod["codigo"], "produto_nome": prod["nome"],
            "codigo_barras": prod.get("codigo_barras"), "lote_id": None, "validade": None, "quantidade": d["quantidade"],
            "custo_unitario": round(dados.valor_unitario, 4), "criado_em": agora, "enviado_em": agora,
            "enviado_por_id": usuario["_id"], "enviado_por_nome": usuario["nome"], "fora_da_lista": True,
        })
        await db.separacoes.insert_one(doc)
        item["entregas_ids"].append(doc["_id"])
    if central:
        await criar_pendente(usuario, prod, central, dados.valor_unitario, "compra_fora_lista", item["_id"])
    await _acerto_de_preco(usuario, prod, previsto, dados.valor_unitario, dados.quantidade, "compra", item["_id"])
    await db.itens_compra.update_one({"_id": item["_id"]}, {"$set": {"entregas_ids": item["entregas_ids"]}})
    await registrar("compra_fora_da_lista", usuario, "item_compra", item["_id"], {
        "produto": prod["codigo"], "quantidade": dados.quantidade, "valor_unitario": dados.valor_unitario,
        "destinos": [{"mercadinho": d["mercadinho_nome"], "quantidade": d["quantidade"]} for d in destinos]
        + ([{"mercadinho": "Estoque central", "quantidade": central}] if central else [])})
    await _avisar(item)
    return saida(item)


@router.get("/mercadinhos")
async def mercadinhos_ativos(_: dict = Depends(pode)):
    """Mercadinhos para escolher o destino da quantidade comprada a mais."""
    return [{"id": m["_id"], "nome": m["nome"]} async for m in get_db().mercadinhos.find({"ativo": True}).sort("nome", 1)]


@router.post("/abastecimento", status_code=201)
async def abastecer_central(dados: Abastecimento, usuario: dict = Depends(pode)):
    """Abastecimento do estoque central: o que foi comprado (quantidade e valor pago) vai para o Recebimento
    estoque central, onde se confere e digita a validade."""
    db = get_db()
    prod = await db.produtos.find_one({"codigo": dados.produto_codigo})
    if not prod:
        raise HTTPException(422, "Produto não encontrado no cadastro geral.")
    vendas = [p["preco_venda"] async for p in db.precos_mercadinho.find({"produto_codigo": prod["codigo"]})]
    venda = max(vendas) if vendas else prod.get("preco_venda")
    previsto, _ = custo_de_compra(prod.get("preco_compra"), venda, (await ler_parametros())["percentual_custo"])
    rec = await criar_pendente(usuario, prod, dados.quantidade, dados.valor_unitario, "abastecimento")
    await _acerto_de_preco(usuario, prod, previsto, dados.valor_unitario, dados.quantidade, "abastecimento")
    await registrar("compra_abastecimento_central", usuario, "recebimento_central", rec["_id"], {
        "produto": prod["codigo"], "quantidade": dados.quantidade, "valor_unitario": dados.valor_unitario})
    return {**saida(rec), "preco_previsto": previsto}


@router.get("/acertar-preco")
async def acertar_preco(_: dict = Depends(pode)):
    """Produtos comprados acima da compra prevista, para acertar o preço no outro sistema. Cada um já vem com o
    preço de venda calculado pelo valor pago e com o percentual usado, para a tela recalcular ao editar a compra."""
    percentual = (await ler_parametros())["percentual_custo"]
    return [{**saida(a), "percentual_custo": percentual, "preco_venda_calculado": venda_pelo_percentual(a["valor_pago"], percentual)}
            async for a in get_db().acertos_preco.find({"situacao": "pendente"}).sort("criado_em", -1)]


@router.post("/acertar-preco/{acerto_id}")
async def preco_acertado(acerto_id: str, dados: PrecoAcertado | None = None, usuario: dict = Depends(pode)):
    db = get_db()
    atual = await db.acertos_preco.find_one({"_id": acerto_id})
    if not atual:
        raise HTTPException(404, "Acerto de preço não encontrado.")
    percentual = (await ler_parametros())["percentual_custo"]
    compra = round((dados.preco_compra if dados and dados.preco_compra else atual["valor_pago"]), 2)
    r = await db.acertos_preco.update_one({"_id": acerto_id, "situacao": "pendente"}, {"$set": {
        "situacao": "acertado", "acertado_por_id": usuario["_id"], "acertado_por_nome": usuario["nome"],
        "acertado_em": datetime.now(timezone.utc), "preco_compra_acertado": compra,
        "preco_venda_acertado": venda_pelo_percentual(compra, percentual), "percentual_custo": percentual}})
    if r.modified_count == 0:
        raise HTTPException(409, "Este preço já foi acertado.")
    a = await db.acertos_preco.find_one({"_id": acerto_id})
    await registrar("compra_preco_acertado", usuario, "acerto_preco", acerto_id,
                    {"produto": a["produto_codigo"], "previsto": a["preco_previsto"], "pago": a["valor_pago"],
                     "compra": a["preco_compra_acertado"], "venda": a["preco_venda_acertado"]})
    return saida(a)


async def tempo_real(ws: WebSocket, token: str = Query(...)):
    usuario = await usuario_do_token(token)
    if not usuario or "compras" not in usuario["permissoes"]:
        await ws.close(code=4401)
        return
    await canais.entrar(CANAL, ws)
    try:
        while True:
            await ws.receive_text()  # mantém a conexão; o app só escuta
    except WebSocketDisconnect:
        pass
    finally:
        canais.sair(CANAL, ws)
