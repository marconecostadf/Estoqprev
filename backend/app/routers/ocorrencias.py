"""Ocorrências e reconhecimento de reincidentes (02/12/2026).

Uma ocorrência é um furto visto nas câmeras: mercadinho, data e hora, fotos e trechos de vídeo e os produtos não pagos.
A tela tem 3 passos:
  1. O que aconteceu: mercadinho, data e hora e os arquivos. O servidor acha os rostos (rostos.py) e junta os da
     mesma pessoa;
  2. Quem é: para cada rosto, sugere as pessoas do MESMO mercadinho com semelhança >= mínimo dos Parâmetros
     (padrão 75%). O usuário toca em "É ela", "Não é" ou "Pessoa nova" (vira "Pessoa #N", sem nome). O sistema
     nunca decide sozinho;
  3. O que levou: os produtos da tabela do mercadinho (mesmo componente do orçamento). Ao concluir, o orçamento é
     fechado (entra o acréscimo) e a dívida vai para a Cobrança.
A assinatura do rosto confirmado fica guardada na pessoa e melhora as próximas sugestões.
"""
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel

from .. import midias, rostos
from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..security import exige, exige_no_modelo
from ..verificacao import marcar_itens
from ..util import saida
from .parametros import ler_parametros
from .pesquisa import exige_dia_para_ocorrencia
from .pessoas import (PessoaEdicao, _pessoa, _pessoa_saida, alterar_pessoa, apagar_midias_ocorrencia, assinaturas_do_mercadinho, conferencia_desatualizada, contatos_da_pessoa, fechar_orcamento,
                      guardar_assinaturas, inserir_numerado, recalcula, rotulo, saldo_pendente)

router = APIRouter(prefix="/ocorrencias", tags=["ocorrências"])
pode = exige("ocorrencias")
# 27/12/2026: no modelo novo, quem cobra também abre e altera a ocorrência e envia o relatório de conferência
pode_abrir = exige_no_modelo(("ocorrencias",), ("cobranca", "pessoas"))

BRASILIA = ZoneInfo("America/Sao_Paulo")
MAX_ARQUIVOS = 10
SUGESTOES_POR_ROSTO = 3


class Escolha(BaseModel):
    pessoa_id: str | None = None  # vazio = pessoa nova
    rosto_id: str | None = None


class Recusa(BaseModel):
    pessoa_id: str


class NovaDataHora(BaseModel):
    data_hora: str


def _data_hora(texto: str) -> datetime:
    try:
        d = datetime.fromisoformat(texto.strip().replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, "Informe a data e a hora da ocorrência.")
    if d.tzinfo is None:
        d = d.replace(tzinfo=BRASILIA)
    if d > datetime.now(timezone.utc) + timedelta(minutes=10):
        raise HTTPException(422, "A data e a hora não podem ser no futuro.")
    return d.astimezone(timezone.utc)


async def _ocorrencia(oid: str, aberta: bool = False) -> dict:
    o = await get_db().ocorrencias.find_one({"_id": oid})
    if not o:
        raise HTTPException(404, "Ocorrência não encontrada.")
    if aberta and o["situacao"] != "aberta":
        raise HTTPException(409, "Esta ocorrência já foi concluída.")
    return o


def _resumo(o: dict) -> dict:
    return {"id": o["_id"], "numero": o.get("numero"), "data_hora": o["data_hora"], "situacao": o["situacao"],
            "mercadinho_id": o["mercadinho_id"], "mercadinho_nome": o.get("mercadinho_nome"),
            "pessoa_id": o.get("pessoa_id"), "pessoa_rotulo": o.get("pessoa_rotulo"), "total": o.get("total"),
            "fotos": sum(1 for m in o.get("midias", []) if m["tipo"] == "foto"),
            "videos": sum(1 for m in o.get("midias", []) if m["tipo"] == "video"),
            "rostos": len(o.get("rostos", [])), "midias_apagadas": bool(o.get("midias_apagadas_em")),
            "criado_por_nome": o.get("criado_por_nome")}


async def _sugestoes(o: dict) -> dict[str, list]:
    """Para cada rosto: até 3 pessoas do mesmo mercadinho com semelhança >= mínimo, a maior primeiro."""
    if not o.get("rostos") or not rostos.disponivel():
        return {}
    minima = (await ler_parametros())["semelhanca_minima"]
    assinaturas = await assinaturas_do_mercadinho(o["mercadinho_id"])
    recusadas = set(o.get("recusadas", []))
    db = get_db()
    res: dict[str, list] = {}
    for r in o["rostos"]:
        notas = []
        for pid, vetores in assinaturas.items():
            if pid in recusadas or pid == o.get("pessoa_criada_id"):
                continue
            nota = max((rostos.comparar(v, vetores) for v in r.get("vetores", [])), default=0)
            if nota >= minima:
                notas.append((nota, pid))
        notas.sort(reverse=True)
        lista = []
        for nota, pid in notas[:SUGESTOES_POR_ROSTO]:
            p = await db.pessoas.find_one({"_id": pid})
            if p:
                lista.append({**_pessoa_saida(p), "semelhanca": nota, "saldo_pendente": await saldo_pendente(pid),
                              "ocorrencias": await db.ocorrencias.count_documents({"pessoa_id": pid, "situacao": "concluida"})})
        res[r["id"]] = lista
    return res


async def _conferencias(oid: str) -> list[dict]:
    """Envios do relatório de conferência ao cliente, do mais novo para o mais antigo."""
    return [saida(c) async for c in get_db().contatos_cobranca.find(
        {"ocorrencia_id": oid, "origem": "conferencia", "desatualizada": {"$ne": True}}).sort("data", -1)]


async def _detalhe(o: dict) -> dict:
    db = get_db()
    oc = saida(dict(o))
    oc["rostos"] = [{"id": r["id"], "vezes": r.get("vezes", 1), "tem_recorte": bool(r.get("recorte_id"))} for r in o.get("rostos", [])]
    oc.pop("recusadas", None)
    oc["conferencias"] = await _conferencias(o["_id"])
    params = await ler_parametros()
    d = {"ocorrencia": oc, "reconhecimento": rostos.disponivel(), "semelhanca_minima": params["semelhanca_minima"],
         "sugestoes": {}, "pessoas_do_mercadinho": [], "pessoa": None, "orcamento": None}
    if o["situacao"] == "aberta" and not o.get("pessoa_id"):
        d["sugestoes"] = await _sugestoes(o)
        recusadas = set(o.get("recusadas", []))
        # % de semelhança de cada pessoa da lista com cada rosto da ocorrência, para mostrar ao lado da foto salva
        assinaturas = await assinaturas_do_mercadinho(o["mercadinho_id"]) if o.get("rostos") and rostos.disponivel() else {}
        async for p in db.pessoas.find({"mercadinho_id": o["mercadinho_id"]}).sort("criado_em", -1).limit(60):
            if p["_id"] not in recusadas:
                vetores = assinaturas.get(p["_id"])
                semelhancas = {r["id"]: max((rostos.comparar(v, vetores) for v in r.get("vetores", [])), default=0)
                               for r in o["rostos"]} if vetores else {}
                d["pessoas_do_mercadinho"].append({**_pessoa_saida(p), "saldo_pendente": await saldo_pendente(p["_id"]),
                                                   "semelhancas": semelhancas})
    if o.get("pessoa_id"):
        p = await db.pessoas.find_one({"_id": o["pessoa_id"]})
        d["pessoa"] = _pessoa_saida(p) if p else None
        # "Entrado em contato" só interessa enquanto a pessoa deve
        d["contatos_cobranca"] = await contatos_da_pessoa(o["pessoa_id"]) if await saldo_pendente(o["pessoa_id"]) > 0 else []
    if o.get("orcamento_id"):
        orc = await db.orcamentos.find_one({"_id": o["orcamento_id"]})
        if orc:
            await marcar_itens(db, [orc])
        d["orcamento"] = saida(orc) if orc else None
    return d


@router.get("")
async def listar(mercadinho_id: str | None = None, situacao: str | None = None, _: dict = Depends(pode)):
    db = get_db()
    filtro: dict = {}
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if situacao:
        filtro["situacao"] = situacao
    itens = [_resumo(o) async for o in db.ocorrencias.find(
        filtro, {"rostos.vetores": 0}).sort("data_hora", -1).limit(200)]  # sem as assinaturas dos rostos: são grandes e a lista não usa
    orcs = {o["ocorrencia_id"]: o async for o in db.orcamentos.find(
        {"ocorrencia_id": {"$in": [i["id"] for i in itens]}},
        {"ocorrencia_id": 1, "saldo": 1, "situacao": 1, "itens": 1, "mercadinho_id": 1})}
    await marcar_itens(db, list(orcs.values()))
    for i in itens:  # quanto ainda falta pagar (a lista mostra "falta R$ X" ou "pago")
        orc = orcs.get(i["id"]) or {}
        i["orcamento_situacao"] = orc.get("situacao")
        i["saldo"] = orc.get("saldo") if orc.get("situacao") in ("pendente", "pago") else None
        i["verificacao"] = orc.get("verificacao")  # produtos confirmados pelo levantamento de quebras (07/12/2026)
    # 07/12/2026: a foto da pessoa já foi enviada ao síndico -> a lista mostra "Enviado" ao lado do "Falta R$"
    pids = [i["pessoa_id"] for i in itens if i.get("pessoa_id")]
    enviados = set(await db.envios_sindico.distinct("pessoa_id", {"pessoa_id": {"$in": pids}})) if pids else set()
    for i in itens:
        i["enviado_sindico"] = i.get("pessoa_id") in enviados
    mercs = [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1)]
    return {"ocorrencias": itens, "mercadinhos": mercs, "reconhecimento": rostos.disponivel()}


@router.post("", status_code=201)
async def criar(mercadinho_id: str = Form(...), data_hora: str = Form(...), observacao: str = Form(""),
                arquivos: list[UploadFile] = File(...), usuario: dict = Depends(pode)):
    """Passo 1: grava os arquivos e procura os rostos."""
    db = get_db()
    m = await db.mercadinhos.find_one({"_id": mercadinho_id})
    if not m:
        raise HTTPException(422, "Escolha o mercadinho.")
    quando = _data_hora(data_hora)
    dia_pesquisa = await exige_dia_para_ocorrencia(usuario, m["_id"], quando)  # só a partir do dia pego no calendário
    arquivos = [a for a in arquivos if a.filename or a.size]
    if not arquivos:
        raise HTTPException(422, "Adicione pelo menos uma foto ou um vídeo.")
    if len(arquivos) > MAX_ARQUIVOS:
        raise HTTPException(422, f"No máximo {MAX_ARQUIVOS} arquivos por ocorrência.")
    lidos = []
    for a in arquivos:
        ct = (a.content_type or "").lower()
        tipo = "foto" if ct.startswith("image/") else "video" if ct.startswith("video/") else None
        if not tipo:
            raise HTTPException(422, f"{a.filename}: envie só fotos ou vídeos.")
        dados, ct = await midias.ler_upload(a, tipo)
        lidos.append((a.filename or tipo, ct, tipo, dados))
    oid = str(uuid.uuid4())
    lista_midias = []
    for nome, ct, tipo, dados in lidos:
        mid = await midias.guardar(dados, nome, ct, tipo, ocorrencia_id=oid)
        lista_midias.append({"id": mid, "tipo": tipo, "nome": nome})
    achados = await rostos.extrair([(dados, tipo) for _, _, tipo, dados in lidos])
    lista_rostos = []
    for r in achados:
        rid = str(uuid.uuid4())
        recorte = await midias.guardar(r["recorte"], f"rosto-{rid}.jpg", "image/jpeg", "foto", ocorrencia_id=oid)
        lista_rostos.append({"id": rid, "recorte_id": recorte, "vetores": r["vetores"], "vezes": r["vezes"]})
    o = marca_teste({"_id": oid, "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "data_hora": quando,
                     "observacao": observacao.strip()[:500] or None, "situacao": "aberta", "midias": lista_midias,
                     "rostos": lista_rostos, "recusadas": [], "pessoa_id": None, "orcamento_id": None,
                     "pesquisa_id": dia_pesquisa["_id"], "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    await inserir_numerado("ocorrencias", o)
    await registrar("ocorrencia_criada", usuario, "ocorrencia", oid,
                    {"mercadinho": m["nome"], "arquivos": len(lista_midias), "rostos": len(lista_rostos)})
    return await _detalhe(o)


@router.get("/{oid}")
async def detalhe(oid: str, _: dict = Depends(pode_abrir)):
    return await _detalhe(await _ocorrencia(oid))


@router.get("/{oid}/midias/{mid}")
async def ver_midia(oid: str, mid: str, _: dict = Depends(pode_abrir)):
    o = await _ocorrencia(oid)
    ids = {m["id"] for m in o.get("midias", [])} | {r.get("recorte_id") for r in o.get("rostos", [])}
    if mid not in ids:
        raise HTTPException(404, "Arquivo não encontrado.")
    dados, ctype = await midias.ler(mid)
    return Response(dados, media_type=ctype, headers={"Cache-Control": "private, no-store"})


@router.get("/{oid}/rostos/{rid}")
async def ver_rosto(oid: str, rid: str, _: dict = Depends(pode_abrir)):
    o = await _ocorrencia(oid)
    r = next((r for r in o.get("rostos", []) if r["id"] == rid), None)
    if not r or not r.get("recorte_id"):
        raise HTTPException(404, "Rosto não encontrado.")
    dados, ctype = await midias.ler(r["recorte_id"])
    return Response(dados, media_type=ctype, headers={"Cache-Control": "private, no-store"})


@router.put("/{oid}/data-hora")
async def trocar_data_hora(oid: str, dados: NovaDataHora, usuario: dict = Depends(pode_abrir)):
    """Corrige a data e a hora do fato (cadastro errado). Vale também para ocorrência concluída.
    Cada troca fica guardada na ocorrência (quem, quando, de e para) e na auditoria."""
    o = await _ocorrencia(oid)
    nova = _data_hora(dados.data_hora)
    antiga = o["data_hora"]
    if antiga.tzinfo is None:
        antiga = antiga.replace(tzinfo=timezone.utc)
    if nova == antiga:
        raise HTTPException(422, "A data e a hora são as mesmas de antes.")
    troca = {"de": antiga, "para": nova, "por_id": usuario["_id"], "por_nome": usuario["nome"],
             "em": datetime.now(timezone.utc)}
    await get_db().ocorrencias.update_one({"_id": oid}, {"$set": {"data_hora": nova},
                                                        "$push": {"trocas_data_hora": troca}})
    await conferencia_desatualizada(oid)
    await registrar("ocorrencia_data_trocada", usuario, "ocorrencia", oid,
                    {"numero": o.get("numero"), "de": antiga.isoformat(), "para": nova.isoformat()})
    return await _detalhe(await _ocorrencia(oid))


@router.put("/{oid}/pessoa-dados")
async def dados_da_pessoa(oid: str, dados: PessoaEdicao, usuario: dict = Depends(pode_abrir)):
    """Nome, telefone, apartamento, observação e o responsável (quando a pessoa da foto é, por exemplo, menor de idade
    e quem responde pela dívida é um maior). Vale com a ocorrência aberta ou concluída."""
    o = await _ocorrencia(oid)
    if not o.get("pessoa_id"):
        raise HTTPException(409, "Escolha quem é a pessoa primeiro.")
    p = await _pessoa(o["pessoa_id"])
    await alterar_pessoa(p, dados.model_dump(exclude_none=True), usuario, origem=f"ocorrência #{o.get('numero')}")
    return await _detalhe(await _ocorrencia(oid))


@router.post("/{oid}/conferencias", status_code=201)
async def conferencia_enviada(oid: str, usuario: dict = Depends(pode_abrir)):
    """Relatório de conferência enviado ao cliente pelo WhatsApp (23/12/2026): marca "Entrado em contato" na pessoa,
    junto dos contatos da Cobrança. O envio repetido em até 2 minutos (o WhatsApp não abriu) não conta duas vezes."""
    db = get_db()
    o = await _ocorrencia(oid)
    if not o.get("pessoa_id") or not o.get("orcamento_id"):
        raise HTTPException(422, "Escolha quem é a pessoa antes de enviar o relatório.")
    agora = datetime.now(timezone.utc)
    repetido = await db.contatos_cobranca.find_one(
        {"ocorrencia_id": oid, "origem": "conferencia", "desatualizada": {"$ne": True}, "funcionario_id": usuario["_id"], "data": {"$gte": agora - timedelta(minutes=2)}})
    if not repetido:
        cid = str(uuid.uuid4())
        await db.contatos_cobranca.insert_one(marca_teste({
            "_id": cid, "pessoa_id": o["pessoa_id"], "mercadinho_id": o["mercadinho_id"], "orcamento_ids": [o["orcamento_id"]],
            "ocorrencia_id": oid, "origem": "conferencia", "canal": "whatsapp", "data": agora,
            "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]}))
        await registrar("conferencia_enviada_cliente", usuario, "pessoa", o["pessoa_id"],
                        {"ocorrencia": o.get("numero"), "contato_id": cid})
    return {"conferencias": await _conferencias(oid)}


@router.delete("/{oid}/conferencias/{cid}")
async def desfazer_conferencia(oid: str, cid: str, usuario: dict = Depends(pode_abrir)):
    """Não chegou a enviar: tira a marca (fica na Auditoria)."""
    c = await get_db().contatos_cobranca.find_one_and_delete({"_id": cid, "ocorrencia_id": oid, "origem": "conferencia"})
    if not c:
        raise HTTPException(404, "Envio não encontrado.")
    await registrar("conferencia_envio_desfeito", usuario, "pessoa", c["pessoa_id"], {"data": c["data"]})
    return {"conferencias": await _conferencias(oid)}


@router.post("/{oid}/recusar")
async def recusar(oid: str, dados: Recusa, usuario: dict = Depends(pode)):
    """'Não é': a pessoa sai das sugestões desta ocorrência."""
    o = await _ocorrencia(oid, aberta=True)
    await get_db().ocorrencias.update_one({"_id": oid}, {"$addToSet": {"recusadas": dados.pessoa_id}})
    await registrar("ocorrencia_sugestao_recusada", usuario, "ocorrencia", oid, {"pessoa_id": dados.pessoa_id})
    return await _detalhe(await _ocorrencia(o["_id"]))


@router.post("/{oid}/pessoa")
async def escolher_pessoa(oid: str, dados: Escolha, usuario: dict = Depends(pode)):
    """Passo 2: 'É ela' (pessoa_id) ou 'Pessoa nova' (sem pessoa_id). Guarda a assinatura do rosto na pessoa."""
    db = get_db()
    o = await _ocorrencia(oid, aberta=True)
    if o.get("pessoa_id"):
        raise HTTPException(409, "A pessoa já foi escolhida. Volte um passo para trocar.")
    rosto = next((r for r in o.get("rostos", []) if r["id"] == dados.rosto_id), None) if dados.rosto_id else None
    if dados.rosto_id and not rosto:
        raise HTTPException(422, "Rosto não encontrado nesta ocorrência.")
    rosto = rosto or (o["rostos"][0] if o.get("rostos") else None)
    nota = None
    if dados.pessoa_id:
        p = await _pessoa(dados.pessoa_id)
        if p["mercadinho_id"] != o["mercadinho_id"]:
            raise HTTPException(422, "Esta pessoa é de outro mercadinho.")
        if rosto:
            vet = await db.rostos.find({"pessoa_id": p["_id"]}, {"vetor": 1}).to_list(None)
            if vet:
                nota = max(rostos.comparar(v, [x["vetor"] for x in vet]) for v in rosto["vetores"]) if rosto["vetores"] else None
        criada = False
    else:
        pid = str(uuid.uuid4())
        foto = await _copiar_foto(o, rosto, pid)
        p = marca_teste({"_id": pid, "mercadinho_id": o["mercadinho_id"], "mercadinho_nome": o.get("mercadinho_nome"),
                         "nome": None, "telefone": None, "apartamento": None, "observacao": None, "foto_id": foto,
                         "video_id": None, "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"],
                         "criado_por_nome": usuario["nome"], "assinatura_verificada": True, "criada_pela_ocorrencia": oid})
        await inserir_numerado("pessoas", p)
        criada = True
    if rosto:
        await guardar_assinaturas(p, rosto["vetores"], "ocorrencia", oid)
        if not p.get("foto_id") and not criada:  # foto apagada pelo prazo: volta com o rosto desta ocorrência
            foto = await _copiar_foto(o, rosto, p["_id"])
            await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"foto_id": foto, "foto_da_ocorrencia": oid}})
    orc = marca_teste({"_id": str(uuid.uuid4()), "pessoa_id": p["_id"], "pessoa_nome": p.get("nome"),
                       "mercadinho_id": o["mercadinho_id"], "mercadinho_nome": o.get("mercadinho_nome"), "ocorrencia_id": oid,
                       "situacao": "aberto", "itens": [], "pago": 0.0,
                       "percentual_acrescimo": (await ler_parametros())["percentual_acrescimo_cobranca"],
                       "criado_em": datetime.now(timezone.utc), "criado_por_id": usuario["_id"], "criado_por_nome": usuario["nome"]})
    recalcula(orc)
    await db.orcamentos.insert_one(orc)
    await db.ocorrencias.update_one({"_id": oid}, {"$set": {
        "pessoa_id": p["_id"], "pessoa_rotulo": rotulo(p), "rosto_escolhido_id": rosto["id"] if rosto else None,
        "orcamento_id": orc["_id"], "pessoa_criada_id": p["_id"] if criada else None, "semelhanca_confirmada": nota}})
    await registrar("ocorrencia_pessoa_confirmada", usuario, "ocorrencia", oid,
                    {"pessoa": rotulo(p), "pessoa_nova": criada, "semelhanca": nota})
    return await _detalhe(await _ocorrencia(oid))


async def _copiar_foto(o: dict, rosto: dict | None, pessoa_id: str) -> str | None:
    """Foto da pessoa: o recorte do rosto; sem rosto, a primeira foto da ocorrência."""
    origem = (rosto or {}).get("recorte_id") or next((m["id"] for m in o.get("midias", []) if m["tipo"] == "foto"), None)
    if not origem:
        return None
    dados, ct = await midias.ler(origem)
    return await midias.guardar(dados, "foto.jpg", ct, "foto", pessoa_id=pessoa_id)


async def _desfazer_pessoa(o: dict) -> None:
    db = get_db()
    if o.get("orcamento_id"):
        await db.orcamentos.delete_one({"_id": o["orcamento_id"], "situacao": "aberto"})
    await db.rostos.delete_many({"ocorrencia_id": o["_id"]})
    # a conferência enviada era desta escolha: a marca não fica na pessoa errada (o envio continua na Auditoria)
    await db.contatos_cobranca.delete_many({"ocorrencia_id": o["_id"], "origem": "conferencia"})
    if o.get("pessoa_criada_id"):
        p = await db.pessoas.find_one({"_id": o["pessoa_criada_id"]})
        if p:
            await midias.apagar(p.get("foto_id"))
            await midias.apagar(p.get("video_id"))
            await db.pessoas.delete_one({"_id": p["_id"]})
    else:
        p = await db.pessoas.find_one({"_id": o.get("pessoa_id"), "foto_da_ocorrencia": o["_id"]})
        if p:
            await midias.apagar(p.get("foto_id"))
            await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"foto_id": None, "foto_da_ocorrencia": None}})
    await db.ocorrencias.update_one({"_id": o["_id"]}, {"$set": {
        "pessoa_id": None, "pessoa_rotulo": None, "rosto_escolhido_id": None, "orcamento_id": None,
        "pessoa_criada_id": None, "semelhanca_confirmada": None}})


@router.post("/{oid}/voltar")
async def voltar(oid: str, usuario: dict = Depends(pode)):
    """Do passo 3 para o 2: desfaz a escolha da pessoa (e apaga a pessoa nova criada aqui)."""
    o = await _ocorrencia(oid, aberta=True)
    if not o.get("pessoa_id"):
        raise HTTPException(409, "Ainda não há pessoa escolhida.")
    await _desfazer_pessoa(o)
    await registrar("ocorrencia_pessoa_desfeita", usuario, "ocorrencia", oid, {"pessoa": o.get("pessoa_rotulo")})
    return await _detalhe(await _ocorrencia(oid))


@router.post("/{oid}/concluir")
async def concluir(oid: str, usuario: dict = Depends(pode)):
    """Passo 3: fecha o orçamento (entra o acréscimo e vai para a Cobrança) e conclui a ocorrência."""
    db = get_db()
    o = await _ocorrencia(oid, aberta=True)
    if not o.get("orcamento_id"):
        raise HTTPException(422, "Escolha quem é a pessoa antes de concluir.")
    orc = await db.orcamentos.find_one({"_id": o["orcamento_id"]})
    if not orc or orc["situacao"] != "aberto":
        raise HTTPException(409, "O orçamento desta ocorrência mudou. Atualize a tela.")
    orc = await fechar_orcamento(orc, usuario)
    agora = datetime.now(timezone.utc)
    await db.ocorrencias.update_one({"_id": oid}, {"$set": {"situacao": "concluida", "concluida_em": agora,
                                                           "total": orc["total"], "concluida_por_nome": usuario["nome"]}})
    await db.pessoas.update_one({"_id": o["pessoa_id"]}, {"$set": {"ultima_ocorrencia_em": agora,
                                                                  "midias_nao_identificado_apagadas_em": None}})
    await registrar("ocorrencia_concluida", usuario, "ocorrencia", oid,
                    {"pessoa": o.get("pessoa_rotulo"), "total": orc["total"]})
    return await _detalhe(await _ocorrencia(oid))


@router.delete("/{oid}")
async def descartar(oid: str, usuario: dict = Depends(pode)):
    """Descarta uma ocorrência não concluída: apaga arquivos, rostos e a pessoa nova criada nela."""
    o = await _ocorrencia(oid, aberta=True)
    await _desfazer_pessoa(o)
    await apagar_midias_ocorrencia(o)
    await get_db().ocorrencias.delete_one({"_id": oid})
    await registrar("ocorrencia_descartada", usuario, "ocorrencia", oid, {"numero": o.get("numero")})
    return {"ok": True}
