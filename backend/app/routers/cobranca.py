"""Fase 4 — Cobrança (4.2) e pagamentos pendentes (4.3).

- WhatsApp por link (wa.me), com a lista (produto e quantidade, sem valor unitário) e o total no texto;
- link de pagamento da Asaas (Pix, débito ou crédito), de valor escolhido (pagamento parcial é aceito);
- cada pagamento confirmado abate do saldo; a pendência só recebe baixa ("recuperado") quando o saldo zera;
- webhook idempotente: o mesmo aviso duas vezes não duplica; pagamento cancelado/estornado volta às pendências;
- link vencido ou cancelado deixa de valer e dá para gerar outro;
- pagamento feito por fora (dinheiro ou Pix direto) é registrado à mão;
- indicador de valor recuperado e pendente por período e por mercadinho.
"""
import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .. import asaas, pix
from ..auditoria import registrar
from ..config import settings
from ..db import get_db, marca_teste
from ..security import exige, exige_alguma
from ..util import saida
from .parametros import ler_parametros
from .pessoas import brl, recalcula, whatsapp_url

router = APIRouter(tags=["cobrança"])
pode = exige("cobranca")
DIAS_LINK = 7


class NovoLink(BaseModel):
    valor: float | None = Field(default=None, gt=0)


class PixLote(BaseModel):
    orcamento_ids: list[str] = Field(min_length=1, max_length=200)
    # 15/12/2026: a mesma pessoa com várias cobranças marcadas recebe um Pix só com o total (padrão) ou um por cobrança
    agrupar: bool = True


class BaixaPix(BaseModel):
    orcamento_ids: list[str] = Field(min_length=1, max_length=200)


class NovoContato(BaseModel):
    """Contato de cobrança feito pelos ícones de WhatsApp e telefone (22/12/2026)."""
    orcamento_ids: list[str] = Field(min_length=1, max_length=200)
    canal: Literal["whatsapp", "telefone"]


class ObservacaoCobranca(BaseModel):
    """Anotação livre da ocorrência na Cobrança (27/12/2026). Vazia apaga a anotação."""
    texto: str = Field(default="", max_length=1000)


class PagamentoItem(BaseModel):
    """Pagamento de um produto da lista (05/12/2026): total (todas as unidades que faltam) ou parcial."""
    produto_codigo: str
    quantidade: int = Field(gt=0)
    forma: Literal["dinheiro", "pix", "cartao", "outro"] = "dinheiro"


class PagamentoManual(BaseModel):
    valor: float = Field(gt=0)
    forma: Literal["dinheiro", "pix", "cartao", "outro"]
    observacao: str | None = Field(default=None, max_length=200)


async def _orcamento(oid: str) -> dict:
    o = await get_db().orcamentos.find_one({"_id": oid})
    if not o:
        raise HTTPException(404, "Orçamento não encontrado.")
    return o


async def _vencer_links() -> None:
    await get_db().cobrancas.update_many({"situacao": "ativa", "vence_em": {"$lt": datetime.now(timezone.utc)}},
                                        {"$set": {"situacao": "vencida"}})


def mensagem_pessoa(o: dict, link: str | None, p: dict | None = None, pix_codigo: str | None = None) -> str:
    """Sem valor unitário. Se a pessoa tem responsável (ex.: menor de idade), a mensagem vai para o responsável."""
    p = p or {}
    resp = p.get("responsavel_nome")
    if resp:
        ola = f"Olá, {resp}!"
        quem = f" por {o['pessoa_nome']}" if o.get("pessoa_nome") else " por pessoa sob sua responsabilidade"
    else:
        ola = f"Olá, {o['pessoa_nome']}!" if o.get("pessoa_nome") else "Olá!"
        quem = ""
    linhas = "\n".join(f"• {i['quantidade']}x {i['produto_nome']}" for i in o["itens"] if i.get("tipo") != "pago")
    texto = (f"{ola} No mercadinho {o['mercadinho_nome']} houve retirada de produtos{quem} e o pagamento não foi concluído:\n"
             f"{linhas}\n")
    if o.get("valor_abatido"):
        texto += f"Já descontamos {brl(o['valor_abatido'])} do que foi pago no caixa.\n"
    texto += f"Total: {brl(o['total'])}."
    if o.get("pago"):
        texto += f" Já recebemos {brl(o['pago'])}; falta {brl(o['saldo'])}."
    if link:
        texto += f" Para regularizar, pague por este link: {link}"
    elif pix_codigo:
        texto += f" Para regularizar, pague pelo Pix copia e cola abaixo:\n{pix_codigo}"
    else:
        texto += " Para regularizar, responda esta mensagem."
    return texto


def _data_curta(d) -> str:
    if not d:
        return ""
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(ZoneInfo(settings.fuso)).strftime("%d/%m/%Y")


async def _evento(o: dict) -> tuple:
    oc = await get_db().ocorrencias.find_one({"_id": o["ocorrencia_id"]}, {"data_hora": 1, "numero": 1}) if o.get("ocorrencia_id") else None
    return (oc or {}).get("data_hora") or o.get("fechado_em") or o.get("criado_em"), (oc or {}).get("numero")


async def _membros_pix(o: dict) -> list[dict]:
    """Orçamentos cobrados no mesmo Pix (grupo da pessoa) ou só este."""
    gid = (o.get("pix") or {}).get("grupo_id")
    if not gid:
        return [o]
    return [m async for m in get_db().orcamentos.find({"pix.grupo_id": gid}).sort("fechado_em", 1)]


def _pix_vale(membros: list[dict]) -> bool:
    """O Pix só vale se nada foi pago depois dele: o saldo de cada cobrança é o mesmo de quando foi gerado."""
    for m in membros:
        px = m.get("pix") or {}
        parte = px.get("valor_parte", px.get("valor"))
        if m["situacao"] != "pendente" or parte is None or abs(parte - m.get("saldo", 0)) >= 0.005:
            return False
    total = (membros[0].get("pix") or {}).get("valor") or 0
    return abs(sum((m["pix"].get("valor_parte", m["pix"]["valor"])) for m in membros) - total) < 0.005  # saiu alguém do grupo


async def mensagem_grupo(membros: list[dict], p: dict, codigo: str, total: float) -> str:
    """Várias cobranças da mesma pessoa num Pix só: lista por data do evento, sem valor unitário."""
    resp = p.get("responsavel_nome")
    nome = membros[0].get("pessoa_nome")
    ola = f"Olá, {resp}!" if resp else (f"Olá, {nome}!" if nome else "Olá!")
    quem = (f" por {nome}" if nome else " por pessoa sob sua responsabilidade") if resp else ""
    texto = f"{ola} Nos mercadinhos houve retiradas de produtos{quem} e o pagamento não foi concluído:\n"
    for m in membros:
        quando, _ = await _evento(m)
        texto += f"Em {_data_curta(quando)} ({m['mercadinho_nome']}):\n"
        texto += "\n".join(f"• {i['quantidade']}x {i['produto_nome']}" for i in m["itens"] if i.get("tipo") != "pago") + "\n"
    texto += f"Total: {brl(total)}. Para regularizar, pague pelo Pix copia e cola abaixo:\n{codigo}"
    return texto


async def _montar(o: dict) -> dict:
    db = get_db()
    p = await db.pessoas.find_one({"_id": o["pessoa_id"]}) or {}
    links = [saida(c) async for c in db.cobrancas.find({"orcamento_id": o["_id"]}).sort("criado_em", -1)]
    pags = [saida(x) async for x in db.pagamentos.find({"orcamento_id": o["_id"]}).sort("data", -1)]
    contatos = [saida(x) async for x in db.contatos_cobranca.find({"orcamento_ids": o["_id"]}).sort("data", -1)]
    ativo = next((c for c in links if c["situacao"] == "ativa"), None)
    px = o.get("pix")
    membros = await _membros_pix(o) if px else [o]
    pix_valido = bool(px) and _pix_vale(membros)  # pagou uma parte depois: o Pix antigo não vale
    if pix_valido and px.get("grupo_id") and not ativo:
        texto = await mensagem_grupo(membros, p, px["codigo"], px["valor"])
    else:
        texto = mensagem_pessoa(o, ativo["url"] if ativo else None, p, px["codigo"] if pix_valido and not px.get("grupo_id") else None)
    fone = p.get("responsavel_telefone") or p.get("telefone")
    evento_em, numero = await _evento(o)
    if px and px.get("grupo_id"):
        px = {**px, "orcamento_ids": [m["_id"] for m in membros]}
    return {**saida(dict(o)), "pessoa_telefone": fone, "responsavel_nome": p.get("responsavel_nome"),
            "responsavel_parentesco": p.get("responsavel_parentesco"), "pessoa_apartamento": p.get("apartamento"),
            "tem_foto": bool(p.get("foto_id")), "links": links, "pagamentos": pags, "link_ativo": ativo,
            "contatos": contatos,
            "pix": {**px, "desatualizado": not pix_valido} if px else None,
            "evento_em": evento_em, "ocorrencia_numero": numero, "baixa_manual": bool(o.get("baixa_manual")),
            "whatsapp_texto": texto, "whatsapp_url": whatsapp_url(fone, texto)}


@router.get("/cobranca/pendencias")
async def pendencias(mercadinho_id: str | None = None, _: dict = Depends(pode)):
    await _vencer_links()
    db = get_db()
    filtro: dict = {"situacao": "pendente"}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    itens = [await _montar(o) async for o in db.orcamentos.find(filtro).sort("fechado_em", 1)]
    mercs = [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({}).sort("nome", 1)]
    return {"pendencias": itens, "total_pendente": round(sum(o["saldo"] for o in itens), 2), "mercadinhos": mercs}


@router.get("/cobranca/orcamentos/{oid}")
async def detalhe(oid: str, _: dict = Depends(pode)):
    await _vencer_links()
    return await _montar(await _orcamento(oid))


@router.post("/cobranca/orcamentos/{oid}/link", status_code=201)
async def gerar_link(oid: str, dados: NovoLink, usuario: dict = Depends(pode)):
    """Link da Asaas com o valor escolhido (padrão: o saldo). O link anterior ainda ativo é desativado."""
    db = get_db()
    o = await _orcamento(oid)
    if o["situacao"] != "pendente":
        raise HTTPException(409, "Só dá para cobrar um orçamento fechado e ainda pendente.")
    v = round(dados.valor or o["saldo"], 2)
    if v > o["saldo"] + 0.001:
        raise HTTPException(422, f"O valor passa do saldo em aberto ({brl(o['saldo'])}).")
    if v < 5:
        raise HTTPException(422, "A Asaas aceita links a partir de R$ 5,00.")
    cid = str(uuid.uuid4())
    link = await asaas.criar_link(v, f"EstoqPrev - {o['mercadinho_nome']}",
                                  f"Produtos retirados no mercadinho {o['mercadinho_nome']} sem pagamento.", cid, DIAS_LINK)
    async for antigo in db.cobrancas.find({"orcamento_id": oid, "situacao": "ativa"}):
        await asaas.cancelar_link(antigo["asaas_id"])
        await db.cobrancas.update_one({"_id": antigo["_id"]}, {"$set": {"situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc)}})
    agora = datetime.now(timezone.utc)
    c = marca_teste({"_id": cid, "orcamento_id": oid, "pessoa_id": o["pessoa_id"], "mercadinho_id": o["mercadinho_id"],
                     "asaas_id": link["id"], "url": link["url"], "valor": v, "situacao": "ativa",
                     "vence_em": agora + timedelta(days=DIAS_LINK), "criado_em": agora,
                     "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    await db.cobrancas.insert_one(c)
    await registrar("link_pagamento_gerado", usuario, "orcamento", oid, {"valor": v, "asaas_id": link["id"]})
    return await _montar(o)


@router.post("/cobranca/pix-lote")
async def gerar_pix_lote(dados: PixLote, usuario: dict = Depends(pode)):
    """Cobrança em lote com Pix copia e cola ESTÁTICO (pedido do Marcone, 15/12/2026; Asaas ainda sem conta).

    Cada pendência marcada recebe um Pix do saldo em aberto, com um identificador próprio, e fica marcada para
    baixa manual (o Pix estático não avisa quando foi pago). Gerar de novo troca o Pix pelo do saldo atual.
    Uma pendência com problema não impede as outras."""
    par = await ler_parametros()
    if not (par["pix_chave"] and par["pix_nome"] and par["pix_cidade"]):
        raise HTTPException(422, "Preencha a chave Pix, o nome e a cidade de quem recebe em Parâmetros.")
    db = get_db()
    agora = datetime.now(timezone.utc)
    gerados, erros, validos = 0, [], []
    for oid in dict.fromkeys(dados.orcamento_ids):
        o = await db.orcamentos.find_one({"_id": oid})
        nome = (o or {}).get("pessoa_nome") or "Pessoa não identificada"
        if not o:
            erros.append({"orcamento_id": oid, "pessoa_nome": nome, "erro": "Orçamento não encontrado."})
            continue
        if o["situacao"] != "pendente" or o.get("saldo", 0) < 0.01:
            erros.append({"orcamento_id": oid, "pessoa_nome": nome, "erro": "Não está mais pendente."})
            continue
        validos.append(o)
    grupos: dict[str, list[dict]] = {}
    for o in validos:  # agrupar: a mesma pessoa vira um Pix só com o total
        grupos.setdefault(o["pessoa_id"] if dados.agrupar and o.get("pessoa_id") else o["_id"], []).append(o)
    ids_feitos = []
    # quem estava num Pix de grupo e ficou de fora volta na resposta (o Pix antigo deixa de valer para ele)
    antigos = {o["pix"]["grupo_id"] for o in validos if (o.get("pix") or {}).get("grupo_id")}
    for membros in grupos.values():
        base = {"gerado_em": agora, "gerado_por_id": usuario["_id"], "gerado_por_nome": usuario["nome"]}
        if len(membros) == 1:
            o = membros[0]
            ident = pix.txid("EP" + o["_id"])
            codigo = pix.copia_e_cola(par["pix_chave"], par["pix_nome"], par["pix_cidade"], o["saldo"], ident)
            await db.orcamentos.update_one({"_id": o["_id"]}, {"$set": {"baixa_manual": True, "pix": {
                **base, "codigo": codigo, "valor": round(o["saldo"], 2), "valor_parte": round(o["saldo"], 2), "identificador": ident}}})
        else:
            gid = uuid.uuid4().hex
            ident = pix.txid("EPG" + gid)
            total = round(sum(o["saldo"] for o in membros), 2)
            codigo = pix.copia_e_cola(par["pix_chave"], par["pix_nome"], par["pix_cidade"], total, ident)
            for o in membros:
                await db.orcamentos.update_one({"_id": o["_id"]}, {"$set": {"baixa_manual": True, "pix": {
                    **base, "codigo": codigo, "valor": total, "valor_parte": round(o["saldo"], 2), "identificador": ident,
                    "grupo_id": gid}}})
        gerados += 1
        ids_feitos += [o["_id"] for o in membros]
    afetados = [m["_id"] async for m in db.orcamentos.find({"pix.grupo_id": {"$in": list(antigos)}, "situacao": "pendente"})] if antigos else []
    atualizados = [await _montar(await _orcamento(oid)) for oid in ids_feitos]
    fora = [await _montar(await _orcamento(oid)) for oid in afetados if oid not in ids_feitos]
    await registrar("pix_cobranca_lote", usuario, "orcamento", None,
                    {"marcados": len(dados.orcamento_ids), "pix_gerados": gerados, "cobrancas": len(ids_feitos),
                     "agrupar": dados.agrupar, "erros": len(erros)})
    return {"gerados": gerados, "erros": erros, "pendencias": atualizados, "afetadas": fora, "gerado_em": agora,
            "gerado_por_nome": usuario["nome"],
            "recebedor": {"nome": par["pix_nome"], "cidade": par["pix_cidade"], "chave": pix.normalizar_chave(par["pix_chave"])}}


@router.post("/cobranca/baixa-pix")
async def baixa_pix(dados: BaixaPix, usuario: dict = Depends(pode)):
    """Baixa manual do Pix copia e cola (15/12/2026): quita o saldo de cada cobrança do Pix, como pagamento em Pix.

    Num Pix de grupo (várias cobranças da mesma pessoa), dar baixa de uma dá baixa de todas as do mesmo Pix.
    27/12/2026: as cobranças do grupo são gravadas ao mesmo tempo e a resposta traz só o necessário para tirá-las da
    lista (montar links, contatos e texto de cada uma deixava a baixa lenta). O pagamento tem referência fixa por
    Pix gerado: dois toques seguidos não registram duas vezes."""
    db = get_db()
    feitos, erros, vistos = [], [], set()
    for oid in dict.fromkeys(dados.orcamento_ids):
        if oid in vistos:
            continue
        o = await db.orcamentos.find_one({"_id": oid})
        nome = (o or {}).get("pessoa_nome") or "Pessoa não identificada"
        if not o or o["situacao"] != "pendente" or not o.get("pix"):
            erros.append({"orcamento_id": oid, "pessoa_nome": nome, "erro": "Não há Pix pendente para dar baixa."})
            continue
        membros = await _membros_pix(o)
        vistos.update(m["_id"] for m in membros)
        if not _pix_vale(membros):
            erros.append({"orcamento_id": oid, "pessoa_nome": nome, "erro": "O saldo mudou depois do Pix. Gere um Pix novo ou registre o pagamento à mão."})
            continue
        aplicados = await asyncio.gather(*[_baixar_pix(m, usuario) for m in membros])
        if not any(aplicados):
            erros.append({"orcamento_id": oid, "pessoa_nome": nome, "erro": "Este Pix já recebeu baixa."})
            continue
        feitos += [{"id": m["_id"], "pessoa_id": m["pessoa_id"], "pessoa_nome": m.get("pessoa_nome"), "situacao": "pago",
                    "valor": round(m["saldo"], 2), "saldo": 0} for m, ok in zip(membros, aplicados) if ok]
    return {"baixados": len(feitos), "valor": round(sum(f["valor"] for f in feitos), 2), "erros": erros, "pendencias": feitos}


async def _baixar_pix(o: dict, usuario: dict) -> bool:
    px = o["pix"]
    ok = await aplicar_pagamento(o, o["saldo"], "manual", f"pix-{o['_id']}-{px['gerado_em'].isoformat()}",
                                 {"forma": "pix", "observacao": f"Pix copia e cola {px['identificador']}",
                                  "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]})
    if ok:
        await registrar("baixa_pix", usuario, "orcamento", o["_id"], {"valor": o["saldo"], "identificador": px["identificador"]})
    return ok


@router.post("/cobranca/contatos", status_code=201)
async def registrar_contato(dados: NovoContato, usuario: dict = Depends(pode)):
    """Marca "Entrado em contato" (22/12/2026): quem, quando e por onde. Aparece na cobrança e no card da pessoa.

    Um Pix de grupo é um contato só, ligado a todas as cobranças dele. O mesmo toque repetido em até 2 minutos
    (o WhatsApp não abriu, tocou de novo) não conta duas vezes."""
    db = get_db()
    ids = list(dict.fromkeys(dados.orcamento_ids))
    orcs = [await _orcamento(oid) for oid in ids]
    if len({o["pessoa_id"] for o in orcs}) != 1:
        raise HTTPException(422, "O contato é de uma pessoa por vez.")
    agora = datetime.now(timezone.utc)
    repetido = await db.contatos_cobranca.find_one(
        {"pessoa_id": orcs[0]["pessoa_id"], "canal": dados.canal, "funcionario_id": usuario["_id"], "origem": None,
         "orcamento_ids": {"$all": ids, "$size": len(ids)}, "data": {"$gte": agora - timedelta(minutes=2)}})
    if not repetido:
        cid = str(uuid.uuid4())
        await db.contatos_cobranca.insert_one(marca_teste({
            "_id": cid, "pessoa_id": orcs[0]["pessoa_id"], "mercadinho_id": orcs[0]["mercadinho_id"], "orcamento_ids": ids,
            "canal": dados.canal, "data": agora, "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]}))
        await registrar("contato_cobranca", usuario, "pessoa", orcs[0]["pessoa_id"],
                        {"canal": dados.canal, "cobrancas": len(ids), "contato_id": cid})
    return {"pendencias": [await _montar(o) for o in orcs]}


@router.delete("/cobranca/contatos/{cid}")
async def desfazer_contato(cid: str, usuario: dict = Depends(pode)):
    """Tocou no ícone sem querer ou não conseguiu falar: tira a marca (fica na Auditoria)."""
    db = get_db()
    c = await db.contatos_cobranca.find_one_and_delete({"_id": cid})
    if not c:
        raise HTTPException(404, "Contato não encontrado.")
    await registrar("contato_cobranca_desfeito", usuario, "pessoa", c["pessoa_id"], {"canal": c["canal"], "data": c["data"]})
    return {"pendencias": [await _montar(o) async for o in db.orcamentos.find({"_id": {"$in": c["orcamento_ids"]}})]}


@router.put("/cobranca/orcamentos/{oid}/observacao")
async def salvar_observacao(oid: str, dados: ObservacaoCobranca, usuario: dict = Depends(pode)):
    """Observação livre de cada ocorrência (27/12/2026). É interna: não vai no WhatsApp nem no relatório em PDF."""
    db = get_db()
    o = await _orcamento(oid)
    antes = (o.get("observacao_cobranca") or {}).get("texto")
    texto = dados.texto.strip() or None
    if texto != antes:
        nova = {"texto": texto, "em": datetime.now(timezone.utc), "por_id": usuario["_id"], "por_nome": usuario["nome"]} if texto else None
        await db.orcamentos.update_one({"_id": oid}, {"$set": {"observacao_cobranca": nova}})
        await registrar("observacao_cobranca", usuario, "orcamento", oid, {"antes": antes, "depois": texto})
    return await _montar(await _orcamento(oid))


async def aplicar_pagamento(o: dict, valor_pago: float, origem: str, ref: str, extra: dict) -> bool:
    """Registra o pagamento (uma vez só por ref) e abate do saldo. Saldo zerado = recuperado."""
    db = get_db()
    agora = datetime.now(timezone.utc)
    doc = marca_teste({"_id": ref, "orcamento_id": o["_id"], "pessoa_id": o["pessoa_id"], "mercadinho_id": o["mercadinho_id"],
                       "mercadinho_nome": o["mercadinho_nome"], "valor": round(valor_pago, 2), "origem": origem,
                       "data": agora, **extra})
    try:
        await db.pagamentos.insert_one(doc)
    except Exception:  # já registrado (aviso repetido)
        return False
    o = await db.orcamentos.find_one_and_update({"_id": o["_id"]}, {"$inc": {"pago": round(valor_pago, 2)}}, return_document=True)
    recalcula(o)
    mud = {"saldo": o["saldo"]}
    if o["saldo"] <= 0.004 and o["situacao"] == "pendente":
        mud.update(situacao="pago", pago_em=agora)
        await db.cobrancas.update_many({"orcamento_id": o["_id"], "situacao": "ativa"}, {"$set": {"situacao": "cancelada", "cancelada_em": agora}})
    await db.orcamentos.update_one({"_id": o["_id"]}, {"$set": mud})
    return True


def _item_levado(o: dict, codigo: str) -> dict | None:
    return next((i for i in o["itens"] if i["produto_codigo"] == codigo and i.get("tipo") != "pago"), None)


@router.post("/cobranca/orcamentos/{oid}/itens/pagamento", status_code=201)
async def pagamento_item(oid: str, dados: PagamentoItem, usuario: dict = Depends(exige_alguma("cobranca", "ocorrencias"))):
    """Marca unidades de um produto da lista como pagas (pedido do Marcone, 05/12/2026).

    O valor é a quantidade x o preço cobrado do produto (já com o acréscimo) e abate do total do orçamento, como um
    pagamento registrado à mão. Nunca passa do saldo em aberto. A ocorrência só sai da Base de perdas quando a dívida
    inteira for quitada."""
    db = get_db()
    o = await _orcamento(oid)
    if o["situacao"] != "pendente":
        raise HTTPException(409, "Este orçamento não está pendente.")
    item = _item_levado(o, dados.produto_codigo)
    if not item:
        raise HTTPException(404, "Produto não está na lista deste orçamento.")
    falta = item["quantidade"] - (item.get("quantidade_paga") or 0)
    if falta <= 0:
        raise HTTPException(409, f"{item['produto_nome']} já está todo pago.")
    if dados.quantidade > falta:
        raise HTTPException(422, f"Falta pagar só {falta} de {item['produto_nome']}.")
    recalcula(o)
    v = min(round(dados.quantidade * item["preco_cobrado"], 2), o["saldo"])
    if v < 0.005:
        raise HTTPException(409, "Não há saldo em aberto para abater.")
    r = await db.orcamentos.update_one(
        {"_id": oid, "situacao": "pendente",
         "itens": {"$elemMatch": {"produto_codigo": dados.produto_codigo, "tipo": {"$ne": "pago"}}}},
        {"$inc": {"itens.$.quantidade_paga": dados.quantidade}})
    if not r.modified_count:
        raise HTTPException(409, "O orçamento mudou. Atualize a tela.")
    await aplicar_pagamento(o, v, "manual", f"item-{uuid.uuid4()}",
                            {"forma": dados.forma, "observacao": f"{dados.quantidade}x {item['produto_nome']}",
                             "produto_codigo": dados.produto_codigo, "item_quantidade": dados.quantidade,
                             "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]})
    await registrar("pagamento_item", usuario, "orcamento", oid,
                    {"produto": item["produto_nome"], "quantidade": dados.quantidade, "valor": v, "forma": dados.forma,
                     "total": dados.quantidade == falta})
    return saida(await _orcamento(oid))


async def estornar_pagamento(ref: str) -> bool:
    """Pagamento cancelado/estornado: tira do saldo pago e a dívida volta às pendências."""
    db = get_db()
    pag = await db.pagamentos.find_one_and_delete({"_id": ref})
    if not pag:
        return False
    inc: dict = {"pago": -pag["valor"]}
    filtro: dict = {"_id": pag["orcamento_id"]}
    if pag.get("item_quantidade") and pag.get("produto_codigo"):  # pagamento de produto: a unidade volta a "falta pagar"
        filtro["itens"] = {"$elemMatch": {"produto_codigo": pag["produto_codigo"], "tipo": {"$ne": "pago"}}}
        inc["itens.$.quantidade_paga"] = -pag["item_quantidade"]
    o = await db.orcamentos.find_one_and_update(filtro, {"$inc": inc}, return_document=True)
    if not o:
        o = await db.orcamentos.find_one_and_update({"_id": pag["orcamento_id"]}, {"$inc": {"pago": -pag["valor"]}}, return_document=True)
    recalcula(o)
    mud: dict = {"saldo": o["saldo"]}
    if o["situacao"] == "pago" and o["saldo"] > 0.004:
        mud.update(situacao="pendente", pago_em=None)
    await db.orcamentos.update_one({"_id": o["_id"]}, {"$set": mud})
    await db.pagamentos_estornados.insert_one({**pag, "estornado_em": datetime.now(timezone.utc)})
    return True


@router.post("/cobranca/orcamentos/{oid}/pagamentos", status_code=201)
async def pagamento_manual(oid: str, dados: PagamentoManual, usuario: dict = Depends(pode)):
    o = await _orcamento(oid)
    if o["situacao"] != "pendente":
        raise HTTPException(409, "Este orçamento não está pendente.")
    if dados.valor > o["saldo"] + 0.001:
        raise HTTPException(422, f"O valor passa do saldo em aberto ({brl(o['saldo'])}).")
    await aplicar_pagamento(o, dados.valor, "manual", f"manual-{uuid.uuid4()}",
                            {"forma": dados.forma, "observacao": dados.observacao,
                             "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]})
    await registrar("pagamento_registrado", usuario, "orcamento", oid, {"valor": dados.valor, "forma": dados.forma})
    return await _montar(await _orcamento(oid))


# ---------- webhook da Asaas (público, protegido pelo token) ----------

PAGOU = {"PAYMENT_CONFIRMED", "PAYMENT_RECEIVED"}
DESFEZ = {"PAYMENT_DELETED", "PAYMENT_REFUNDED", "PAYMENT_CHARGEBACK_REQUESTED", "PAYMENT_RECEIVED_IN_CASH_UNDONE"}


@router.post("/asaas/webhook")
async def webhook(request: Request, asaas_access_token: str | None = Header(default=None)):
    if not settings.asaas_webhook_token or asaas_access_token != settings.asaas_webhook_token:
        raise HTTPException(401, "Token do webhook inválido.")
    corpo = await request.json()
    db = get_db()
    evento, pay = corpo.get("event"), corpo.get("payment") or {}
    evento_id = corpo.get("id") or f"{evento}-{pay.get('id')}"
    try:
        await db.asaas_eventos.insert_one(marca_teste({"_id": evento_id, "evento": evento, "payment_id": pay.get("id"),
                                                       "recebido_em": datetime.now(timezone.utc), "corpo": corpo}))
    except Exception:
        return {"ok": True, "duplicado": True}
    c = None
    if pay.get("paymentLink"):
        c = await db.cobrancas.find_one({"asaas_id": pay["paymentLink"]})
    if not c and pay.get("externalReference"):
        c = await db.cobrancas.find_one({"_id": pay["externalReference"]})
    if not c:
        return {"ok": True, "ignorado": "cobrança não encontrada"}
    o = await db.orcamentos.find_one({"_id": c["orcamento_id"]})
    ref = f"asaas-{pay.get('id')}"
    if evento in PAGOU:
        novo = await aplicar_pagamento(o, float(pay.get("value") or c["valor"]), "asaas", ref,
                                       {"asaas_payment_id": pay.get("id"), "cobranca_id": c["_id"],
                                        "forma": (pay.get("billingType") or "").lower() or None})
        if novo:
            await db.cobrancas.update_one({"_id": c["_id"]}, {"$set": {"situacao": "paga", "paga_em": datetime.now(timezone.utc)}})
            await registrar("pagamento_asaas", None, "orcamento", o["_id"], {"valor": pay.get("value"), "evento": evento})
        return {"ok": True, "aplicado": novo}
    if evento in DESFEZ:
        desfeito = await estornar_pagamento(ref)
        await db.cobrancas.update_one({"_id": c["_id"]}, {"$set": {"situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc)}})
        if desfeito:
            await registrar("pagamento_asaas_desfeito", None, "orcamento", o["_id"], {"evento": evento})
        return {"ok": True, "estornado": desfeito}
    if evento == "PAYMENT_OVERDUE":
        await db.cobrancas.update_one({"_id": c["_id"], "situacao": "ativa"}, {"$set": {"situacao": "vencida"}})
    return {"ok": True}


# ---------- indicadores (4.3) ----------

@router.get("/cobranca/indicadores")
async def indicadores(de: date | None = None, ate: date | None = None, mercadinho_id: str | None = None,
                      _: dict = Depends(pode)):
    db = get_db()
    fuso = ZoneInfo(settings.fuso)
    fp: dict = {}
    if de or ate:
        fp["data"] = {}
        if de:
            fp["data"]["$gte"] = datetime.combine(de, datetime.min.time(), fuso)
        if ate:
            fp["data"]["$lte"] = datetime.combine(ate, datetime.max.time(), fuso)
    fo: dict = {"situacao": "pendente"}
    if mercadinho_id:
        fp["mercadinho_id"] = mercadinho_id
        fo["mercadinho_id"] = mercadinho_id
    if de or ate:
        fo["fechado_em"] = {k: v for k, v in fp["data"].items()}
    por: dict[str, dict] = {}

    def g(mid, nome):
        return por.setdefault(mid, {"mercadinho_id": mid, "mercadinho_nome": nome, "recuperado": 0.0, "pendente": 0.0, "pessoas": set()})
    async for p in db.pagamentos.find(fp):
        x = g(p["mercadinho_id"], p.get("mercadinho_nome"))
        x["recuperado"] = round(x["recuperado"] + p["valor"], 2)
    async for o in db.orcamentos.find(fo):
        x = g(o["mercadinho_id"], o.get("mercadinho_nome"))
        x["pendente"] = round(x["pendente"] + o.get("saldo", 0), 2)
        x["pessoas"].add(o.get("pessoa_id") or o["_id"])  # pessoas, não cobranças (27/12/2026)
    for x in por.values():
        x["pessoas_pendentes"] = len(x.pop("pessoas"))
    lista = sorted(por.values(), key=lambda x: x["mercadinho_nome"] or "")
    return {"recuperado": round(sum(x["recuperado"] for x in lista), 2), "pendente": round(sum(x["pendente"] for x in lista), 2),
            "por_mercadinho": lista}
