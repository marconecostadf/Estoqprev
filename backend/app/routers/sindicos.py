"""Síndicos: cadastro, envio da foto pelo WhatsApp e acompanhamento das respostas (03/12/2026).

Pedido do Marcone:
- o síndico é ligado ao mercadinho e tem só nome e telefone (campos `sindico_nome` e `sindico_telefone` do
  mercadinho, os mesmos da tela Mercadinhos);
- a foto vai pelo WhatsApp (no PC abre o WhatsApp Web; no celular, o compartilhar ou o app; texto pronto, com o nome do síndico). O envio é feito em
  `POST /pessoas/{id}/envios-sindico` (tela da pessoa e da ocorrência) e fica "aguardando resposta";
- tela de acompanhamento com a data e a hora de cada envio; quando o síndico responde, dá-se baixa:
  "identificou" (nome obrigatório; apartamento e telefone opcionais vão para a pessoa e para as ocorrências)
  ou "não reconheceu".
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from .. import midias
from ..auditoria import registrar
from ..db import get_db
from ..security import exige, exige_no_modelo
from ..util import saida
from .mercadinhos import telefone_br
from .pessoas import alterar_pessoa, mensagem_sindico, rotulo, whatsapp_url, whatsapp_web_url

router = APIRouter(prefix="/sindicos", tags=["síndicos"])
pode = exige("sindicos")
# 27/12/2026: no modelo novo, quem vê as câmeras envia a foto e anota a resposta do síndico
pode_acompanhar = exige_no_modelo(("sindicos",), ("ocorrencias",))

AGUARDANDO = {"situacao": {"$in": [None, "aguardando"]}}  # envios antigos (antes desta tela) não têm situação


class SindicoCadastro(BaseModel):
    nome: str = Field(default="", max_length=120)
    telefone: str = Field(default="", max_length=30)


class Baixa(BaseModel):
    resultado: str = Field(pattern="^(identificado|nao_reconheceu)$")
    nome: str = Field(default="", max_length=120)
    apartamento: str = Field(default="", max_length=40)
    telefone: str = Field(default="", max_length=30)
    observacao: str = Field(default="", max_length=500)


class Reenvio(BaseModel):
    canal: str = Field(pattern="^(compartilhar|whatsapp_pc)$")


async def _envio(eid: str) -> dict:
    e = await get_db().envios_sindico.find_one({"_id": eid})
    if not e:
        raise HTTPException(404, "Envio não encontrado.")
    return e


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _dias(desde: datetime, ate: datetime) -> int:
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=timezone.utc)
    return max(0, (ate - desde).days)


# ---------- cadastro ----------

@router.get("")
async def listar_sindicos(_: dict = Depends(pode_acompanhar)):
    db = get_db()
    lista = []
    async for m in db.mercadinhos.find({"ativo": {"$ne": False}}).sort("nome", 1):
        lista.append({"mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "nome": m.get("sindico_nome") or "",
                      "telefone": m.get("sindico_telefone") or "",
                      "aguardando": await db.envios_sindico.count_documents({"mercadinho_id": m["_id"], **AGUARDANDO})})
    return lista


@router.put("/{mercadinho_id}")
async def salvar_sindico(mercadinho_id: str, dados: SindicoCadastro, usuario: dict = Depends(pode)):
    db = get_db()
    m = await db.mercadinhos.find_one({"_id": mercadinho_id})
    if not m:
        raise HTTPException(404, "Mercadinho não encontrado.")
    novo = {"sindico_nome": dados.nome.strip() or None, "sindico_telefone": telefone_br(dados.telefone)}
    if novo["sindico_telefone"] and not novo["sindico_nome"]:
        raise HTTPException(422, "Informe o nome do síndico.")
    await db.mercadinhos.update_one({"_id": mercadinho_id}, {"$set": novo})
    await registrar("sindico_alterado", usuario, "mercadinho", mercadinho_id,
                    {"mercadinho": m["nome"], "antes": {k: m.get(k) for k in novo}, "depois": novo})
    return {"mercadinho_id": mercadinho_id, "mercadinho_nome": m["nome"], "nome": novo["sindico_nome"] or "",
            "telefone": novo["sindico_telefone"] or ""}


# ---------- acompanhamento ----------

@router.get("/envios")
async def listar_envios(situacao: str = "aguardando", mercadinho_id: str | None = None, _: dict = Depends(pode_acompanhar)):
    db = get_db()
    filtro: dict = {}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    contagem = {"aguardando": await db.envios_sindico.count_documents({**filtro, **AGUARDANDO}),
                "respondido": await db.envios_sindico.count_documents({**filtro, "situacao": "respondido"})}
    if situacao == "aguardando":
        filtro.update(AGUARDANDO)
    elif situacao == "respondido":
        filtro["situacao"] = "respondido"
    elif situacao != "todos":
        raise HTTPException(422, "Use aguardando, respondido ou todos.")
    ordem = ("data", 1) if situacao == "aguardando" else ("data", -1)  # quem espera há mais tempo primeiro
    agora = _agora()
    envios = []
    async for e in db.envios_sindico.find(filtro).sort(*ordem).limit(300):
        p = await db.pessoas.find_one({"_id": e["pessoa_id"]}, {"nome": 1, "numero": 1, "foto_id": 1, "apartamento": 1,
                                                               "telefone": 1})
        d = saida(e)
        d.pop("texto", None)
        d["situacao"] = e.get("situacao") or "aguardando"
        d["pessoa_rotulo"] = rotulo(p) if p else (e.get("pessoa_rotulo") or "Pessoa apagada")
        d["pessoa_existe"] = bool(p)
        d["pessoa_nome"] = (p or {}).get("nome") or ""
        d["pessoa_apartamento"] = (p or {}).get("apartamento") or ""
        d["pessoa_telefone"] = (p or {}).get("telefone") or ""
        d["tem_foto"] = bool((p or {}).get("foto_id"))
        d["dias_aguardando"] = _dias(e["data"], agora) if d["situacao"] == "aguardando" else None
        envios.append(d)
    return {"envios": envios, "contagem": contagem}


@router.get("/envios/{eid}/foto")
async def foto_do_envio(eid: str, mini: bool = False, _: dict = Depends(pode_acompanhar)):
    e = await _envio(eid)
    p = await get_db().pessoas.find_one({"_id": e["pessoa_id"]})
    if not p or not p.get("foto_id"):
        raise HTTPException(404, "Sem foto.")
    dados, ctype = await (midias.ler_miniatura if mini else midias.ler)(p["foto_id"])
    return Response(dados, media_type=ctype, headers={"Cache-Control": "private, no-store"})


@router.post("/envios/{eid}/reenviar")
async def reenviar(eid: str, dados: Reenvio, usuario: dict = Depends(pode_acompanhar)):
    """Manda de novo para o mesmo síndico (atual do mercadinho). Fica no mesmo registro, com a lista de reenvios."""
    db = get_db()
    e = await _envio(eid)
    if (e.get("situacao") or "aguardando") != "aguardando":
        raise HTTPException(409, "Este envio já recebeu baixa.")
    p = await db.pessoas.find_one({"_id": e["pessoa_id"]})
    if not p or not p.get("foto_id"):
        raise HTTPException(422, "Esta pessoa não tem mais foto (apagada pelo prazo).")
    m = await db.mercadinhos.find_one({"_id": e["mercadinho_id"]}) or {}
    oc = await db.ocorrencias.find_one({"_id": e["ocorrencia_id"]}) if e.get("ocorrencia_id") else None
    texto = mensagem_sindico(m.get("sindico_nome"), e.get("mercadinho_nome"), oc["data_hora"] if oc else None)
    reenvio = {"data": _agora(), "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "canal": dados.canal}
    await db.envios_sindico.update_one({"_id": eid}, {"$push": {"reenvios": reenvio},
                                                     "$set": {"sindico_nome": m.get("sindico_nome"),
                                                              "sindico_telefone": m.get("sindico_telefone")}})
    await registrar("foto_reenviada_sindico", usuario, "pessoa", e["pessoa_id"],
                    {"para": m.get("sindico_nome") or "síndico", "telefone": m.get("sindico_telefone"), "envio": eid})
    return {"envio": saida(await _envio(eid)), "texto": texto, "whatsapp_url": whatsapp_url(m.get("sindico_telefone"), texto),
            "whatsapp_web_url": whatsapp_web_url(m.get("sindico_telefone"), texto)}


@router.post("/envios/{eid}/baixa")
async def dar_baixa(eid: str, dados: Baixa, usuario: dict = Depends(pode_acompanhar)):
    """O síndico respondeu. "identificado" grava nome/apartamento/telefone na pessoa (e o nome vai para as
    ocorrências e a cobrança); os outros envios da mesma pessoa que ainda esperam recebem baixa junto."""
    db = get_db()
    e = await _envio(eid)
    if (e.get("situacao") or "aguardando") != "aguardando":
        raise HTTPException(409, "Este envio já recebeu baixa.")
    agora = _agora()
    baixa = {"situacao": "respondido", "resultado": dados.resultado, "respondido_em": agora,
             "baixa_por_id": usuario["_id"], "baixa_por_nome": usuario["nome"],
             "observacao_resposta": dados.observacao.strip() or None}
    identificado = None
    if dados.resultado == "identificado":
        if not dados.nome.strip():
            raise HTTPException(422, "Informe o nome que o síndico passou.")
        p = await db.pessoas.find_one({"_id": e["pessoa_id"]})
        if not p:
            raise HTTPException(409, "Esta pessoa foi apagada. Dê baixa como \"não reconheceu\" e cadastre de novo.")
        campos = {"nome": dados.nome, "apartamento": dados.apartamento, "telefone": dados.telefone}
        campos = {k: v for k, v in campos.items() if v.strip() or k == "nome"}
        tel = telefone_br(campos.get("telefone"))  # valida antes de gravar qualquer coisa
        await alterar_pessoa(p, campos, usuario, origem="resposta do síndico")
        identificado = {k: v.strip() for k, v in campos.items()}
        if tel:
            identificado["telefone"] = tel
        baixa["identificado"] = identificado
    await db.envios_sindico.update_one({"_id": eid}, {"$set": baixa})
    juntos = 0
    if identificado:
        r = await db.envios_sindico.update_many(
            {"pessoa_id": e["pessoa_id"], "_id": {"$ne": eid}, **AGUARDANDO},
            {"$set": {**baixa, "observacao_resposta": "Baixa junto com outro envio da mesma pessoa.", "baixa_junto_com": eid}})
        juntos = r.modified_count
    await registrar("sindico_respondeu", usuario, "pessoa", e["pessoa_id"],
                    {"envio": eid, "resultado": dados.resultado, "identificado": identificado,
                     "sindico": e.get("sindico_nome"), "outros_envios_baixados": juntos})
    return {"envio": saida(await _envio(eid)), "outros_envios_baixados": juntos}


@router.post("/envios/{eid}/reabrir")
async def reabrir(eid: str, usuario: dict = Depends(pode_acompanhar)):
    """Desfaz uma baixa dada por engano. Os dados já gravados na pessoa ficam (corrija na tela da pessoa)."""
    db = get_db()
    e = await _envio(eid)
    if e.get("situacao") != "respondido":
        raise HTTPException(409, "Este envio ainda está aguardando resposta.")
    await db.envios_sindico.update_one({"_id": eid}, {
        "$set": {"situacao": "aguardando"},
        "$unset": {k: "" for k in ("resultado", "respondido_em", "baixa_por_id", "baixa_por_nome", "observacao_resposta",
                                   "identificado", "baixa_junto_com")}})
    await registrar("sindico_baixa_desfeita", usuario, "pessoa", e["pessoa_id"],
                    {"envio": eid, "resultado_anterior": e.get("resultado")})
    return saida(await _envio(eid))


@router.delete("/envios/{eid}")
async def excluir(eid: str, usuario: dict = Depends(pode_acompanhar)):
    """Exclui o registro do envio (aguardando ou respondido). Os dados já gravados na pessoa ficam.
    Fica na Auditoria quem excluiu e o que havia no registro."""
    db = get_db()
    e = await _envio(eid)
    await db.envios_sindico.delete_one({"_id": eid})
    await registrar("sindico_envio_excluido", usuario, "pessoa", e["pessoa_id"],
                    {"envio": eid, "pessoa": e.get("pessoa_rotulo"), "mercadinho": e.get("mercadinho_nome"),
                     "enviado_em": e["data"].isoformat() if e.get("data") else None, "reenvios": len(e.get("reenvios", [])),
                     "situacao": e.get("situacao") or "aguardando", "resultado": e.get("resultado")})
    return {"excluido": True}
