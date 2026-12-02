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
"""
import asyncio
import re
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from .. import midias, rostos
from ..auditoria import registrar
from ..calculos import valor
from ..db import get_db, marca_teste
from ..security import exige, exige_alguma
from ..util import saida
from .mercadinhos import telefone_br
from .parametros import ler_parametros

router = APIRouter(tags=["pessoas e orçamento"])
pode = exige("pessoas")
pode_ver = exige_alguma("pessoas", "cobranca")

SITUACOES = {"aberto": "Em montagem", "pendente": "Furto/pendente", "pago": "Recuperado", "cancelado": "Cancelado"}


def brl(v: float) -> str:
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def whatsapp_url(telefone: str | None, texto: str) -> str:
    return f"https://wa.me/{telefone or ''}?text={quote(texto)}"


class PessoaEdicao(BaseModel):
    nome: str | None = Field(default=None, max_length=120)
    telefone: str | None = Field(default=None, max_length=30)
    apartamento: str | None = Field(default=None, max_length=40)
    observacao: str | None = Field(default=None, max_length=500)


class ItemOrcamento(BaseModel):
    produto_codigo: str
    quantidade: int = Field(gt=0, le=999)


class ItensOrcamento(BaseModel):
    itens: list[ItemOrcamento]


class EnvioSindico(BaseModel):
    canal: str = Field(pattern="^(compartilhar|whatsapp_pc)$")


async def _pessoa(pid: str) -> dict:
    p = await get_db().pessoas.find_one({"_id": pid})
    if not p:
        raise HTTPException(404, "Pessoa não encontrada.")
    return p


def _pessoa_saida(p: dict) -> dict:
    d = saida(dict(p))
    d["tem_foto"] = bool(p.get("foto_id"))
    d["tem_video"] = bool(p.get("video_id"))
    d.pop("foto_id", None)
    d.pop("video_id", None)
    return d


def recalcula(o: dict) -> dict:
    """Subtotal pelo preço de venda, acréscimo (percentual guardado no orçamento) e saldo."""
    sub = round(sum(valor(i["quantidade"], i.get("preco_venda") or 0) for i in o["itens"]), 2)
    pct = o.get("percentual_acrescimo") or 0
    acr = round(sub * pct / 100, 2)
    o["subtotal"], o["acrescimo"], o["total"] = sub, acr, round(sub + acr, 2)
    o["saldo"] = round(o["total"] - (o.get("pago") or 0), 2)
    o["unidades"] = sum(i["quantidade"] for i in o["itens"])
    return o


async def orcamento_aberto(pessoa: dict, usuario: dict) -> dict:
    """O orçamento em montagem da pessoa (cria um se não houver)."""
    db = get_db()
    o = await db.orcamentos.find_one({"pessoa_id": pessoa["_id"], "situacao": "aberto"})
    if o:
        return o
    o = marca_teste({"_id": str(uuid.uuid4()), "pessoa_id": pessoa["_id"], "pessoa_nome": pessoa.get("nome"),
                     "mercadinho_id": pessoa["mercadinho_id"], "mercadinho_nome": pessoa.get("mercadinho_nome"),
                     "situacao": "aberto", "itens": [], "pago": 0.0, "percentual_acrescimo": None,
                     "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    recalcula(o)
    await db.orcamentos.insert_one(o)
    return o


async def preco_venda(mercadinho_id: str, codigo: str) -> tuple[float | None, str | None]:
    db = get_db()
    pr = await db.precos_mercadinho.find_one({"mercadinho_id": mercadinho_id, "produto_codigo": codigo})
    prod = await db.produtos.find_one({"codigo": codigo}) or {}
    nome = (pr or {}).get("nome") or prod.get("nome")
    if not nome:
        e = await db.estoque_mercadinho.find_one({"mercadinho_id": mercadinho_id, "produto_codigo": codigo})
        nome = (e or {}).get("nome")
    return ((pr or {}).get("preco_venda") or prod.get("preco_venda")), nome


async def saldo_pendente(pessoa_id: str) -> float:
    return round(sum([o.get("saldo", 0) async for o in get_db().orcamentos.find({"pessoa_id": pessoa_id, "situacao": "pendente"})]), 2)


# ---------- pessoas ----------

@router.get("/pessoas")
async def listar(mercadinho_id: str | None = None, busca: str | None = None, _: dict = Depends(pode_ver)):
    db = get_db()
    filtro: dict = {}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if busca and busca.strip():
        t = re.escape(busca.strip())
        filtro["$or"] = [{"nome": {"$regex": t, "$options": "i"}}, {"telefone": {"$regex": t}},
                         {"apartamento": {"$regex": t, "$options": "i"}}]
    pessoas = []
    async for p in db.pessoas.find(filtro).sort("criado_em", -1).limit(200):
        d = _pessoa_saida(p)
        d["saldo_pendente"] = await saldo_pendente(p["_id"])
        pessoas.append(d)
    mercs = [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1)]
    return {"pessoas": pessoas, "mercadinhos": mercs}


@router.post("/pessoas/comparar")
async def comparar(mercadinho_id: str = Form(...), foto: UploadFile = File(...), _: dict = Depends(pode)):
    """Antes de cadastrar: as pessoas do mercadinho para comparar lado a lado (quem deve primeiro) e, se houver
    licença do reconhecimento automático, a semelhança de cada uma."""
    db = get_db()
    candidatos = []
    async for p in db.pessoas.find({"mercadinho_id": mercadinho_id, "foto_id": {"$ne": None}}).sort("criado_em", -1).limit(60):
        saldo = await saldo_pendente(p["_id"])
        candidatos.append({**_pessoa_saida(p), "saldo_pendente": saldo, "semelhanca": None, "_foto": p["foto_id"]})
    automatico = rostos.disponivel()
    if automatico and candidatos:
        nova = await foto.read(midias.LIMITES["foto"] + 1)
        outras = [(c["id"], (await midias.ler(c["_foto"]))[0]) for c in candidatos]
        sem = await rostos.comparar(nova, outras)
        for c in candidatos:
            c["semelhanca"] = sem.get(c["id"])
    for c in candidatos:
        c.pop("_foto")
    candidatos.sort(key=lambda c: (-(c["semelhanca"] or 0), -c["saldo_pendente"]))
    return {"automatico": automatico, "candidatos": candidatos}


@router.post("/pessoas", status_code=201)
async def criar(mercadinho_id: str = Form(...), nome: str = Form(""), telefone: str = Form(""), apartamento: str = Form(""),
                observacao: str = Form(""), foto: UploadFile = File(...), usuario: dict = Depends(pode)):
    db = get_db()
    m = await db.mercadinhos.find_one({"_id": mercadinho_id})
    if not m:
        raise HTTPException(422, "Escolha o mercadinho.")
    pid = str(uuid.uuid4())
    tel = telefone_br(telefone)
    foto_id = await midias.salvar(foto, "foto", pid)
    p = marca_teste({"_id": pid, "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "nome": nome.strip() or None,
                     "telefone": tel, "apartamento": apartamento.strip() or None, "observacao": observacao.strip() or None,
                     "foto_id": foto_id, "video_id": None, "criado_em": datetime.now(timezone.utc),
                     "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    await db.pessoas.insert_one(p)
    await registrar("pessoa_cadastrada", usuario, "pessoa", pid, {"mercadinho": m["nome"], "nome": p["nome"]})
    return _pessoa_saida(p)


@router.get("/pessoas/{pid}")
async def detalhe(pid: str, _: dict = Depends(pode_ver)):
    db = get_db()
    p = await _pessoa(pid)
    orcs = [saida(o) async for o in db.orcamentos.find({"pessoa_id": pid}).sort("criado_em", -1)]
    envios = [saida(e) async for e in db.envios_sindico.find({"pessoa_id": pid}).sort("data", -1)]
    m = await db.mercadinhos.find_one({"_id": p["mercadinho_id"]}) or {}
    return {"pessoa": _pessoa_saida(p), "orcamentos": orcs, "envios_sindico": envios,
            "sindico": {"nome": m.get("sindico_nome"), "telefone": m.get("sindico_telefone")}}


@router.put("/pessoas/{pid}")
async def editar(pid: str, dados: PessoaEdicao, usuario: dict = Depends(pode)):
    """Usado também quando o síndico responde: o operador cadastra o nome ou o telefone."""
    p = await _pessoa(pid)
    mud = {k: (v.strip() or None) for k, v in dados.model_dump(exclude_none=True).items()}
    if "telefone" in mud:
        mud["telefone"] = telefone_br(mud["telefone"])
    if mud:
        db = get_db()
        await db.pessoas.update_one({"_id": pid}, {"$set": mud})
        if "nome" in mud:
            await db.orcamentos.update_many({"pessoa_id": pid}, {"$set": {"pessoa_nome": mud["nome"]}})
        await registrar("pessoa_alterada", usuario, "pessoa", pid, {"antes": {k: p.get(k) for k in mud}, "depois": mud})
    return _pessoa_saida(await _pessoa(pid))


@router.put("/pessoas/{pid}/midia/{tipo}")
async def trocar_midia(pid: str, tipo: str, arquivo: UploadFile = File(...), usuario: dict = Depends(pode)):
    if tipo not in ("foto", "video"):
        raise HTTPException(404, "Use foto ou video.")
    p = await _pessoa(pid)
    novo = await midias.salvar(arquivo, tipo, pid)
    await midias.apagar(p.get(f"{tipo}_id"))
    await get_db().pessoas.update_one({"_id": pid}, {"$set": {f"{tipo}_id": novo, f"{tipo}_apagado_em": None}})
    await registrar(f"pessoa_{tipo}_enviado", usuario, "pessoa", pid, {"arquivo": arquivo.filename})
    return _pessoa_saida(await _pessoa(pid))


@router.get("/pessoas/{pid}/midia/{tipo}")
async def ver_midia(pid: str, tipo: str, _: dict = Depends(pode_ver)):
    if tipo not in ("foto", "video"):
        raise HTTPException(404, "Use foto ou video.")
    p = await _pessoa(pid)
    if not p.get(f"{tipo}_id"):
        raise HTTPException(404, "Sem foto." if tipo == "foto" else "Sem vídeo.")
    dados, ctype = await midias.ler(p[f"{tipo}_id"])
    return Response(dados, media_type=ctype, headers={"Cache-Control": "private, no-store"})


# ---------- identificação pelo síndico (4.4) ----------

def mensagem_sindico(sindico_nome: str | None, mercadinho: str) -> str:
    ola = f"Olá, {sindico_nome}!" if sindico_nome else "Olá!"
    return (f"{ola} Pode nos ajudar a identificar a pessoa desta foto, que esteve no mercadinho {mercadinho}? "
            "Se souber o nome ou o telefone, por favor nos responda. Obrigado!")


@router.post("/pessoas/{pid}/envios-sindico", status_code=201)
async def enviar_sindico(pid: str, dados: EnvioSindico, usuario: dict = Depends(pode)):
    """Registra quem enviou a foto, para quem e quando, e devolve o texto e o link do WhatsApp do síndico."""
    db = get_db()
    p = await _pessoa(pid)
    if not p.get("foto_id"):
        raise HTTPException(422, "Esta pessoa não tem mais foto (apagada pelo prazo).")
    m = await db.mercadinhos.find_one({"_id": p["mercadinho_id"]}) or {}
    texto = mensagem_sindico(m.get("sindico_nome"), p.get("mercadinho_nome"))
    doc = marca_teste({"_id": str(uuid.uuid4()), "pessoa_id": pid, "canal": dados.canal,
                       "sindico_nome": m.get("sindico_nome"), "sindico_telefone": m.get("sindico_telefone"),
                       "mercadinho_id": p["mercadinho_id"], "mercadinho_nome": p.get("mercadinho_nome"),
                       "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "data": datetime.now(timezone.utc)})
    await db.envios_sindico.insert_one(doc)
    await registrar("foto_enviada_sindico", usuario, "pessoa", pid,
                    {"para": m.get("sindico_nome") or "síndico", "telefone": m.get("sindico_telefone"), "canal": dados.canal})
    return {"envio": saida(doc), "texto": texto, "whatsapp_url": whatsapp_url(m.get("sindico_telefone"), texto)}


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
async def produtos_orcamento(oid: str, busca: str | None = None, _: dict = Depends(pode)):
    """Produtos da tabela de preços do mercadinho da pessoa, com o preço de venda."""
    o = await _orcamento(oid)
    db = get_db()
    filtro: dict = {"mercadinho_id": o["mercadinho_id"]}
    nomes = {}
    async for e in db.estoque_mercadinho.find({"mercadinho_id": o["mercadinho_id"]}, {"produto_codigo": 1, "nome": 1}):
        nomes[e["produto_codigo"]] = e.get("nome")
    itens = []
    async for pr in db.precos_mercadinho.find(filtro):
        cod = pr["produto_codigo"]
        nome = pr.get("nome") or nomes.get(cod)
        if not nome:
            prod = await db.produtos.find_one({"codigo": cod}, {"nome": 1})
            nome = (prod or {}).get("nome") or cod
        itens.append({"produto_codigo": cod, "produto_nome": nome, "preco_venda": pr.get("preco_venda"),
                      "categoria": pr.get("categoria")})
    if busca and busca.strip():
        b = busca.strip()
        t = re.compile(re.escape(b), re.I)
        itens = [i for i in itens if i["produto_codigo"] == b or t.search(i["produto_nome"] or "")]
    return sorted(itens, key=lambda i: i["produto_nome"] or "")[:300]


@router.put("/orcamentos/{oid}/itens")
async def definir_itens(oid: str, dados: ItensOrcamento, usuario: dict = Depends(pode)):
    """Troca os itens lançados à mão (os que vieram da conferência ficam)."""
    o = await _orcamento(oid, ("aberto",))
    juntos: dict[str, int] = {}
    for i in dados.itens:
        juntos[i.produto_codigo] = juntos.get(i.produto_codigo, 0) + i.quantidade
    novos = []
    for cod, q in juntos.items():
        pv, nome = await preco_venda(o["mercadinho_id"], cod)
        if not nome:
            raise HTTPException(422, f"Produto {cod} não encontrado.")
        if pv is None:
            raise HTTPException(422, f"{nome} não tem preço de venda na tabela do mercadinho.")
        novos.append({"produto_codigo": cod, "produto_nome": nome, "quantidade": q, "preco_venda": pv, "origem": "manual"})
    o["itens"] = [i for i in o["itens"] if i.get("origem") == "conferencia"] + novos
    recalcula(o)
    await get_db().orcamentos.replace_one({"_id": oid}, o)
    return saida(o)


@router.post("/orcamentos/{oid}/fechar")
async def fechar(oid: str, usuario: dict = Depends(pode)):
    """Fecha o orçamento: entra o acréscimo dos Parâmetros e a dívida vai para os pagamentos pendentes."""
    o = await _orcamento(oid, ("aberto",))
    if not o["itens"]:
        raise HTTPException(422, "Adicione pelo menos um produto.")
    pct = (await ler_parametros())["percentual_acrescimo_cobranca"]
    o.update(situacao="pendente", percentual_acrescimo=pct, fechado_em=datetime.now(timezone.utc),
             fechado_por_id=usuario["_id"], fechado_por_nome=usuario["nome"])
    recalcula(o)
    r = await get_db().orcamentos.replace_one({"_id": oid, "situacao": "aberto"}, o)
    if not r.modified_count:
        raise HTTPException(409, "O orçamento mudou. Atualize a tela.")
    await registrar("orcamento_fechado", usuario, "orcamento", oid,
                    {"pessoa": o.get("pessoa_nome"), "total": o["total"], "acrescimo_pct": pct})
    return saida(o)


@router.post("/orcamentos/{oid}/cancelar")
async def cancelar(oid: str, usuario: dict = Depends(pode)):
    o = await _orcamento(oid, ("aberto", "pendente"))
    if o.get("pago"):
        raise HTTPException(422, "Este orçamento já recebeu pagamento e não pode ser cancelado.")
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
    async for p in db.pessoas.find({"$or": [{"foto_id": {"$ne": None}}, {"video_id": {"$ne": None}}]}):
        orcs = [o async for o in db.orcamentos.find({"pessoa_id": p["_id"], "situacao": {"$ne": "cancelado"}})]
        pagos = [o for o in orcs if o["situacao"] == "pago"]
        if not pagos or any(o["situacao"] != "pago" for o in orcs):
            continue
        if max(o["pago_em"] for o in pagos) > limite:
            continue
        await midias.apagar(p.get("foto_id"))
        await midias.apagar(p.get("video_id"))
        await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"foto_id": None, "video_id": None, "midia_apagada_em": agora}})
        await registrar("midia_apagada_prazo", None, "pessoa", p["_id"], {"dias": dias})
        apagadas += 1
    return apagadas


async def rotina_midias() -> None:
    """Roda na subida do app e a cada 12 horas."""
    while True:
        try:
            await apagar_midias_vencidas()
        except Exception:
            pass
        await asyncio.sleep(12 * 3600)
