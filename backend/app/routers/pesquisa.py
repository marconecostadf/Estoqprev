"""Pesquisa nas câmeras: agenda dos dias por mercadinho (03/12/2026).

Antes de registrar uma ocorrência, o operador pega um dia (que já passou) de um mercadinho e assiste às gravações
daquele dia. Cada mercadinho em cada dia tem uma cor:
  - verde: livre, ninguém pegou;
  - amarelo: um operador está pesquisando (inclui as pausas de almoço e de fim do expediente, o dia continua dele);
  - vermelho: terminado;
  - azul: não houve quebra (05/12/2026), marcado direto no dia verde ou no lugar de "Terminei o dia".
Regras do Marcone:
  - só dias que já passaram (nem hoje, nem futuro);
  - um operador por mercadinho e dia; o operador com um dia em aberto não pega outro até terminar;
  - pausas em par: "Saí para o almoço" -> "Voltei do almoço" e "Fim do expediente" -> "Início do expediente";
  - na pausa (08/12/2026) o operador informa o horário da GRAVAÇÃO em que parou de assistir, para retomar dali
    na volta (fica no evento da pausa e em `horario_gravacao` do dia);
  - só o administrador libera um dia pego por outro ou reabre um dia terminado (com motivo);
  - tudo fica no histórico (eventos) para consulta.
A Nova ocorrência só é aceita de quem está trabalhando no dia (não pausado), do mesmo mercadinho e com a data do dia.
"Terminei o dia" é recusado enquanto houver ocorrência desse dia em andamento (aberta, sem concluir), 11/12/2026.
"""
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..permissoes import PERFIL_ADMIN
from ..security import exige
from ..util import saida

router = APIRouter(prefix="/pesquisa", tags=["pesquisa nas câmeras"])
pode = exige("ocorrencias")

BRASILIA = ZoneInfo("America/Sao_Paulo")
ABERTAS = ("em_andamento", "almoco", "fora_expediente")  # o dia está com o operador (amarelo)
NOMES_EVENTO = {
    "pegou": "Pegou o dia", "saiu_almoco": "Saiu para o almoço", "voltou_almoco": "Voltou do almoço",
    "fim_expediente": "Fim do expediente", "inicio_expediente": "Início do expediente", "terminou": "Terminou",
    "sem_quebra": "Não houve quebra", "liberado": "Dia liberado pelo administrador", "reaberto": "Dia reaberto pelo administrador",
}
# o que conta como trabalho: do início (pegou/voltou/início do expediente) até a próxima pausa ou fim
INICIA = {"pegou", "voltou_almoco", "inicio_expediente"}
PARA = {"saiu_almoco", "fim_expediente", "terminou", "sem_quebra", "liberado"}
FECHADAS = ("terminado", "sem_quebra")  # dia pronto: vermelho (terminado) ou azul (não houve quebra)


class Pegar(BaseModel):
    mercadinho_id: str
    dia: str  # AAAA-MM-DD


class Motivo(BaseModel):
    motivo: str = ""


class Pausa(BaseModel):
    horario_gravacao: str = ""  # HH:MM da gravação em que o operador parou de assistir


def _horario_gravacao(dados: Pausa | None) -> str:
    texto = (dados.horario_gravacao if dados else "").strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", texto)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise HTTPException(422, "Informe o horário da gravação em que você parou (ex.: 14:35).")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def hoje() -> date:
    return datetime.now(BRASILIA).date()


def dia_de(quando: datetime) -> str:
    """Dia (em Brasília) de uma data e hora."""
    return quando.astimezone(BRASILIA).date().isoformat()


def _dia(texto: str) -> date:
    try:
        return date.fromisoformat(texto.strip()[:10])
    except ValueError:
        raise HTTPException(422, "Escolha o dia no calendário.")


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[0:4]}"


def eh_admin(usuario: dict) -> bool:
    return usuario.get("perfil_id") == PERFIL_ADMIN


def minutos_trabalhados(eventos: list[dict], agora: datetime | None = None) -> int:
    total, inicio = 0.0, None
    for e in eventos:
        if e["tipo"] in INICIA and inicio is None:
            inicio = e["em"]
        elif e["tipo"] in PARA and inicio is not None:
            total += (e["em"] - inicio).total_seconds()
            inicio = None
    if inicio is not None:  # ainda trabalhando
        total += ((agora or datetime.now(timezone.utc)) - inicio).total_seconds()
    return int(total // 60)


def _evento(tipo: str, usuario: dict, motivo: str | None = None, horario_gravacao: str | None = None) -> dict:
    e = {"tipo": tipo, "nome": NOMES_EVENTO[tipo], "em": datetime.now(timezone.utc), "por_id": usuario["_id"], "por_nome": usuario["nome"]}
    if motivo:
        e["motivo"] = motivo
    if horario_gravacao:
        e["horario_gravacao"] = horario_gravacao
    return e


def _saida(p: dict) -> dict:
    d = saida(dict(p))
    d.pop("aberto_por", None)
    d["minutos_trabalhados"] = minutos_trabalhados(p.get("eventos", []))
    d["cor"] = cor(p["situacao"])
    return d


def cor(situacao: str) -> str:
    if situacao in ABERTAS:
        return "amarelo"
    return {"terminado": "vermelho", "sem_quebra": "azul"}.get(situacao, "verde")


async def dia_do_operador(usuario_id: str) -> dict | None:
    """O dia que o operador está segurando (pesquisando ou em pausa), se houver."""
    return await get_db().pesquisa_dias.find_one({"operador_id": usuario_id, "situacao": {"$in": list(ABERTAS)}})


async def exige_dia_para_ocorrencia(usuario: dict, mercadinho_id: str, quando: datetime) -> dict:
    """Nova ocorrência: só de quem está trabalhando no dia (sem pausa), no mesmo mercadinho e com a data do dia."""
    p = await dia_do_operador(usuario["_id"])
    if not p:
        raise HTTPException(409, "Para registrar uma ocorrência, pegue antes um dia no calendário da pesquisa.")
    if p["situacao"] == "almoco":
        raise HTTPException(409, "Você está no almoço. Toque em \"Voltei do almoço\" para continuar.")
    if p["situacao"] == "fora_expediente":
        raise HTTPException(409, "Seu expediente está encerrado. Toque em \"Início do expediente\" para continuar.")
    if p["mercadinho_id"] != mercadinho_id:
        raise HTTPException(422, f"Você está pesquisando o mercadinho {p['mercadinho_nome']}. A ocorrência tem que ser dele.")
    if dia_de(quando) != p["dia"]:
        raise HTTPException(422, f"A data da ocorrência tem que ser do dia que você pegou ({_br(p['dia'])}).")
    return p


async def _do_operador(pid: str, usuario: dict) -> dict:
    p = await get_db().pesquisa_dias.find_one({"_id": pid})
    if not p:
        raise HTTPException(404, "Dia não encontrado.")
    if p["situacao"] not in ABERTAS or p.get("operador_id") != usuario["_id"]:
        raise HTTPException(409, "Este dia não está com você.")
    return p


async def _mudar(p: dict, usuario: dict, de: tuple[str, ...], para: str, tipo: str, erro: str,
                 horario_gravacao: str | None = None) -> dict:
    if p["situacao"] not in de:
        raise HTTPException(409, erro)
    ev = _evento(tipo, usuario, horario_gravacao=horario_gravacao)
    mud: dict = {"$set": {"situacao": para}, "$push": {"eventos": ev}}
    if horario_gravacao:  # a volta mostra de onde continuar a gravação
        mud["$set"]["horario_gravacao"] = horario_gravacao
    if para in FECHADAS:
        mud["$set"]["termino"] = ev["em"]
        mud["$unset"] = {"aberto_por": ""}
    r = await get_db().pesquisa_dias.find_one_and_update(
        {"_id": p["_id"], "situacao": p["situacao"], "operador_id": usuario["_id"]}, mud, return_document=True)
    if not r:
        raise HTTPException(409, "O dia mudou enquanto você tocava. Atualize a tela.")
    det = {"mercadinho": p["mercadinho_nome"], "dia": p["dia"]}
    if horario_gravacao:
        det["horario_gravacao"] = horario_gravacao
    await registrar(f"pesquisa_{tipo}", usuario, "pesquisa_dia", p["_id"], det)
    return _saida(r)


@router.get("/agenda")
async def agenda(mes: str | None = None, usuario: dict = Depends(pode)):
    """Mês da agenda: para cada dia, a cor de cada mercadinho e quem está com ele."""
    h = hoje()
    try:
        ini = date.fromisoformat(f"{mes}-01") if mes else h.replace(day=1)
    except ValueError:
        raise HTTPException(422, "Mês inválido.")
    fim = (ini.replace(day=28) + timedelta(days=4)).replace(day=1)
    db = get_db()
    mercs = [{"id": m["_id"], "nome": m["nome"]} async for m in db.mercadinhos.find({"ativo": True}).sort("nome", 1)]
    dias: dict[str, dict] = {}
    async for p in db.pesquisa_dias.find({"dia": {"$gte": ini.isoformat(), "$lt": fim.isoformat()}}):
        dias.setdefault(p["dia"], {})[p["mercadinho_id"]] = {
            "id": p["_id"], "situacao": p["situacao"], "cor": cor(p["situacao"]), "operador_nome": p.get("operador_nome")}
    meu = await dia_do_operador(usuario["_id"])
    return {"mes": ini.isoformat()[:7], "hoje": h.isoformat(), "mercadinhos": mercs, "dias": dias,
            "meu_dia": _saida(meu) if meu else None, "admin": eh_admin(usuario)}


@router.get("/meu-dia")
async def meu_dia(usuario: dict = Depends(pode)):
    p = await dia_do_operador(usuario["_id"])
    return _saida(p) if p else None


async def _dia_e_mercadinho(dados: Pegar) -> tuple[str, dict]:
    d = _dia(dados.dia)
    if d >= hoje():
        raise HTTPException(422, "Só dá para pegar dias que já passaram.")
    m = await get_db().mercadinhos.find_one({"_id": dados.mercadinho_id, "ativo": True})
    if not m:
        raise HTTPException(422, "Escolha o mercadinho.")
    return d.isoformat(), m


def _ja_ocupado(outro: dict, dia: str, m: dict) -> HTTPException:
    if outro.get("situacao") == "terminado":
        return HTTPException(409, f"O dia {_br(dia)} do {m['nome']} já foi terminado por {outro.get('operador_nome')}.")
    if outro.get("situacao") == "sem_quebra":
        return HTTPException(409, f"O dia {_br(dia)} do {m['nome']} já foi marcado sem quebra por {outro.get('operador_nome')}.")
    return HTTPException(409, f"O dia {_br(dia)} do {m['nome']} já está com {outro.get('operador_nome', 'outro operador')}.")


@router.post("/pegar", status_code=201)
async def pegar(dados: Pegar, usuario: dict = Depends(pode)):
    db = get_db()
    dia, m = await _dia_e_mercadinho(dados)
    atual = await dia_do_operador(usuario["_id"])
    if atual:
        raise HTTPException(409, f"Você já está com o dia {_br(atual['dia'])} do {atual['mercadinho_nome']}. Termine esse antes de pegar outro.")
    ev = _evento("pegou", usuario)
    novo = {"situacao": "em_andamento", "aberto_por": usuario["_id"], "operador_id": usuario["_id"], "operador_nome": usuario["nome"], "inicio": ev["em"], "termino": None}
    # dia cancelado ou reaberto pelo administrador volta a ser pego no mesmo registro (as ocorrências continuam ligadas a ele)
    try:
        p = await db.pesquisa_dias.find_one_and_update({"mercadinho_id": m["_id"], "dia": dia, "situacao": "livre"},
                                                       {"$set": novo, "$push": {"eventos": ev}}, return_document=True)
    except DuplicateKeyError:  # o operador pegou outro dia ao mesmo tempo (índice aberto_por)
        raise HTTPException(409, "Você já está com outro dia. Termine esse antes de pegar outro.")
    if not p:
        p = marca_teste({"_id": str(uuid.uuid4()), "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "dia": dia,
                         **novo, "eventos": [ev], "criado_em": ev["em"]})
        try:
            await db.pesquisa_dias.insert_one(p)
        except DuplicateKeyError:
            if await dia_do_operador(usuario["_id"]):
                raise HTTPException(409, "Você já está com outro dia. Termine esse antes de pegar outro.")
            outro = await db.pesquisa_dias.find_one({"mercadinho_id": m["_id"], "dia": dia}) or {}
            raise _ja_ocupado(outro, dia, m)
    await registrar("pesquisa_pegou", usuario, "pesquisa_dia", p["_id"], {"mercadinho": m["nome"], "dia": dia})
    return _saida(p)


@router.post("/sem-quebra", status_code=201)
async def sem_quebra_direto(dados: Pegar, usuario: dict = Depends(pode)):
    """Dia verde (05/12/2026): o operador marca direto que não houve quebra, sem pegar o dia. O dia fica azul."""
    db = get_db()
    dia, m = await _dia_e_mercadinho(dados)
    ev = _evento("sem_quebra", usuario)
    novo = {"situacao": "sem_quebra", "operador_id": usuario["_id"], "operador_nome": usuario["nome"], "inicio": ev["em"], "termino": ev["em"]}
    p = await db.pesquisa_dias.find_one_and_update({"mercadinho_id": m["_id"], "dia": dia, "situacao": "livre"},
                                                   {"$set": novo, "$push": {"eventos": ev}}, return_document=True)
    if not p:
        p = marca_teste({"_id": str(uuid.uuid4()), "mercadinho_id": m["_id"], "mercadinho_nome": m["nome"], "dia": dia,
                         **novo, "eventos": [ev], "criado_em": ev["em"]})
        try:
            await db.pesquisa_dias.insert_one(p)
        except DuplicateKeyError:
            outro = await db.pesquisa_dias.find_one({"mercadinho_id": m["_id"], "dia": dia}) or {}
            raise _ja_ocupado(outro, dia, m)
    await registrar("pesquisa_sem_quebra", usuario, "pesquisa_dia", p["_id"], {"mercadinho": m["nome"], "dia": dia})
    return _saida(p)


@router.post("/{pid}/almoco")
async def sair_almoco(pid: str, dados: Pausa | None = None, usuario: dict = Depends(pode)):
    p = await _do_operador(pid, usuario)
    if p["situacao"] != "em_andamento":
        raise HTTPException(409, "Para sair para o almoço, o dia tem que estar em andamento.")
    return await _mudar(p, usuario, ("em_andamento",), "almoco", "saiu_almoco", "Para sair para o almoço, o dia tem que estar em andamento.",
                        _horario_gravacao(dados))


@router.post("/{pid}/voltar-almoco")
async def voltar_almoco(pid: str, usuario: dict = Depends(pode)):
    p = await _do_operador(pid, usuario)
    return await _mudar(p, usuario, ("almoco",), "em_andamento", "voltou_almoco", "Você não saiu para o almoço.")


@router.post("/{pid}/fim-expediente")
async def fim_expediente(pid: str, dados: Pausa | None = None, usuario: dict = Depends(pode)):
    p = await _do_operador(pid, usuario)
    erro = "Para encerrar o expediente, o dia tem que estar em andamento (volte do almoço antes)."
    if p["situacao"] != "em_andamento":
        raise HTTPException(409, erro)
    return await _mudar(p, usuario, ("em_andamento",), "fora_expediente", "fim_expediente", erro, _horario_gravacao(dados))


@router.post("/{pid}/inicio-expediente")
async def inicio_expediente(pid: str, usuario: dict = Depends(pode)):
    p = await _do_operador(pid, usuario)
    return await _mudar(p, usuario, ("fora_expediente",), "em_andamento", "inicio_expediente", "Seu expediente não foi encerrado.")


@router.post("/{pid}/terminar")
async def terminar(pid: str, usuario: dict = Depends(pode)):
    """Terminei o dia. Não termina com ocorrência deste dia ainda em andamento (sem concluir), 11/12/2026."""
    p = await _do_operador(pid, usuario)
    aberta = await get_db().ocorrencias.find_one({"pesquisa_id": pid, "situacao": "aberta"}, {"numero": 1})
    if aberta:
        n = f" nº {aberta['numero']}" if aberta.get("numero") else ""
        raise HTTPException(409, f"Há uma ocorrência{n} em andamento neste dia. Conclua ou exclua a ocorrência antes de terminar o dia.")
    return await _mudar(p, usuario, ("em_andamento",), "terminado", "terminou",
                        "Para terminar, o dia tem que estar em andamento (volte da pausa antes).")


@router.post("/{pid}/sem-quebra")
async def sem_quebra(pid: str, usuario: dict = Depends(pode)):
    """No lugar de "Terminei o dia" (05/12/2026): o operador termina o dia dizendo que não houve quebra. Fica azul.
    Se já registrou ocorrência neste dia, houve quebra: tem que usar "Terminei o dia"."""
    p = await _do_operador(pid, usuario)
    if await get_db().ocorrencias.count_documents({"pesquisa_id": pid}, limit=1):
        raise HTTPException(409, "Você registrou ocorrência neste dia, então houve quebra. Use \"Terminei o dia\".")
    return await _mudar(p, usuario, ("em_andamento",), "sem_quebra", "sem_quebra",
                        "Para marcar que não houve quebra, o dia tem que estar em andamento (volte da pausa antes).")


async def _admin_libera(pid: str, dados: Motivo, usuario: dict, de: tuple[str, ...], tipo: str, erro: str) -> dict:
    if not eh_admin(usuario):
        raise HTTPException(403, "Só o administrador pode fazer isso.")
    motivo = dados.motivo.strip()[:300]
    if not motivo:
        raise HTTPException(422, "Escreva o motivo.")
    db = get_db()
    p = await db.pesquisa_dias.find_one({"_id": pid})
    if not p:
        raise HTTPException(404, "Dia não encontrado.")
    if p["situacao"] not in de:
        raise HTTPException(409, erro)
    ev = _evento(tipo, usuario, motivo)
    r = await db.pesquisa_dias.find_one_and_update(
        {"_id": pid, "situacao": p["situacao"]},
        {"$set": {"situacao": "livre", "operador_id": None, "operador_nome": None, "inicio": None, "termino": None},
         "$unset": {"aberto_por": ""}, "$push": {"eventos": ev}}, return_document=True)
    if not r:
        raise HTTPException(409, "O dia mudou enquanto você tocava. Atualize a tela.")
    await registrar(f"pesquisa_{tipo}", usuario, "pesquisa_dia", pid,
                    {"mercadinho": p["mercadinho_nome"], "dia": p["dia"], "operador": p.get("operador_nome"), "motivo": motivo})
    return _saida(r)


@router.post("/{pid}/cancelar")
async def cancelar(pid: str, dados: Motivo | None = None, usuario: dict = Depends(pode)):
    """Administrador cancela o dia que está com um operador (04/12/2026): apaga os horários dele (do "Pegou o dia"
    em diante) e o dia volta a ficar verde para outro pegar. As ocorrências já registradas continuam no dia.
    Fica só um registro na Auditoria (quem cancelou, de quem e o motivo)."""
    if not eh_admin(usuario):
        raise HTTPException(403, "Só o administrador pode fazer isso.")
    db = get_db()
    p = await db.pesquisa_dias.find_one({"_id": pid})
    if not p:
        raise HTTPException(404, "Dia não encontrado.")
    if p["situacao"] not in ABERTAS:
        raise HTTPException(409, "Este dia não está com nenhum operador.")
    eventos = p.get("eventos", [])
    ultimo = max((i for i, e in enumerate(eventos) if e["tipo"] == "pegou"), default=0)
    r = await db.pesquisa_dias.find_one_and_update(
        {"_id": pid, "situacao": p["situacao"], "operador_id": p.get("operador_id")},
        {"$set": {"situacao": "livre", "operador_id": None, "operador_nome": None, "inicio": None, "termino": None,
                  "eventos": eventos[:ultimo]},
         "$unset": {"aberto_por": ""}}, return_document=True)
    if not r:
        raise HTTPException(409, "O dia mudou enquanto você tocava. Atualize a tela.")
    await registrar("pesquisa_cancelado", usuario, "pesquisa_dia", pid,
                    {"mercadinho": p["mercadinho_nome"], "dia": p["dia"], "operador": p.get("operador_nome"),
                     "motivo": (dados.motivo.strip()[:300] if dados else "") or None, "horarios_apagados": len(eventos) - ultimo})
    return _saida(r)


@router.post("/{pid}/reabrir")
async def reabrir(pid: str, dados: Motivo, usuario: dict = Depends(pode)):
    """Administrador reabre um dia terminado ou sem quebra. O dia volta a ficar verde para alguém pegar."""
    return await _admin_libera(pid, dados, usuario, FECHADAS, "reaberto", "Só um dia terminado ou sem quebra pode ser reaberto.")


@router.get("/historico")
async def historico(de: str | None = None, ate: str | None = None, mercadinho_id: str | None = None,
                    operador_id: str | None = None, _: dict = Depends(pode)):
    """Consulta: dias pesquisados no período, com quem pegou, início, término e tempo trabalhado."""
    filtro: dict = {}
    if de or ate:
        filtro["dia"] = {}
        if de:
            filtro["dia"]["$gte"] = _dia(de).isoformat()
        if ate:
            filtro["dia"]["$lte"] = _dia(ate).isoformat()
    if mercadinho_id:
        filtro["mercadinho_id"] = mercadinho_id
    if operador_id:  # quem trabalhou no dia em algum momento
        filtro["eventos.por_id"] = operador_id
    else:  # dia cancelado sem nada antes: não aparece na consulta
        filtro["eventos.0"] = {"$exists": True}
    db = get_db()
    itens = [_saida(p) async for p in db.pesquisa_dias.find(filtro).sort([("dia", -1), ("mercadinho_nome", 1)]).limit(500)]
    ids = [i["id"] for i in itens]
    contagem = {c["_id"]: c["n"] async for c in db.ocorrencias.aggregate(
        [{"$match": {"pesquisa_id": {"$in": ids}}}, {"$group": {"_id": "$pesquisa_id", "n": {"$sum": 1}}}])}
    for i in itens:
        i["ocorrencias"] = contagem.get(i["id"], 0)
    operadores: dict[str, str] = {}
    async for p in db.pesquisa_dias.find({}, {"eventos.por_id": 1, "eventos.por_nome": 1}):
        for e in p.get("eventos", []):
            operadores[e["por_id"]] = e["por_nome"]
    return {"dias": itens, "operadores": sorted(({"id": k, "nome": v} for k, v in operadores.items()), key=lambda o: o["nome"])}


@router.get("/{pid}")
async def detalhe(pid: str, _: dict = Depends(pode)):
    db = get_db()
    p = await db.pesquisa_dias.find_one({"_id": pid})
    if not p:
        raise HTTPException(404, "Dia não encontrado.")
    d = _saida(p)
    d["ocorrencias"] = [{"id": o["_id"], "numero": o.get("numero"), "data_hora": o["data_hora"], "situacao": o["situacao"],
                         "criado_por_nome": o.get("criado_por_nome")}
                        async for o in db.ocorrencias.find({"pesquisa_id": pid}).sort("data_hora", 1)]
    return d
