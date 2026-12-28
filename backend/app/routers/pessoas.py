"""Fase 4 — Pessoas (quem levou produto sem pagar), orçamento (4.1) e identificação pelo síndico (4.4).

Regras combinadas com o Marcone (30/11/2026):
- a pessoa é ligada a um mercadinho; a foto (das câmeras do mercado) é obrigatória; nome, telefone e apartamento
  são opcionais (muitas vezes só se sabe quem é depois que o síndico responde);
- o vídeo do momento entra por upload (só no PC), até 50 MB;
- não há permissão especial para a foto: quem acessa pessoas ou cobrança vê;
- foto e vídeo são apagados N dias (Parâmetros, padrão 90) depois que a dívida é paga;
- orçamento: produtos da tabela de preços do mercadinho, pelo preço de venda; arrastar no PC, tocar no celular;
  ao fechar, entra o percentual de acréscimo dos Parâmetros (sempre, desde a 1ª cobrança) e os itens viram
  "furto/pendente"; quando o saldo zera, viram "recuperado";
- síndico: recebe só a foto, sem a lista de produtos, pedindo a identificação; cada envio fica registrado.

Reincidentes (02/12/2026): cada pessoa ganha um número ("Pessoa #12") enquanto não tem nome, e uma ou mais
assinaturas do rosto (coleção `rostos`), usadas para sugerir quem é numa ocorrência nova (só no mesmo mercadinho).
Quem nunca foi identificado (sem nome) tem fotos, vídeos e assinaturas apagados depois de N dias (Parâmetros,
padrão 180) sem ocorrência nova; o histórico de valores fica.
"""
import asyncio
import re
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from typing import Literal

from pydantic import BaseModel, Field

from .. import asaas, midias, rostos
from ..auditoria import registrar
from ..calculos import valor
from ..config import settings
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..security import exige, exige_alguma, exige_no_modelo
from ..util import saida
from .mercadinhos import telefone_br
from .parametros import ler_parametros

router = APIRouter(tags=["pessoas e orçamento"])
pode = exige("pessoas")
pode_ver = exige_alguma("pessoas", "cobranca", "ocorrencias")
# 27/12/2026: no modelo novo, quem cobra também altera a ocorrência; quem cobra e quem vê as câmeras corrigem a ficha
pode_orcar = exige_no_modelo(("pessoas", "ocorrencias"), ("cobranca",))
pode_editar = exige_no_modelo(("pessoas",), ("cobranca", "ocorrencias"))
pode_ver_foto = exige_no_modelo(("pessoas", "cobranca", "ocorrencias"), ("sindicos",))

SITUACOES = {"aberto": "Em montagem", "pendente": "Evento/pendente", "pago": "Recuperado", "cancelado": "Cancelado"}


def brl(v: float) -> str:
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def whatsapp_url(telefone: str | None, texto: str) -> str:
    return f"https://wa.me/{telefone or ''}?text={quote(texto)}"


def whatsapp_web_url(telefone: str | None, texto: str) -> str:
    """WhatsApp Web (PC): abre direto a conversa no navegador, sem passar pela página do wa.me."""
    fone = f"phone={telefone}&" if telefone else ""
    return f"https://web.whatsapp.com/send?{fone}text={quote(texto)}"


class ContatoPessoa(BaseModel):
    canal: Literal["whatsapp", "telefone"]


class PessoaEdicao(BaseModel):
    nome: str | None = Field(default=None, max_length=120)
    telefone: str | None = Field(default=None, max_length=30)
    apartamento: str | None = Field(default=None, max_length=40)
    observacao: str | None = Field(default=None, max_length=500)
    # Quem responde pela dívida quando não é a pessoa da foto (ex.: menor de idade): nome e WhatsApp de um maior.
    responsavel_nome: str | None = Field(default=None, max_length=120)
    responsavel_telefone: str | None = Field(default=None, max_length=30)
    responsavel_parentesco: str | None = Field(default=None, max_length=60)


class ItemOrcamento(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0, le=999)
    # retirado = levou sem pagar (é cobrado); pago = passou e pagou no caixa (abate do valor não pago)
    tipo: Literal["retirado", "pago"] = "retirado"


class ItensOrcamento(BaseModel):
    itens: list[ItemOrcamento]
    motivo: str | None = Field(default=None, max_length=300)


class EnvioSindico(BaseModel):
    canal: str = Field(pattern="^(compartilhar|whatsapp_pc)$")


async def _pessoa(pid: str) -> dict:
    p = await get_db().pessoas.find_one({"_id": pid})
    if not p:
        raise HTTPException(404, "Pessoa não encontrada.")
    return p


def rotulo(p: dict) -> str:
    """Nome, ou "Pessoa #12" enquanto ninguém sabe quem é."""
    return p.get("nome") or (f"Pessoa #{p['numero']}" if p.get("numero") else "Pessoa não identificada")


def versao_foto(p: dict | None) -> str | None:
    """Muda quando a foto é trocada: a tela sabe se a miniatura que já baixou ainda vale."""
    return ((p or {}).get("foto_id") or "")[-10:] or None


def _pessoa_saida(p: dict) -> dict:
    d = saida(dict(p))
    d["rotulo"] = rotulo(p)
    d["tem_foto"] = bool(p.get("foto_id"))
    d["foto_v"] = versao_foto(p)
    d["tem_video"] = bool(p.get("video_id"))
    d["outras_fotos"] = [{"id": f["id"], "de": f.get("de"), "em": f.get("em")} for f in p.get("outras_fotos") or []]
    for k in ("foto_id", "video_id", "assinatura_verificada", "outros_videos"):
        d.pop(k, None)
    return d


async def proximo_numero(colecao: str) -> int:
    ult = await get_db()[colecao].find_one({"numero": {"$type": "int"}}, sort=[("numero", -1)], projection={"numero": 1})
    return (ult or {}).get("numero", 0) + 1


async def inserir_numerado(colecao: str, doc: dict) -> dict:
    """Insere com o próximo número livre (índice único em `numero`; tenta de novo se dois salvarem juntos)."""
    from pymongo.errors import DuplicateKeyError
    for _ in range(20):
        doc["numero"] = await proximo_numero(colecao)
        try:
            await get_db()[colecao].insert_one(doc)
            return doc
        except DuplicateKeyError:
            continue
    raise HTTPException(409, "Tente de novo.")


async def numerar_pessoas_antigas() -> None:
    """Quem foi cadastrado antes dos números ganha um, pela ordem de cadastro."""
    db = get_db()
    async for p in db.pessoas.find({"numero": {"$exists": False}}).sort("criado_em", 1):
        n = await proximo_numero("pessoas")
        await db.pessoas.update_one({"_id": p["_id"], "numero": {"$exists": False}}, {"$set": {"numero": n}})


# ---------- assinaturas do rosto ----------

async def guardar_assinaturas(pessoa: dict, vetores: list, origem: str, ocorrencia_id: str | None = None) -> None:
    if not vetores:
        return
    agora = datetime.now(timezone.utc)
    await get_db().rostos.insert_many([marca_teste({
        "_id": str(uuid.uuid4()), "pessoa_id": pessoa["_id"], "mercadinho_id": pessoa["mercadinho_id"], "vetor": v,
        "origem": origem, "ocorrencia_id": ocorrencia_id, "criado_em": agora}) for v in vetores])


async def assinaturas_do_mercadinho(mercadinho_id: str) -> dict[str, list]:
    """{pessoa_id: [vetores]} das pessoas do mercadinho. Quem ainda não tem assinatura (cadastro antigo) ganha uma,
    tirada da foto do cadastro, na primeira vez."""
    db = get_db()
    async for p in db.pessoas.find({"mercadinho_id": mercadinho_id, "foto_id": {"$ne": None},
                                    "assinatura_verificada": {"$ne": True}}):
        if not await db.rostos.count_documents({"pessoa_id": p["_id"]}, limit=1):
            try:
                v = await rostos.assinatura_da_foto((await midias.ler(p["foto_id"]))[0])
            except HTTPException:
                v = None
            if v:
                await guardar_assinaturas(p, [v], "cadastro")
        await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"assinatura_verificada": True}})
    por_pessoa: dict[str, list] = {}
    async for r in db.rostos.find({"mercadinho_id": mercadinho_id}, {"pessoa_id": 1, "vetor": 1}):
        por_pessoa.setdefault(r["pessoa_id"], []).append(r["vetor"])
    return por_pessoa


def eh_pago(i: dict) -> bool:
    return i.get("tipo") == "pago"


def preco_com_acrescimo(preco: float | None, pct: float | None) -> float:
    """Preço do produto já com o acréscimo da cobrança (03/12/2026: o acréscimo entra direto no preço, não numa linha)."""
    return round((preco or 0) * (1 + (pct or 0) / 100) + 1e-9, 2)


def recalcula(o: dict) -> dict:
    """Cada produto retirado vale o preço de venda com o acréscimo (percentual guardado no orçamento) já embutido.
    O que foi pago no caixa abate pelo preço normal (o que a pessoa pagou). Total = retirado - pago no caixa.
    `acrescimo` só informa quanto do total veio do acréscimo. Saldo = total - pagamentos da Cobrança."""
    pct = o.get("percentual_acrescimo") or 0
    for i in o["itens"]:
        i["preco_cobrado"] = (i.get("preco_venda") or 0) if eh_pago(i) else preco_com_acrescimo(i.get("preco_venda"), pct)
    ret = round(sum(valor(i["quantidade"], i["preco_cobrado"]) for i in o["itens"] if not eh_pago(i)), 2)
    base = round(sum(valor(i["quantidade"], i.get("preco_venda") or 0) for i in o["itens"] if not eh_pago(i)), 2)
    abat = round(sum(valor(i["quantidade"], i["preco_cobrado"]) for i in o["itens"] if eh_pago(i)), 2)
    total = max(round(ret - abat, 2), 0.0)
    o["valor_retirado"], o["valor_abatido"] = ret, abat
    o["subtotal"], o["acrescimo"], o["total"] = total, round(ret - base, 2), total
    o["saldo"] = round(o["total"] - (o.get("pago") or 0), 2)
    o["unidades"] = sum(i["quantidade"] for i in o["itens"] if not eh_pago(i))
    return o


async def orcamento_aberto(pessoa: dict, usuario: dict) -> dict:
    """O orçamento em montagem da pessoa (cria um se não houver)."""
    db = get_db()
    o = await db.orcamentos.find_one({"pessoa_id": pessoa["_id"], "situacao": "aberto", "ocorrencia_id": None})
    if o:
        return o
    o = marca_teste({"_id": str(uuid.uuid4()), "pessoa_id": pessoa["_id"], "pessoa_nome": pessoa.get("nome"),
                     "mercadinho_id": pessoa["mercadinho_id"], "mercadinho_nome": pessoa.get("mercadinho_nome"),
                     "situacao": "aberto", "itens": [], "pago": 0.0,
                     "percentual_acrescimo": (await ler_parametros())["percentual_acrescimo_cobranca"],
                     "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    recalcula(o)
    await db.orcamentos.insert_one(o)
    return o


async def preco_venda(mercadinho_id: str, codigo: str) -> tuple[float | None, str | None]:
    """Preço de venda do produto no mercadinho e o nome dele.

    05/12/2026: o nome vem primeiro do Estoque central (a lista de produtos usada na ocorrência); o preço vem do
    planograma do mercadinho e, se ele não tiver, do preço do central."""
    db = get_db()
    pr = await db.precos_mercadinho.find_one({"mercadinho_id": mercadinho_id, "produto_codigo": codigo})
    cen = await db.produtos_central.find_one({"produto_codigo": codigo}) or {}
    prod = await db.produtos.find_one({"codigo": codigo}) or {}
    nome = cen.get("nome") or (pr or {}).get("nome") or prod.get("nome")
    if not nome:
        e = await db.estoque_mercadinho.find_one({"mercadinho_id": mercadinho_id, "produto_codigo": codigo})
        nome = (e or {}).get("nome")
    preco = (pr or {}).get("preco_venda")
    if preco is None:
        preco = cen.get("preco_venda")
    if preco is None:
        preco = prod.get("preco_venda")
    return preco, nome


async def saldo_pendente(pessoa_id: str) -> float:
    return round(sum([o.get("saldo", 0) async for o in get_db().orcamentos.find({"pessoa_id": pessoa_id, "situacao": "pendente"})]), 2)


async def contatos_da_pessoa(pessoa_id: str) -> list[dict]:
    """Contatos de cobrança da pessoa, do mais novo para o mais antigo."""
    return [saida(c) async for c in get_db().contatos_cobranca.find({"pessoa_id": pessoa_id}).sort("data", -1)]


async def conferencia_desatualizada(ocorrencia_id: str) -> None:
    """A ocorrência mudou depois do relatório de conferência: a marca "enviada" sai (o cliente recebeu os dados
    antigos). O envio continua no histórico de contatos da pessoa (27/12/2026)."""
    await get_db().contatos_cobranca.update_many({"ocorrencia_id": ocorrencia_id, "origem": "conferencia"},
                                                {"$set": {"desatualizada": True}})


# ---------- pessoas ----------

async def pessoas_quitadas() -> dict[str, datetime | None]:
    """{pessoa_id: data do último pagamento} de quem tem orçamento e TODOS estão pagos (07/12/2026)."""
    situacoes: dict[str, set] = {}
    pagos_em: dict[str, datetime | None] = {}
    async for o in get_db().orcamentos.find({"pessoa_id": {"$ne": None}}, {"pessoa_id": 1, "situacao": 1, "pago_em": 1, "itens": 1, "ocorrencia_id": 1}):
        if o["situacao"] == "aberto" and not o.get("itens") and not o.get("ocorrencia_id"):
            continue  # orçamento avulso em branco (só aberto para montar) não conta; o de ocorrência nova conta
        situacoes.setdefault(o["pessoa_id"], set()).add(o["situacao"])
        if o["situacao"] == "pago" and o.get("pago_em"):
            atual = pagos_em.get(o["pessoa_id"])
            pagos_em[o["pessoa_id"]] = max(atual, o["pago_em"]) if atual else o["pago_em"]
    return {pid: pagos_em.get(pid) for pid, sits in situacoes.items() if sits == {"pago"}}


@router.get("/pessoas")
async def listar(mercadinho_id: str | None = None, busca: str | None = None,
                 aba: Literal["devendo", "recebidos"] = "devendo", _: dict = Depends(pode_ver)):
    """Aba "devendo" (padrão): quem ainda não pagou tudo. Aba "recebidos" (07/12/2026): quem pagou na totalidade
    todos os orçamentos (nenhum aberto, pendente ou cancelado). Se a pessoa aparecer numa nova ocorrência, o orçamento
    novo a traz de volta para "devendo", com a foto, e ela fica marcada como reincidente (2 ou mais ocorrências)."""
    db = get_db()
    filtro: dict = {}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if busca and busca.strip():
        t = re.escape(busca.strip())
        filtro["$or"] = [{"nome": {"$regex": t, "$options": "i"}}, {"telefone": {"$regex": t}},
                         {"apartamento": {"$regex": t, "$options": "i"}}]
        num = re.fullmatch(r"(?:pessoa\s*)?#?\s*(\d+)", busca.strip(), re.I)
        if num:
            filtro["$or"].append({"numero": int(num.group(1))})
    quitados = await pessoas_quitadas()
    filtro["_id"] = {"$in": list(quitados)} if aba == "recebidos" else {"$nin": list(quitados)}
    pessoas = []
    docs = [p async for p in db.pessoas.find(filtro).sort("criado_em", -1).limit(200)]
    # 14/12/2026: o card mostra "Enviado ao síndico" com a data do último envio (reenvio conta), se já houve envio
    enviados: dict = {}
    async for e in db.envios_sindico.find({"pessoa_id": {"$in": [p["_id"] for p in docs]}},
                                         {"pessoa_id": 1, "data": 1, "reenvios.data": 1}):
        datas = [x for x in [e.get("data"), *(r.get("data") for r in e.get("reenvios") or [])] if x]
        if datas:
            atual = enviados.get(e["pessoa_id"])
            enviados[e["pessoa_id"]] = max([*datas, atual]) if atual else max(datas)
    # 22/12/2026: o card mostra "Entrado em contato" com a data e o meio do último contato de cobrança
    contatos: dict = {}
    async for c in db.contatos_cobranca.find({"pessoa_id": {"$in": [p["_id"] for p in docs]}},
                                            {"pessoa_id": 1, "data": 1, "canal": 1, "origem": 1}).sort("data", -1):
        contatos.setdefault(c["pessoa_id"], []).append(c)
    # 19/12/2026: o card mostra a quantidade de eventos (ocorrências concluídas) e o valor total deles,
    # com o mesmo valor que aparece em cada ocorrência ao abrir a pessoa (total do orçamento da ocorrência)
    ocs = [o async for o in db.ocorrencias.find({"pessoa_id": {"$in": [p["_id"] for p in docs]}, "situacao": "concluida"},
                                                {"pessoa_id": 1, "orcamento_id": 1, "total": 1})]
    total_orc = {o["_id"]: o.get("total") async for o in db.orcamentos.find(
        {"_id": {"$in": [o["orcamento_id"] for o in ocs if o.get("orcamento_id")]}}, {"total": 1})}
    eventos: dict = {}
    for o in ocs:
        qtd, soma = eventos.get(o["pessoa_id"], (0, 0.0))
        valor = total_orc.get(o.get("orcamento_id"), o.get("total"))
        eventos[o["pessoa_id"]] = (qtd + 1, soma + (valor or 0))
    for p in docs:
        d = _pessoa_saida(p)
        qtd, soma = eventos.get(p["_id"], (0, 0.0))
        d["eventos"] = qtd
        d["valor_eventos"] = round(soma, 2)
        d["enviado_sindico_em"] = enviados.get(p["_id"])
        feitos = contatos.get(p["_id"]) or []
        d["contatos"] = len(feitos)
        d["contato_em"] = feitos[0]["data"] if feitos else None
        d["contato_canal"] = feitos[0]["canal"] if feitos else None
        d["contato_origem"] = feitos[0].get("origem") if feitos else None
        d["saldo_pendente"] = await saldo_pendente(p["_id"])
        d["ocorrencias"] = await db.ocorrencias.count_documents({"pessoa_id": p["_id"]})
        d["reincidente"] = d["ocorrencias"] >= 2
        if aba == "recebidos":
            d["recebido_em"] = quitados[p["_id"]]
        pessoas.append(d)
    mercs = [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1)]
    return {"pessoas": pessoas, "mercadinhos": mercs}


@router.post("/pessoas/comparar")
async def comparar(mercadinho_id: str = Form(...), foto: UploadFile = File(...), _: dict = Depends(pode)):
    """Antes de cadastrar: as pessoas do mercadinho para comparar lado a lado e, com o reconhecimento ligado,
    a semelhança de cada uma (só sugestão; quem decide é o usuário)."""
    db = get_db()
    automatico = rostos.disponivel()
    vetor = await rostos.assinatura_da_foto(await foto.read(midias.LIMITES["foto"] + 1)) if automatico else None
    assinaturas = await assinaturas_do_mercadinho(mercadinho_id) if vetor else {}
    candidatos = []
    async for p in db.pessoas.find({"mercadinho_id": mercadinho_id, "foto_id": {"$ne": None}}).sort("criado_em", -1).limit(60):
        saldo = await saldo_pendente(p["_id"])
        sem = rostos.comparar(vetor, assinaturas[p["_id"]]) if vetor and assinaturas.get(p["_id"]) else None
        candidatos.append({**_pessoa_saida(p), "saldo_pendente": saldo, "semelhanca": sem})
    candidatos.sort(key=lambda c: (-(c["semelhanca"] or 0), -c["saldo_pendente"]))
    minima = (await ler_parametros())["semelhanca_minima"]
    return {"automatico": automatico, "rosto_encontrado": bool(vetor), "semelhanca_minima": minima, "candidatos": candidatos}


@router.post("/pessoas", status_code=201)
async def criar(mercadinho_id: str = Form(...), nome: str = Form(""), telefone: str = Form(""), apartamento: str = Form(""),
                observacao: str = Form(""), responsavel_nome: str = Form(""), responsavel_telefone: str = Form(""),
                responsavel_parentesco: str = Form(""), foto: UploadFile = File(...), usuario: dict = Depends(pode)):
    db = get_db()
    m = await db.mercadinhos.find_one({"_id": mercadinho_id})
    if not m:
        raise HTTPException(422, "Escolha o mercadinho.")
    pid = str(uuid.uuid4())
    tel = telefone_br(telefone)
    tel_resp = telefone_br(responsavel_telefone)
    dados, ctype = await midias.ler_upload(foto, "foto")
    foto_id = await midias.guardar(dados, foto.filename or "foto", ctype, "foto", pessoa_id=pid)
    p = marca_teste({"_id": pid, "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "nome": nome.strip() or None,
                     "telefone": tel, "apartamento": apartamento.strip() or None, "observacao": observacao.strip() or None,
                     "responsavel_nome": responsavel_nome.strip() or None, "responsavel_telefone": tel_resp,
                     "responsavel_parentesco": responsavel_parentesco.strip() or None, "foto_id": foto_id, "video_id": None, "criado_em": datetime.now(timezone.utc),
                     "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"], "assinatura_verificada": True})
    await inserir_numerado("pessoas", p)
    v = await rostos.assinatura_da_foto(dados)
    if v:
        await guardar_assinaturas(p, [v], "cadastro")
    await registrar("pessoa_cadastrada", usuario, "pessoa", pid, {"mercadinho": m["nome"], "nome": rotulo(p)})
    return _pessoa_saida(p)


@router.get("/pessoas/{pid}")
async def detalhe(pid: str, _: dict = Depends(pode_ver)):
    db = get_db()
    p = await _pessoa(pid)
    orcs = [saida(o) async for o in db.orcamentos.find({"pessoa_id": pid}).sort("criado_em", -1)]
    envios = [saida(e) async for e in db.envios_sindico.find({"pessoa_id": pid}).sort("data", -1)]
    contatos = await contatos_da_pessoa(pid)
    m = await db.mercadinhos.find_one({"_id": p["mercadinho_id"]}) or {}
    total_orc = {o["id"]: o.get("total") for o in orcs}
    ocorrencias = [{"id": o["_id"], "numero": o.get("numero"), "data_hora": o.get("data_hora"), "situacao": o.get("situacao"),
                    "valor": total_orc.get(o.get("orcamento_id"), o.get("total")),
                    "fotos": sum(1 for x in o.get("midias", []) if x["tipo"] == "foto"),
                    "videos": sum(1 for x in o.get("midias", []) if x["tipo"] == "video"),
                    "midias_apagadas": bool(o.get("midias_apagadas_em"))}
                   async for o in db.ocorrencias.find({"pessoa_id": pid, "situacao": "concluida"}).sort("data_hora", -1)]
    return {"pessoa": _pessoa_saida(p), "orcamentos": orcs, "envios_sindico": envios, "ocorrencias": ocorrencias,
            "contatos_cobranca": contatos,
            "sindico": {"nome": m.get("sindico_nome"), "telefone": m.get("sindico_telefone")}}


@router.post("/pessoas/{pid}/contatos", status_code=201)
async def registrar_contato_pessoa(pid: str, dados: ContatoPessoa, usuario: dict = Depends(pode_ver)):
    """Tocou no WhatsApp ou na ligação em Pessoas ou Ocorrências (23/12/2026): marca "Entrado em contato" em quem está
    devendo, ligado a todas as cobranças pendentes, como na Cobrança. Quem não deve não é marcado. O mesmo toque
    repetido em até 2 minutos não conta duas vezes."""
    db = get_db()
    p = await _pessoa(pid)
    ids = [o["_id"] async for o in db.orcamentos.find({"pessoa_id": pid, "situacao": "pendente"}, {"_id": 1}).sort("fechado_em", 1)]
    if ids:
        agora = datetime.now(timezone.utc)
        repetido = await db.contatos_cobranca.find_one(
            {"pessoa_id": pid, "canal": dados.canal, "funcionario_id": usuario["_id"], "origem": None,
             "orcamento_ids": {"$all": ids, "$size": len(ids)}, "data": {"$gte": agora - timedelta(minutes=2)}})
        if not repetido:
            cid = str(uuid.uuid4())
            await db.contatos_cobranca.insert_one(marca_teste({
                "_id": cid, "pessoa_id": pid, "mercadinho_id": p["mercadinho_id"], "orcamento_ids": ids,
                "canal": dados.canal, "data": agora, "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]}))
            await registrar("contato_cobranca", usuario, "pessoa", pid,
                            {"canal": dados.canal, "cobrancas": len(ids), "contato_id": cid})
    return {"marcado": bool(ids), "contatos": await contatos_da_pessoa(pid)}


@router.delete("/pessoas/{pid}/contatos/{cid}")
async def desfazer_contato_pessoa(pid: str, cid: str, usuario: dict = Depends(pode_ver)):
    """Tocou sem querer ou não conseguiu falar: tira a marca (fica na Auditoria)."""
    c = await get_db().contatos_cobranca.find_one_and_delete({"_id": cid, "pessoa_id": pid})
    if not c:
        raise HTTPException(404, "Contato não encontrado.")
    await registrar("contato_cobranca_desfeito", usuario, "pessoa", pid, {"canal": c["canal"], "data": c["data"]})
    return {"contatos": await contatos_da_pessoa(pid)}


@router.put("/pessoas/{pid}")
async def editar(pid: str, dados: PessoaEdicao, usuario: dict = Depends(pode_editar)):
    """Usado também quando o síndico responde: o operador cadastra o nome ou o telefone."""
    p = await _pessoa(pid)
    await alterar_pessoa(p, dados.model_dump(exclude_none=True), usuario)
    return _pessoa_saida(await _pessoa(pid))


async def alterar_pessoa(p: dict, campos: dict, usuario: dict, origem: str | None = None) -> dict:
    """Grava nome/telefone/apartamento/observação e leva o nome novo para orçamentos, ocorrências e envios ao síndico."""
    pid = p["_id"]
    mud = {k: (v.strip() or None) for k, v in campos.items() if isinstance(v, str)}
    for k in ("telefone", "responsavel_telefone"):
        if k in mud:
            mud[k] = telefone_br(mud[k])
    if mud:
        db = get_db()
        await db.pessoas.update_one({"_id": pid}, {"$set": mud})
        if "nome" in mud:
            novo = rotulo({**p, **mud})
            await db.orcamentos.update_many({"pessoa_id": pid}, {"$set": {"pessoa_nome": mud["nome"]}})
            await db.ocorrencias.update_many({"pessoa_id": pid}, {"$set": {"pessoa_rotulo": novo}})
            await db.envios_sindico.update_many({"pessoa_id": pid}, {"$set": {"pessoa_rotulo": novo}})
        det = {"antes": {k: p.get(k) for k in mud}, "depois": mud}
        if origem:
            det["origem"] = origem
        await registrar("pessoa_alterada", usuario, "pessoa", pid, det)
    return mud


@router.put("/pessoas/{pid}/midia/{tipo}")
async def trocar_midia(pid: str, tipo: str, arquivo: UploadFile = File(...), usuario: dict = Depends(pode_orcar)):
    """Troca a foto ou o vídeo. A foto também pode ser trocada em "Alterar orçamento" da ocorrência (08/12/2026):
    por isso quem tem Ocorrências troca a foto; o vídeo continua só para quem tem Pessoas."""
    if tipo not in ("foto", "video"):
        raise HTTPException(404, "Use foto ou video.")
    if tipo == "video" and "pessoas" not in usuario["permissoes"]:
        raise HTTPException(403, "Seu perfil não tem acesso a esta tela.")
    p = await _pessoa(pid)
    novo = await midias.salvar(arquivo, tipo, pid)
    await midias.apagar(p.get(f"{tipo}_id"))
    await get_db().pessoas.update_one({"_id": pid}, {"$set": {f"{tipo}_id": novo, f"{tipo}_apagado_em": None}})
    if tipo == "foto":  # a foto nova também vira assinatura (as antigas ficam: ajudam a reconhecer)
        v = await rostos.assinatura_da_foto((await midias.ler(novo))[0])
        if v:
            await guardar_assinaturas(p, [v], "cadastro")
    await registrar(f"pessoa_{tipo}_enviado", usuario, "pessoa", pid, {"arquivo": arquivo.filename})
    return _pessoa_saida(await _pessoa(pid))


@router.get("/pessoas/{pid}/midia/{tipo}")
async def ver_midia(pid: str, tipo: str, mini: bool = False, _: dict = Depends(pode_ver_foto)):
    """`mini`: foto pequena, para as listas (28/12/2026)."""
    if tipo not in ("foto", "video"):
        raise HTTPException(404, "Use foto ou video.")
    p = await _pessoa(pid)
    if not p.get(f"{tipo}_id"):
        raise HTTPException(404, "Sem foto." if tipo == "foto" else "Sem vídeo.")
    dados, ctype = await (midias.ler_miniatura if mini and tipo == "foto" else midias.ler)(p[f"{tipo}_id"])
    return Response(dados, media_type=ctype, headers={"Cache-Control": "private, no-store"})


@router.get("/pessoas/{pid}/outras-fotos/{fid}")
async def ver_outra_foto(pid: str, fid: str, _: dict = Depends(pode_ver)):
    """Fotos que vieram de outra pessoa juntada a esta (16/12/2026)."""
    p = await _pessoa(pid)
    if not any(f["id"] == fid for f in p.get("outras_fotos") or []):
        raise HTTPException(404, "Foto não encontrada.")
    dados, ctype = await midias.ler(fid)
    return Response(dados, media_type=ctype, headers={"Cache-Control": "private, no-store"})


# ---------- juntar duas pessoas (16/12/2026) ----------

CAMPOS_JUNTAR = ("nome", "telefone", "apartamento", "observacao", "responsavel_nome", "responsavel_telefone",
                 "responsavel_parentesco")


class Juntar(BaseModel):
    fica_id: str
    sai_id: str


@router.get("/pessoas/{pid}/juntar-candidatas")
async def juntar_candidatas(pid: str, busca: str | None = None, _: dict = Depends(pode)):
    """Pessoas do mesmo mercadinho que podem ser juntadas com esta (a mesma pessoa cadastrada duas vezes)."""
    db = get_db()
    p = await _pessoa(pid)
    filtro: dict = {"mercadinho_id": p["mercadinho_id"], "_id": {"$ne": pid}}
    if busca and busca.strip():
        t = re.escape(busca.strip())
        filtro["$or"] = [{"nome": {"$regex": t, "$options": "i"}}, {"telefone": {"$regex": t}},
                         {"apartamento": {"$regex": t, "$options": "i"}}]
        num = re.fullmatch(r"(?:pessoa\s*)?#?\s*(\d+)", busca.strip(), re.I)
        if num:
            filtro["$or"].append({"numero": int(num.group(1))})
    lista = []
    async for c in db.pessoas.find(filtro).sort("criado_em", -1).limit(100):
        d = _pessoa_saida(c)
        d["saldo_pendente"] = await saldo_pendente(c["_id"])
        d["ocorrencias"] = await db.ocorrencias.count_documents({"pessoa_id": c["_id"]})
        lista.append(d)
    return lista


@router.post("/pessoas/juntar")
async def juntar(dados: Juntar, usuario: dict = Depends(pode)):
    """A mesma pessoa foi cadastrada duas vezes (pega em momentos diferentes, com fotos diferentes): tudo da que sai
    passa para a que fica — ocorrências, orçamentos, cobranças, pagamentos, envios ao síndico e assinaturas do rosto.

    Regras (Marcone, 16/12/2026): ficam as duas fotos (a da que sai vai para "Outras fotos"); nome, telefone, apto,
    observação e responsável são os da que fica, e o que estiver vazio nela vem da outra; só pessoas do mesmo
    mercadinho; a que sai deixa de existir (fica na Auditoria)."""
    if dados.fica_id == dados.sai_id:
        raise HTTPException(422, "Escolha duas pessoas diferentes.")
    db = get_db()
    fica, sai = await _pessoa(dados.fica_id), await _pessoa(dados.sai_id)
    if fica["mercadinho_id"] != sai["mercadinho_id"]:
        raise HTTPException(422, "Só dá para juntar pessoas do mesmo mercadinho.")
    fid, sid = fica["_id"], sai["_id"]
    agora = datetime.now(timezone.utc)
    rot_sai = rotulo(sai)
    mud: dict = {k: sai[k] for k in CAMPOS_JUNTAR if not fica.get(k) and sai.get(k)}
    outras = list(fica.get("outras_fotos") or [])
    if sai.get("foto_id"):
        if fica.get("foto_id"):
            outras.append({"id": sai["foto_id"], "de": rot_sai, "em": agora})
        else:
            mud["foto_id"] = sai["foto_id"]
    outras += sai.get("outras_fotos") or []
    mud["outras_fotos"] = outras
    if sai.get("video_id"):
        if fica.get("video_id"):
            # o vídeo da que sai não é apagado: fica guardado junto (sai no prazo da LGPD como os outros)
            mud.setdefault("outros_videos", list(fica.get("outros_videos") or [])).append({"id": sai["video_id"], "de": rot_sai, "em": agora})
        else:
            mud["video_id"] = sai["video_id"]
    datas = [d for d in (fica.get("ultima_ocorrencia_em"), sai.get("ultima_ocorrencia_em")) if d]
    if datas:
        mud["ultima_ocorrencia_em"] = max(datas)
    if sai.get("criado_em") and fica.get("criado_em") and sai["criado_em"] < fica["criado_em"]:
        mud["criado_em"] = sai["criado_em"]
    if sai.get("midias_nao_identificado_apagadas_em") is None or fica.get("midias_nao_identificado_apagadas_em") is None:
        mud["midias_nao_identificado_apagadas_em"] = None
    mud["juntadas"] = [*(fica.get("juntadas") or []), {"pessoa_id": sid, "rotulo": rot_sai, "numero": sai.get("numero"),
                                                       "em": agora, "por_nome": usuario["nome"]}]
    await db.pessoas.update_one({"_id": fid}, {"$set": mud})
    novo = await _pessoa(fid)
    rot = rotulo(novo)
    # orçamento avulso em branco da que sai não serve para nada
    await db.orcamentos.delete_many({"pessoa_id": sid, "situacao": "aberto", "ocorrencia_id": None, "itens": []})
    movidos = {
        "ocorrencias": (await db.ocorrencias.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid, "pessoa_rotulo": rot}})).modified_count,
        "orcamentos": (await db.orcamentos.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid, "pessoa_nome": novo.get("nome")}})).modified_count,
        "cobrancas": (await db.cobrancas.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid}})).modified_count,
        "pagamentos": (await db.pagamentos.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid}})).modified_count,
        "envios_sindico": (await db.envios_sindico.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid}})).modified_count,
        "assinaturas": (await db.rostos.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid}})).modified_count,
    }
    await db.contatos_cobranca.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid}})
    await db.pagamentos_estornados.update_many({"pessoa_id": sid}, {"$set": {"pessoa_id": fid}})
    # o nome (ou o #número) da que fica vale em tudo o que é dela
    await db.ocorrencias.update_many({"pessoa_id": fid}, {"$set": {"pessoa_rotulo": rot}})
    await db.orcamentos.update_many({"pessoa_id": fid}, {"$set": {"pessoa_nome": novo.get("nome")}})
    await db.envios_sindico.update_many({"pessoa_id": fid}, {"$set": {"pessoa_rotulo": rot}})
    # sugestão recusada da que sai vale como recusada da que fica (é a mesma pessoa)
    await db.ocorrencias.update_many({"recusadas": sid}, {"$addToSet": {"recusadas": fid}})
    await db.ocorrencias.update_many({"recusadas": sid}, {"$pull": {"recusadas": sid}})
    await db["midias.files"].update_many({"metadata.pessoa_id": sid}, {"$set": {"metadata.pessoa_id": fid}})
    await db.pessoas.delete_one({"_id": sid})
    await registrar("pessoas_juntadas", usuario, "pessoa", fid,
                    {"ficou": rot, "saiu": rot_sai, "saiu_id": sid, "saiu_dados": {k: sai.get(k) for k in CAMPOS_JUNTAR},
                     "preenchidos": [k for k in CAMPOS_JUNTAR if k in mud], "movidos": movidos})
    return {"pessoa": _pessoa_saida(novo), "movidos": movidos}


# ---------- identificação pelo síndico (4.4) ----------

def mensagem_sindico(sindico_nome: str | None, mercadinho: str, quando: datetime | None = None) -> str:
    """Texto do WhatsApp para o síndico (03/12/2026): só a foto, sem produtos nem valores, com o nome do síndico."""
    ola = f"Olá, {sindico_nome}! Tudo bem?" if sindico_nome else "Olá! Tudo bem?"
    data = ""
    if quando:
        q = (quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo(settings.fuso))
        data = f" (esteve no mercadinho em {q:%d/%m/%Y} às {q:%H:%M})"
    return (f"{ola} Aqui é da equipe do mercadinho {mercadinho}. Pedimos encarecidamente a sua ajuda no reconhecimento "
            f"da pessoa desta foto{data}. Se souber o nome, o apartamento ou o telefone, por favor nos responda por aqui. "
            "Muito obrigado!")


class EnvioSindicoNovo(EnvioSindico):
    ocorrencia_id: str | None = None


pode_enviar_sindico = exige_alguma("pessoas", "ocorrencias", "sindicos")


@router.post("/pessoas/{pid}/envios-sindico", status_code=201)
async def enviar_sindico(pid: str, dados: EnvioSindicoNovo, usuario: dict = Depends(pode_enviar_sindico)):
    """Registra quem enviou a foto, para quem e quando, e devolve o texto e o link do WhatsApp do síndico.
    O envio entra no Acompanhamento dos síndicos como "aguardando resposta" até alguém dar baixa."""
    db = get_db()
    p = await _pessoa(pid)
    if not p.get("foto_id"):
        raise HTTPException(422, "Esta pessoa não tem mais foto (apagada pelo prazo).")
    m = await db.mercadinhos.find_one({"_id": p["mercadinho_id"]}) or {}
    oc = None
    if dados.ocorrencia_id:
        oc = await db.ocorrencias.find_one({"_id": dados.ocorrencia_id, "pessoa_id": pid})
        if not oc:
            raise HTTPException(404, "Ocorrência não encontrada para esta pessoa.")
    texto = mensagem_sindico(m.get("sindico_nome"), p.get("mercadinho_nome"), oc["data_hora"] if oc else None)
    agora = datetime.now(timezone.utc)
    # 03/12/2026: se esta pessoa já tem um envio esperando resposta, não cria outro registro: o envio segue
    # normalmente e entra no histórico desse registro como reenvio (quantas vezes for preciso, até a resposta).
    existente = await db.envios_sindico.find_one({"pessoa_id": pid, "situacao": {"$in": [None, "aguardando"]}},
                                                 sort=[("data", 1)])
    if existente:
        reenvio = {"data": agora, "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "canal": dados.canal,
                   "ocorrencia_numero": oc.get("numero") if oc else None}
        mud = {"sindico_nome": m.get("sindico_nome"), "sindico_telefone": m.get("sindico_telefone")}
        if oc and not existente.get("ocorrencia_id"):
            mud.update({"ocorrencia_id": oc["_id"], "ocorrencia_numero": oc.get("numero")})
        await db.envios_sindico.update_one({"_id": existente["_id"]}, {"$push": {"reenvios": reenvio}, "$set": mud})
        await registrar("foto_reenviada_sindico", usuario, "pessoa", pid,
                        {"para": m.get("sindico_nome") or "síndico", "telefone": m.get("sindico_telefone"),
                         "envio": existente["_id"], "ocorrencia": oc.get("numero") if oc else None})
        doc = await db.envios_sindico.find_one({"_id": existente["_id"]})
        return {"envio": saida(doc), "reenvio": True, "vezes": 1 + len(doc.get("reenvios", [])), "texto": texto,
                "whatsapp_url": whatsapp_url(m.get("sindico_telefone"), texto),
                "whatsapp_web_url": whatsapp_web_url(m.get("sindico_telefone"), texto)}
    doc = marca_teste({"_id": str(uuid.uuid4()), "pessoa_id": pid, "pessoa_rotulo": rotulo(p), "canal": dados.canal,
                       "sindico_nome": m.get("sindico_nome"), "sindico_telefone": m.get("sindico_telefone"),
                       "mercadinho_id": p["mercadinho_id"], "mercadinho_nome": p.get("mercadinho_nome"),
                       "ocorrencia_id": oc["_id"] if oc else None, "ocorrencia_numero": oc.get("numero") if oc else None,
                       "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "data": agora,
                       "situacao": "aguardando", "texto": texto, "reenvios": []})
    await db.envios_sindico.insert_one(doc)
    await registrar("foto_enviada_sindico", usuario, "pessoa", pid,
                    {"para": m.get("sindico_nome") or "síndico", "telefone": m.get("sindico_telefone"), "canal": dados.canal,
                     "ocorrencia": oc.get("numero") if oc else None})
    return {"envio": saida(doc), "reenvio": False, "vezes": 1, "texto": texto,
            "whatsapp_url": whatsapp_url(m.get("sindico_telefone"), texto),
            "whatsapp_web_url": whatsapp_web_url(m.get("sindico_telefone"), texto)}


# ---------- orçamento (4.1) ----------

@router.get("/pessoas/{pid}/orcamento")
async def abrir_orcamento(pid: str, usuario: dict = Depends(pode)):
    return saida(await orcamento_aberto(await _pessoa(pid), usuario))


async def _orcamento(oid: str, situacoes: tuple[str, ...] | None = None) -> dict:
    o = await get_db().orcamentos.find_one({"_id": oid})
    if not o:
        raise HTTPException(404, "Orçamento não encontrado.")
    if situacoes and o["situacao"] not in situacoes:
        raise HTTPException(409, f"Este orçamento está {SITUACOES[o['situacao']].lower()}.")
    return o


@router.get("/orcamentos/{oid}/produtos")
async def produtos_orcamento(oid: str, busca: str | None = None, _: dict = Depends(pode_orcar)):
    """Produtos que podem entrar no orçamento, com o preço de venda.

    05/12/2026 (Marcone): a lista vem do Estoque central (nome de lá), somada aos produtos com preço no planograma
    do mercadinho. O preço é o do planograma do mercadinho; se ele não tiver, vale o do central. Produto sem preço
    nenhum aparece, mas não pode ser lançado (preco_venda vazio)."""
    o = await _orcamento(oid)
    db = get_db()
    pct = o.get("percentual_acrescimo") if o["situacao"] != "aberto" else (await ler_parametros())["percentual_acrescimo_cobranca"]
    precos = {pr["produto_codigo"]: pr async for pr in db.precos_mercadinho.find({"mercadinho_id": o["mercadinho_id"]})}
    centrais = {c["produto_codigo"]: c async for c in db.produtos_central.find({"ativo": {"$ne": False}})}
    itens = []
    for cod in set(precos) | set(centrais):
        pr, cen = precos.get(cod) or {}, centrais.get(cod) or {}
        nome = cen.get("nome") or pr.get("nome")
        if not nome:
            prod = await db.produtos.find_one({"codigo": cod}, {"nome": 1})
            nome = (prod or {}).get("nome") or cod
        pv = pr.get("preco_venda")
        if pv is None:
            pv = cen.get("preco_venda")
        itens.append({"produto_codigo": cod, "produto_nome": nome, "preco_venda": pv,
                      "preco_cobrado": preco_com_acrescimo(pv, pct) if pv is not None else None,
                      "categoria": pr.get("categoria") or cen.get("categoria")})
    if busca and busca.strip():
        b = busca.strip()
        t = re.compile(re.escape(b), re.I)
        itens = [i for i in itens if i["produto_codigo"] == b or t.search(i["produto_nome"] or "")]
    return sorted(itens, key=lambda i: (i["produto_nome"] or "").lower())


def _resumo_itens(o: dict) -> dict:
    return {"itens": [{k: i.get(k) for k in ("produto_codigo", "produto_nome", "quantidade", "preco_venda")}
                      | {"tipo": i.get("tipo") or "retirado"} for i in o["itens"]],
            "valor_retirado": o.get("valor_retirado"), "valor_abatido": o.get("valor_abatido"), "total": o["total"]}


@router.put("/orcamentos/{oid}/itens")
async def definir_itens(oid: str, dados: ItensOrcamento, usuario: dict = Depends(pode_orcar)):
    """Troca os itens lançados à mão (os que vieram da conferência ficam).

    Em montagem, cada toque grava. Depois de fechado (furto/pendente), dá para alterar e excluir itens enquanto houver
    saldo a pagar (regra do Marcone, 03/12/2026): o acréscimo fechado é mantido, o total nunca fica abaixo do que já foi
    pago e cada alteração fica no histórico do orçamento e na Auditoria."""
    o = await _orcamento(oid, ("aberto", "pendente"))
    pendente = o["situacao"] == "pendente"
    juntos: dict[tuple[str, str], int] = {}
    for i in dados.itens:
        juntos[(i.produto_codigo, i.tipo)] = juntos.get((i.produto_codigo, i.tipo), 0) + i.quantidade
    novos = []
    for (cod, tipo), q in juntos.items():
        antigo = next((i for i in o["itens"] if i["produto_codigo"] == cod and (i.get("tipo") or "retirado") == tipo), None)
        if antigo and antigo.get("preco_venda") is not None:
            # 14/12/2026: produto que já está no orçamento não é pesquisado de novo a cada toque no + (deixava o botão
            # lento); o preço e o nome ficam os de quando ele foi lançado. Só o produto novo é pesquisado.
            pv, nome = antigo.get("preco_venda"), antigo.get("produto_nome")
        else:
            pv, nome = await preco_venda(o["mercadinho_id"], cod)
        if not nome:
            raise HTTPException(422, f"Produto {cod} não encontrado.")
        if pv is None:
            raise HTTPException(422, f"{nome} não tem preço de venda na tabela do mercadinho.")
        novo = {"produto_codigo": cod, "produto_nome": nome, "quantidade": q, "preco_venda": pv,
                "origem": "manual", "tipo": tipo}
        if antigo and antigo.get("quantidade_paga"):  # unidades já pagas pela lista continuam pagas
            novo["quantidade_paga"] = min(antigo["quantidade_paga"], q)
        novos.append(novo)
    antes = _resumo_itens(o) if pendente else None
    if not pendente:  # em montagem, o preço acompanha o percentual atual dos Parâmetros
        o["percentual_acrescimo"] = (await ler_parametros())["percentual_acrescimo_cobranca"]
    o["itens"] = [i for i in o["itens"] if i.get("origem") == "conferencia"] + novos
    recalcula(o)
    if not pendente:
        await get_db().orcamentos.replace_one({"_id": oid}, o)
        return saida(o)

    db = get_db()
    depois = _resumo_itens(o)
    if sorted(map(str, antes["itens"])) == sorted(map(str, depois["itens"])):
        raise HTTPException(422, "Nada mudou nos itens.")
    if not any(not eh_pago(i) for i in o["itens"]):
        raise HTTPException(422, "Deixe pelo menos um produto retirado. Para desistir da cobrança, cancele o orçamento.")
    pago = o.get("pago") or 0
    if o["total"] < 0.005:
        raise HTTPException(422, "O que foi pago no caixa cobre tudo: não sobra valor a cobrar. Se for o caso, cancele o orçamento.")
    if o["total"] < pago - 0.004:
        raise HTTPException(422, f"O total ficaria em {brl(o['total'])}, menor do que já foi pago ({brl(pago)}).")
    agora = datetime.now(timezone.utc)
    alteracao = {"em": agora, "por_id": usuario["_id"], "por_nome": usuario["nome"],
                 "motivo": (dados.motivo or "").strip() or None, "antes": antes, "depois": depois}
    mud = {k: o[k] for k in ("itens", "valor_retirado", "valor_abatido", "subtotal", "acrescimo", "total", "saldo", "unidades")}
    # link da Asaas com valor maior que o saldo novo deixa de valer (gere outro)
    async for c in db.cobrancas.find({"orcamento_id": oid, "situacao": "ativa"}):
        if c["valor"] > o["saldo"] + 0.004:
            await asaas.cancelar_link(c["asaas_id"])
            await db.cobrancas.update_one({"_id": c["_id"]}, {"$set": {"situacao": "cancelada", "cancelada_em": agora,
                                                                       "motivo": "orçamento alterado"}})
    if o["saldo"] <= 0.004:
        mud.update(situacao="pago", pago_em=agora)
    r = await db.orcamentos.update_one({"_id": oid, "situacao": "pendente", "pago": o.get("pago", 0)},
                                       {"$set": mud, "$push": {"alteracoes": alteracao}})
    if not r.modified_count:
        raise HTTPException(409, "O orçamento mudou (entrou um pagamento?). Atualize a tela.")
    if o.get("ocorrencia_id"):
        await db.ocorrencias.update_one({"_id": o["ocorrencia_id"]}, {"$set": {"total": o["total"]}})
        await conferencia_desatualizada(o["ocorrencia_id"])
    await registrar("orcamento_alterado", usuario, "orcamento", oid,
                    {"pessoa": o.get("pessoa_nome"), "total_antes": antes["total"], "total_depois": o["total"],
                     "motivo": alteracao["motivo"]})
    return saida(await _orcamento(oid))


async def fechar_orcamento(o: dict, usuario: dict) -> dict:
    """Entra o acréscimo dos Parâmetros e a dívida vai para os pagamentos pendentes."""
    if not any(not eh_pago(i) for i in o["itens"]):
        raise HTTPException(422, "Adicione pelo menos um produto retirado.")
    recalcula(o)
    if o["subtotal"] < 0.005:
        raise HTTPException(422, "O que foi pago no caixa cobre tudo: não há valor a cobrar.")
    pct = (await ler_parametros())["percentual_acrescimo_cobranca"]
    o.update(situacao="pendente", percentual_acrescimo=pct, fechado_em=datetime.now(timezone.utc),
             fechado_por_id=usuario["_id"], fechado_por_nome=usuario["nome"])
    recalcula(o)
    r = await get_db().orcamentos.replace_one({"_id": o["_id"], "situacao": "aberto"}, o)
    if not r.modified_count:
        raise HTTPException(409, "O orçamento mudou. Atualize a tela.")
    await registrar("orcamento_fechado", usuario, "orcamento", o["_id"],
                    {"pessoa": o.get("pessoa_nome"), "total": o["total"], "acrescimo_pct": pct})
    return o


@router.post("/orcamentos/{oid}/fechar")
async def fechar(oid: str, usuario: dict = Depends(pode)):
    """Fecha o orçamento: entra o acréscimo dos Parâmetros e a dívida vai para os pagamentos pendentes."""
    o = await _orcamento(oid, ("aberto",))
    if o.get("ocorrencia_id"):
        raise HTTPException(409, "Este orçamento é de uma ocorrência: conclua pela tela de Ocorrências.")
    return saida(await fechar_orcamento(o, usuario))


@router.post("/orcamentos/{oid}/cancelar")
async def cancelar(oid: str, usuario: dict = Depends(pode)):
    o = await _orcamento(oid, ("aberto", "pendente"))
    if o.get("pago"):
        raise HTTPException(422, "Este orçamento já recebeu pagamento e não pode ser cancelado.")
    if o["situacao"] == "pendente" and usuario.get("perfil_id") != PERFIL_ADMIN:  # regra do Marcone, 27/12/2026
        raise HTTPException(403, "Só o administrador pode desistir de uma cobrança.")
    db = get_db()
    await db.orcamentos.update_one({"_id": oid}, {"$set": {"situacao": "cancelado", "cancelado_em": datetime.now(timezone.utc),
                                                          "cancelado_por_nome": usuario["nome"]}})
    # itens da conferência voltam a ser furto (sem pessoa)
    await db.conferencia_itens.update_many({"atribuicoes.orcamento_id": oid}, {"$pull": {"atribuicoes": {"orcamento_id": oid}}})
    await registrar("orcamento_cancelado", usuario, "orcamento", oid, {"pessoa": o.get("pessoa_nome")})
    return saida(await _orcamento(oid))


# ---------- prazo de foto e vídeo (LGPD) ----------

async def apagar_midias_vencidas(agora: datetime | None = None) -> int:
    """Apaga foto e vídeo de quem já pagou tudo há mais que o prazo dos Parâmetros. Devolve quantas pessoas."""
    db = get_db()
    agora = agora or datetime.now(timezone.utc)
    dias = (await ler_parametros())["dias_apagar_midia"]
    limite = agora - timedelta(days=dias)
    apagadas = 0
    async for p in db.pessoas.find({"$or": [{"foto_id": {"$ne": None}}, {"video_id": {"$ne": None}},
                                            {"outras_fotos.0": {"$exists": True}}]}):
        orcs = [o async for o in db.orcamentos.find({"pessoa_id": p["_id"], "situacao": {"$ne": "cancelado"}})]
        pagos = [o for o in orcs if o["situacao"] == "pago"]
        if not pagos or any(o["situacao"] != "pago" for o in orcs):
            continue
        if max(o["pago_em"] for o in pagos) > limite:
            continue
        await apagar_midias_pessoa(p)
        async for o in db.ocorrencias.find({"pessoa_id": p["_id"], "midias_apagadas_em": None}):
            await apagar_midias_ocorrencia(o)
            await db.ocorrencias.update_one({"_id": o["_id"]}, {"$set": {"midias_apagadas_em": agora}})
        await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"foto_id": None, "video_id": None, "outras_fotos": [], "outros_videos": [],
                                                                "midia_apagada_em": agora}})
        await registrar("midia_apagada_prazo", None, "pessoa", p["_id"], {"dias": dias})
        apagadas += 1
    return apagadas


async def apagar_nao_identificados(agora: datetime | None = None) -> int:
    """Quem nunca foi identificado (sem nome) e está há mais de N dias sem ocorrência nova perde fotos, vídeos e
    assinaturas do rosto (as da pessoa e as das ocorrências dela). Valores e histórico ficam."""
    db = get_db()
    agora = agora or datetime.now(timezone.utc)
    dias = (await ler_parametros())["dias_apagar_nao_identificado"]
    limite = agora - timedelta(days=dias)
    apagadas = 0
    async for p in db.pessoas.find({"nome": None, "midias_nao_identificado_apagadas_em": None}):
        ultima = p.get("ultima_ocorrencia_em") or p.get("criado_em")
        if ultima and ultima > limite:
            continue
        await apagar_midias_pessoa(p)
        await db.rostos.delete_many({"pessoa_id": p["_id"]})
        async for o in db.ocorrencias.find({"pessoa_id": p["_id"], "midias_apagadas_em": None}):
            await apagar_midias_ocorrencia(o)
            await db.ocorrencias.update_one({"_id": o["_id"]}, {"$set": {"midias_apagadas_em": agora}})
        await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"foto_id": None, "video_id": None, "outras_fotos": [], "outros_videos": [],
                                                                "midia_apagada_em": agora, "midias_nao_identificado_apagadas_em": agora}})
        await registrar("nao_identificado_apagado_prazo", None, "pessoa", p["_id"], {"dias": dias, "pessoa": rotulo(p)})
        apagadas += 1
    return apagadas


async def apagar_midias_pessoa(p: dict) -> None:
    """Foto e vídeo da pessoa e os que vieram de pessoas juntadas a ela."""
    await midias.apagar(p.get("foto_id"))
    await midias.apagar(p.get("video_id"))
    for m in [*(p.get("outras_fotos") or []), *(p.get("outros_videos") or [])]:
        await midias.apagar(m["id"])


async def apagar_midias_ocorrencia(o: dict) -> None:
    """Fotos, vídeos e recortes de rosto de uma ocorrência (o registro e os valores ficam)."""
    for m in o.get("midias", []):
        await midias.apagar(m["id"])
    for r in o.get("rostos", []):
        await midias.apagar(r.get("recorte_id"))
    await get_db().ocorrencias.update_one({"_id": o["_id"]}, {"$set": {"rostos.$[].vetores": []}})


async def rotina_midias() -> None:
    """Roda na subida do app e a cada 12 horas."""
    while True:
        for tarefa in (apagar_midias_vencidas, apagar_nao_identificados):
            try:
                await tarefa()
            except Exception:
                pass
        await asyncio.sleep(12 * 3600)
