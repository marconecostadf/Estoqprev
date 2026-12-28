"""Prevenção de perdas, modelo novo (aprovado pelo Marcone em 27/12/2026).

Três telas sobre os mesmos dados de antes (nada é convertido; o modelo anterior continua funcionando, ver modelo.py):
- Câmeras, aba Identificar: pessoas que ainda ninguém sabe quem são (quem vê as câmeras envia a foto ao síndico);
- Pessoas e cobrança: só pessoas já identificadas, em "Cobrar" ou "Encerrados", e a página de cobrança de cada uma;
- Resultados (só administrador): levado = recebido + a receber + perda definitiva.

Só o administrador desiste de uma cobrança. A desistência não apaga nada e pode ser desfeita.
"""
import re
import unicodedata
import uuid
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import asaas
from ..auditoria import registrar
from ..db import get_db
from ..security import exige, exige_alguma, so_administrador
from ..util import saida
from .cobranca import _montar, _vencer_links, aplicar_pagamento
from .perdas import _limite
from .pessoas import _pessoa, _pessoa_saida, brl, eh_pago

router = APIRouter(tags=["prevenção de perdas"])
pode_identificar = exige_alguma("ocorrencias", "sindicos")
pode_pessoas = exige_alguma("pessoas", "cobranca")
pode_cobrar = exige("cobranca")

ORDEM_IDENTIFICAR = {"enviar": 0, "aguardando": 1, "nao_reconheceu": 2}


class PagamentoPessoa(BaseModel):
    valor: float = Field(gt=0)
    forma: Literal["dinheiro", "pix", "cartao", "outro"]
    observacao: str | None = Field(default=None, max_length=200)


class Desistencia(BaseModel):
    motivo: str = Field(default="", max_length=300)


def _utc(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


def identificada(p: dict) -> bool:
    """Dá para cobrar: tem nome, telefone ou um responsável."""
    return any(p.get(k) for k in ("nome", "telefone", "responsavel_nome", "responsavel_telefone"))


def _bate(p: dict, busca: str) -> bool:
    t = _sem_acento(busca.strip())
    num = re.fullmatch(r"(?:pessoa\s*)?#?\s*(\d+)", t)
    if num and p.get("numero") == int(num.group(1)):
        return True
    texto = _sem_acento(" ".join(str(p.get(k) or "") for k in ("nome", "apartamento", "responsavel_nome")))
    digitos = re.sub(r"\D", "", t)
    fones = f"{p.get('telefone') or ''} {p.get('responsavel_telefone') or ''}"
    return t in texto or (len(digitos) >= 4 and digitos in fones)


async def _pessoas(mercadinho_id: str | None, busca: str | None) -> list[dict]:
    """Todas as pessoas do filtro, com as dívidas e as ocorrências, e em qual lista cada uma está:
    identificar (ninguém sabe quem é), cobrar (identificada e devendo) ou encerrados (o resto)."""
    db = get_db()
    filtro = {"mercadinho_id": mercadinho_id} if mercadinho_id else {}
    pessoas = [p async for p in db.pessoas.find(filtro) if not (busca and busca.strip()) or _bate(p, busca)]
    ids = {"$in": [p["_id"] for p in pessoas]}
    orcs: dict[str, list] = {}
    async for o in db.orcamentos.find({"pessoa_id": ids}, {"itens": 0, "alteracoes": 0}):
        orcs.setdefault(o["pessoa_id"], []).append(o)
    ocs: dict[str, list] = {}
    async for o in db.ocorrencias.find({"pessoa_id": ids}, {"pessoa_id": 1, "numero": 1, "data_hora": 1, "situacao": 1}).sort("data_hora", -1):
        ocs.setdefault(o["pessoa_id"], []).append(o)
    lista = []
    for p in pessoas:
        do, dc = orcs.get(p["_id"], []), ocs.get(p["_id"], [])
        concluidas = [o for o in dc if o["situacao"] == "concluida"]
        if dc and not concluidas and not any(o["situacao"] != "aberto" for o in do):
            continue  # criada numa ocorrência que ainda está sendo registrada: aparece quando concluir
        pendentes = [o for o in do if o["situacao"] == "pendente"]
        fechadas = [o for o in do if o["situacao"] in ("pago", "cancelado")]
        onde = ("cobrar" if pendentes else "encerrados") if identificada(p) else \
            "encerrados" if fechadas and not pendentes else "identificar"
        lista.append({"doc": p, "lista": onde, "ocorrencias": concluidas, "pendentes": pendentes, "fechadas": fechadas})
    return lista


def _base(x: dict) -> dict:
    """O que as listas mostram da pessoa (sem observação nem dados que a lista não usa)."""
    p = _pessoa_saida(x["doc"])
    d = {k: p.get(k) for k in ("id", "numero", "nome", "rotulo", "mercadinho_id", "mercadinho_nome", "apartamento",
                               "telefone", "responsavel_nome", "responsavel_telefone", "tem_foto", "foto_v")}
    return {**d, "ocorrencias": len(x["ocorrencias"]), "reincidente": len(x["ocorrencias"]) >= 2}


async def _mercadinhos() -> list[dict]:
    return [{"id": m["_id"], "nome": m["nome"], "sindico_nome": m.get("sindico_nome"), "sindico_telefone": m.get("sindico_telefone")}
            async for m in get_db().mercadinhos.find({"ativo": {"$ne": False}}).sort("nome", 1)]


@router.get("/prevencao/identificar")
async def identificar(mercadinho_id: str | None = None, _: dict = Depends(pode_identificar)):
    """Quem ainda ninguém sabe quem é. Primeiro quem falta enviar, depois quem espera há mais tempo."""
    db = get_db()
    itens = [x for x in await _pessoas(mercadinho_id, None) if x["lista"] == "identificar"]
    envios: dict[str, list] = {}
    async for e in db.envios_sindico.find({"pessoa_id": {"$in": [x["doc"]["_id"] for x in itens]}}).sort("data", -1):
        envios.setdefault(e["pessoa_id"], []).append(e)
    agora, res = datetime.now(timezone.utc), []
    for x in itens:
        dela = envios.get(x["doc"]["_id"], [])
        aguardando = next((e for e in dela if (e.get("situacao") or "aguardando") == "aguardando"), None)
        e = aguardando or (dela[0] if dela else None)
        situacao = "aguardando" if aguardando else "nao_reconheceu" if e and e.get("resultado") == "nao_reconheceu" else "enviar"
        ultima = x["ocorrencias"][0] if x["ocorrencias"] else None
        res.append({**_base(x), "situacao": situacao,
                    "ocorrencia": {"id": ultima["_id"], "numero": ultima.get("numero"), "data_hora": ultima["data_hora"]} if ultima else None,
                    "envio": {"id": e["_id"], "data": e["data"], "vezes": 1 + len(e.get("reenvios") or []), "sindico_nome": e.get("sindico_nome"),
                              "respondido_em": e.get("respondido_em"), "funcionario_nome": e.get("funcionario_nome"),
                              "dias": max(0, (agora - _utc(e["data"])).days)} if e else None})
    res.sort(key=lambda p: (ORDEM_IDENTIFICAR[p["situacao"]], _utc(p["envio"]["data"]) if p["envio"] else agora, p["numero"] or 0))
    return {"pessoas": res, "mercadinhos": await _mercadinhos()}


@router.get("/prevencao/pessoas")
async def pessoas_e_cobranca(mercadinho_id: str | None = None, busca: str | None = None, _: dict = Depends(pode_pessoas)):
    """Pessoas identificadas: quem falta pagar (maior valor primeiro) e quem já encerrou (pagou ou houve desistência)."""
    db = get_db()
    itens = await _pessoas(mercadinho_id, busca)
    contatos: dict[str, dict] = {}
    async for c in db.contatos_cobranca.find({"pessoa_id": {"$in": [x["doc"]["_id"] for x in itens if x["lista"] == "cobrar"]}},
                                            {"pessoa_id": 1, "data": 1, "canal": 1, "origem": 1}).sort("data", -1):
        contatos.setdefault(c["pessoa_id"], c)
    cobrar, encerrados = [], []
    for x in itens:
        if x["lista"] == "cobrar":
            c = contatos.get(x["doc"]["_id"])
            cobrar.append({**_base(x), "deve": round(sum(o.get("saldo", 0) for o in x["pendentes"]), 2), "cobrancas": len(x["pendentes"]),
                           "orcamento_ids": [o["_id"] for o in x["pendentes"]],
                           "aguarda_baixa": any(o.get("baixa_manual") for o in x["pendentes"]),
                           "contato": {k: c.get(k) for k in ("data", "canal", "origem")} if c else None})
        elif x["lista"] == "encerrados":
            f = x["fechadas"]
            datas = [_utc(d) for o in f if (d := o.get("pago_em") if o["situacao"] == "pago" else o.get("cancelado_em"))]
            encerrados.append({**_base(x), "pago": round(sum(o.get("pago") or 0 for o in f), 2),
                               "desistido": round(sum(o.get("saldo") or 0 for o in f if o["situacao"] == "cancelado"), 2),
                               "encerrado_em": max(datas) if datas else None})
    cobrar.sort(key=lambda p: (-p["deve"], p["rotulo"]))
    antigo = datetime(1970, 1, 1, tzinfo=timezone.utc)
    encerrados.sort(key=lambda p: p["encerrado_em"] or antigo, reverse=True)
    return {"cobrar": cobrar, "encerrados": encerrados, "total": round(sum(p["deve"] for p in cobrar), 2),
            "sem_identificar": sum(1 for x in itens if x["lista"] == "identificar"), "mercadinhos": await _mercadinhos()}


# ---------- a cobrança de uma pessoa ----------

async def _cobranca(pid: str) -> dict:
    db = get_db()
    await _vencer_links()
    p = await _pessoa(pid)
    orcs = [o async for o in db.orcamentos.find({"pessoa_id": pid, "situacao": {"$ne": "aberto"}})]
    ids = [o["_id"] for o in orcs]
    ocs = {o["_id"]: o async for o in db.ocorrencias.find({"pessoa_id": pid}, {"numero": 1, "data_hora": 1, "mercadinho_nome": 1, "situacao": 1})}
    contatos = [c async for c in db.contatos_cobranca.find({"pessoa_id": pid}).sort("data", -1)]

    def ocorrencia(o: dict) -> dict | None:
        oc = ocs.get(o.get("ocorrencia_id"))
        if not oc:
            return None
        return {"id": oc["_id"], "numero": oc.get("numero"), "data_hora": oc["data_hora"], "mercadinho_nome": oc.get("mercadinho_nome"),
                "conferencias": [saida(c) for c in contatos if c.get("ocorrencia_id") == oc["_id"]
                                 and c.get("origem") == "conferencia" and not c.get("desatualizada")]}
    pendencias = [{**await _montar(o), "ocorrencia": ocorrencia(o)} for o in orcs if o["situacao"] == "pendente"]
    pendencias.sort(key=lambda o: _utc(o["evento_em"]))
    encerradas = [{"id": o["_id"], "situacao": o["situacao"], "total": o.get("total"), "pago": o.get("pago") or 0,
                   "saldo": o.get("saldo") or 0, "em": o.get("pago_em") if o["situacao"] == "pago" else o.get("cancelado_em"),
                   "desistida": bool(o.get("desistida")), "motivo": ((o.get("desistencias") or [{}])[-1]).get("motivo"),
                   "ocorrencia": ocorrencia(o)} for o in orcs if o["situacao"] in ("pago", "cancelado")]

    hist = [{"tipo": "conferencia" if c.get("origem") == "conferencia" else c["canal"], "data": c["data"], "por_nome": c.get("funcionario_nome"),
             "ocorrencia_numero": (ocs.get(c.get("ocorrencia_id")) or {}).get("numero")} for c in contatos]
    async for x in db.pagamentos.find({"orcamento_id": {"$in": ids}}):
        hist.append({"tipo": "pagamento", "data": x["data"], "valor": x["valor"], "por_nome": x.get("funcionario_nome"),
                     "forma": x.get("forma") or x.get("origem"), "observacao": x.get("observacao")})
    async for x in db.cobrancas.find({"orcamento_id": {"$in": ids}}):
        hist.append({"tipo": "link", "data": x["criado_em"], "valor": x["valor"], "por_nome": x.get("criado_por_nome"), "situacao": x["situacao"]})
    pix_vistos: set = set()
    for o in orcs:
        px = o.get("pix")
        if px and px["identificador"] not in pix_vistos:
            pix_vistos.add(px["identificador"])
            hist.append({"tipo": "pix", "data": px["gerado_em"], "valor": px["valor"], "por_nome": px.get("gerado_por_nome")})
        numero = (ocs.get(o.get("ocorrencia_id")) or {}).get("numero")
        for d in o.get("desistencias") or []:
            hist.append({"tipo": "desistencia", "data": d["em"], "valor": d["valor"], "por_nome": d["por_nome"],
                         "observacao": d.get("motivo"), "ocorrencia_numero": numero})
            if d.get("desfeita_em"):
                hist.append({"tipo": "retomada", "data": d["desfeita_em"], "valor": d["valor"], "por_nome": d.get("desfeita_por_nome"),
                             "ocorrencia_numero": numero})
    hist.sort(key=lambda h: _utc(h["data"]), reverse=True)
    concluidas = sum(1 for o in ocs.values() if o["situacao"] == "concluida")
    return {"pessoa": {**_pessoa_saida(p), "ocorrencias": concluidas, "reincidente": concluidas >= 2},
            "pendencias": pendencias, "encerradas": encerradas, "total": round(sum(o["saldo"] for o in pendencias), 2),
            "contatos": [saida(c) for c in contatos], "historico": hist}


@router.get("/cobranca/pessoas/{pid}")
async def cobranca_da_pessoa(pid: str, _: dict = Depends(pode_cobrar)):
    return await _cobranca(pid)


@router.post("/cobranca/pessoas/{pid}/pagamentos", status_code=201)
async def pagamento_da_pessoa(pid: str, dados: PagamentoPessoa, usuario: dict = Depends(pode_cobrar)):
    """Pagamento recebido por fora, no total da pessoa: abate da ocorrência mais antiga para a mais nova."""
    db = get_db()
    orcs = [o async for o in db.orcamentos.find({"pessoa_id": pid, "situacao": "pendente"})]
    if not orcs:
        raise HTTPException(409, "Esta pessoa não tem cobrança em aberto.")
    datas = {o["_id"]: o["data_hora"] async for o in db.ocorrencias.find({"pessoa_id": pid}, {"data_hora": 1})}
    orcs.sort(key=lambda o: _utc(datas.get(o.get("ocorrencia_id")) or o.get("fechado_em") or o["criado_em"]))
    deve, resta = round(sum(o["saldo"] for o in orcs), 2), round(dados.valor, 2)
    if resta > deve + 0.001:
        raise HTTPException(422, f"O valor passa do que a pessoa deve ({brl(deve)}).")
    if resta < 0.01:
        raise HTTPException(422, "Informe o valor recebido.")
    for o in orcs:
        parte = min(resta, round(o["saldo"], 2))
        if parte < 0.01:
            continue
        await aplicar_pagamento(o, parte, "manual", f"manual-{uuid.uuid4()}",
                                {"forma": dados.forma, "observacao": dados.observacao,
                                 "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]})
        await registrar("pagamento_registrado", usuario, "orcamento", o["_id"], {"valor": parte, "forma": dados.forma})
        resta = round(resta - parte, 2)
        if resta < 0.01:
            break
    return await _cobranca(pid)


@router.post("/cobranca/pessoas/{pid}/desistir")
async def desistir(pid: str, dados: Desistencia, usuario: dict = Depends(so_administrador)):
    """Só o administrador. O que falta pagar vira perda definitiva; o que já foi recebido continua recebido e o
    produto continua contando como levado (reposição). Pode ser desfeito em /retomar."""
    db = get_db()
    p = await _pessoa(pid)
    agora, feitos, valor = datetime.now(timezone.utc), 0, 0.0
    async for o in db.orcamentos.find({"pessoa_id": pid, "situacao": "pendente"}):
        async for c in db.cobrancas.find({"orcamento_id": o["_id"], "situacao": "ativa"}):
            await asaas.cancelar_link(c["asaas_id"])
            await db.cobrancas.update_one({"_id": c["_id"]}, {"$set": {"situacao": "cancelada", "cancelada_em": agora}})
        r = await db.orcamentos.update_one(
            {"_id": o["_id"], "situacao": "pendente", "pago": o.get("pago", 0)},
            {"$set": {"situacao": "cancelado", "desistida": True, "cancelado_em": agora, "cancelado_por_nome": usuario["nome"]},
             "$push": {"desistencias": {"em": agora, "por_id": usuario["_id"], "por_nome": usuario["nome"],
                                        "motivo": dados.motivo.strip() or None, "valor": o["saldo"]}}})
        if r.modified_count:
            feitos, valor = feitos + 1, valor + o["saldo"]
    if not feitos:
        raise HTTPException(409, "Esta pessoa não tem cobrança em aberto.")
    await registrar("cobranca_desistida", usuario, "pessoa", pid,
                    {"pessoa": p.get("nome"), "cobrancas": feitos, "valor": round(valor, 2), "motivo": dados.motivo.strip() or None})
    return await _cobranca(pid)


@router.post("/cobranca/pessoas/{pid}/retomar")
async def retomar(pid: str, usuario: dict = Depends(so_administrador)):
    """Desfaz a desistência: as cobranças voltam a ficar em aberto, com o mesmo saldo."""
    db = get_db()
    await _pessoa(pid)
    agora, feitos = datetime.now(timezone.utc), 0
    async for o in db.orcamentos.find({"pessoa_id": pid, "situacao": "cancelado", "desistida": True}):
        historico = o["desistencias"]
        historico[-1].update(desfeita_em=agora, desfeita_por_nome=usuario["nome"])
        r = await db.orcamentos.update_one({"_id": o["_id"], "situacao": "cancelado"},
                                           {"$set": {"situacao": "pendente", "desistida": False, "desistencias": historico},
                                            "$unset": {"cancelado_em": "", "cancelado_por_nome": ""}})
        feitos += r.modified_count
    if not feitos:
        raise HTTPException(409, "Não há desistência para desfazer.")
    await registrar("cobranca_retomada", usuario, "pessoa", pid, {"cobrancas": feitos})
    return await _cobranca(pid)


# ---------- resultados (só administrador) ----------

@router.get("/prevencao/resultados")
async def resultados(de: date | None = None, ate: date | None = None, mercadinho_id: str | None = None,
                     _: dict = Depends(so_administrador)):
    """levado = recebido + a receber + perda definitiva, pelo dia da ocorrência e com a taxa de serviço (o valor
    cobrado). Dívida antiga sem ocorrência entra pelo dia em que foi fechada. `recebido_no_periodo` é pelo dia do
    pagamento, seja qual for o dia da ocorrência."""
    db = get_db()
    periodo = {**({"$gte": _limite(de)} if de else {}), **({"$lt": _limite(ate, True)} if ate else {})}
    fm = {"mercadinho_id": mercadinho_id} if mercadinho_id else {}
    ocs = {o["_id"]: o async for o in db.ocorrencias.find(
        {**fm, "situacao": "concluida", **({"data_hora": periodo} if periodo else {})}, {"mercadinho_nome": 1})}
    colunas = ("levado", "recebido", "a_receber", "perda")
    total, por, produtos, pessoas = dict.fromkeys(colunas, 0.0), {}, {}, set()
    filtro = {**fm, "situacao": {"$in": ["pendente", "pago", "cancelado"]},
              "$or": [{"ocorrencia_id": {"$in": list(ocs)}},
                      {"ocorrencia_id": None, **({"fechado_em": periodo} if periodo else {"fechado_em": {"$ne": None}})}]}
    async for o in db.orcamentos.find(filtro):
        pago = round(o.get("pago") or 0, 2)
        falta = max(round((o.get("total") or 0) - pago, 2), 0.0)
        v = {"levado": round(pago + falta, 2), "recebido": pago, "a_receber": falta if o["situacao"] == "pendente" else 0.0,
             "perda": falta if o["situacao"] == "cancelado" else 0.0}
        if o["situacao"] == "pago":  # quitado: diferença de centavos não vira pendência
            v["levado"] = pago
        m = por.setdefault(o["mercadinho_id"], {"mercadinho_id": o["mercadinho_id"], "mercadinho_nome": o.get("mercadinho_nome"),
                                                "ocorrencias": 0, **dict.fromkeys(colunas, 0.0)})
        m["ocorrencias"] += 1 if o.get("ocorrencia_id") else 0
        for k in colunas:
            m[k], total[k] = round(m[k] + v[k], 2), round(total[k] + v[k], 2)
        if o["situacao"] == "pendente":
            pessoas.add(o["pessoa_id"])
        for i in o["itens"]:
            if not eh_pago(i):
                x = produtos.setdefault(i["produto_codigo"], {"produto_codigo": i["produto_codigo"], "produto_nome": i.get("produto_nome"),
                                                              "quantidade": 0, "valor": 0.0})
                x["quantidade"] += i["quantidade"]
                x["valor"] = round(x["valor"] + i["quantidade"] * (i.get("preco_venda") or 0), 2)
    recebido = 0.0
    async for x in db.pagamentos.find({**fm, **({"data": periodo} if periodo else {})}, {"valor": 1}):
        recebido += x["valor"]
    return {**total, "ocorrencias": len(ocs), "pessoas_devendo": len(pessoas), "recebido_no_periodo": round(recebido, 2),
            "por_mercadinho": sorted(por.values(), key=lambda m: -m["levado"]),
            "produtos": sorted(produtos.values(), key=lambda p: (-p["quantidade"], -p["valor"]))[:20],
            "mercadinhos": await _mercadinhos()}
