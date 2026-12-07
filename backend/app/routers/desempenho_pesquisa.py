"""Desempenho na pesquisa (pedido 07/12/2026): tempo de conferência das ocorrências por funcionário.

Regras combinadas com o Marcone:
  - conferência = um dia de um mercadinho no calendário da Pesquisa nas câmeras, já fechado
    (Terminei o dia ou Não houve quebra);
  - conta só o que foi trabalhado a partir de 07/12/2026, pela data em que o funcionário trabalhou
    (data do "Pegou o dia"), e não pela data do dia conferido;
  - tempo de trabalho = do "Pegou o dia" até o fim, sem o almoço e sem a pausa de Fim/Início do expediente;
  - ranking pelo tempo por ocorrência; conferência sem ocorrência fica fora do ranking (só no histórico);
  - almoço: soma das saídas para almoço do funcionário no dia; acima de 1 hora ganha etiqueta;
  - tela só do Administrador.
"""
from collections import defaultdict
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..permissoes import PERFIL_ADMIN
from ..security import usuario_atual
from .pesquisa import BRASILIA, FECHADAS, _dia, minutos_trabalhados

router = APIRouter(prefix="/pesquisa-desempenho", tags=["desempenho na pesquisa"])

MEDIR_DESDE = date(2026, 12, 7)
ALMOCO_LIMITE = 60  # minutos
RANKING = 10


async def so_admin(usuario: dict = Depends(usuario_atual)) -> dict:
    if usuario.get("perfil_id") != PERFIL_ADMIN:
        raise HTTPException(403, "Esta tela é só do administrador.")
    return usuario


def _data_br(quando: datetime) -> date:
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando.astimezone(BRASILIA).date()


def conferencia(p: dict) -> dict | None:
    """Monta a medição de um dia fechado a partir dos horários da última vez que alguém pegou o dia."""
    eventos = p.get("eventos", [])
    pegou = max((i for i, e in enumerate(eventos) if e["tipo"] == "pegou"), default=None)
    if pegou is None:  # "Não houve quebra" marcado direto, sem pegar o dia: não há tempo para medir
        fim = next((e for e in reversed(eventos) if e["tipo"] == "sem_quebra"), None)
        if not fim:
            return None
        return {"inicio": None, "termino": fim["em"], "data": _data_br(fim["em"]), "operador_id": fim["por_id"],
                "operador_nome": fim["por_nome"], "minutos": None, "almocos": [], "direto": True}
    sessao = eventos[pegou:]
    fim = next((e for e in reversed(sessao) if e["tipo"] in ("terminou", "sem_quebra")), None)
    if not fim:
        return None
    almocos, saida = [], None
    for e in sessao:
        if e["tipo"] == "saiu_almoco":
            saida = e["em"]
        elif e["tipo"] == "voltou_almoco" and saida is not None:
            almocos.append((_data_br(saida), int((e["em"] - saida).total_seconds() // 60)))
            saida = None
    ini = sessao[0]
    return {"inicio": ini["em"], "termino": fim["em"], "data": _data_br(ini["em"]), "operador_id": ini["por_id"],
            "operador_nome": ini["por_nome"], "minutos": minutos_trabalhados(sessao), "almocos": almocos, "direto": False}


@router.get("")
async def desempenho(de: str | None = None, ate: str | None = None, operador_id: str | None = None,
                     _: dict = Depends(so_admin)):
    inicio = max(_dia(de), MEDIR_DESDE) if de else MEDIR_DESDE
    fim = _dia(ate) if ate else None
    desde_utc = datetime.combine(inicio, time.min, BRASILIA).astimezone(timezone.utc)
    db = get_db()
    linhas, todos = [], set()
    async for p in db.pesquisa_dias.find({"situacao": {"$in": list(FECHADAS)}, "termino": {"$gte": desde_utc}}):
        c = conferencia(p)
        if not c or c["data"] < inicio or (fim and c["data"] > fim):
            continue
        todos.add((c["operador_id"], c["operador_nome"]))
        if operador_id and c["operador_id"] != operador_id:
            continue
        c.update(id=p["_id"], dia=p["dia"], mercadinho_id=p.get("mercadinho_id"),
                 mercadinho_nome=p.get("mercadinho_nome"), situacao=p["situacao"])
        linhas.append(c)

    ids = [c["id"] for c in linhas]
    contagem = {r["_id"]: r["n"] async for r in db.ocorrencias.aggregate(
        [{"$match": {"pesquisa_id": {"$in": ids}}}, {"$group": {"_id": "$pesquisa_id", "n": {"$sum": 1}}}])}

    # almoço somado por funcionário e dia (data em que saiu para o almoço)
    almoco_dia: dict[tuple[str, date], int] = defaultdict(int)
    for c in linhas:
        for d, m in c["almocos"]:
            almoco_dia[(c["operador_id"], d)] += m

    conferencias = []
    for c in linhas:
        n = contagem.get(c["id"], 0)
        almoco = almoco_dia.get((c["operador_id"], c["data"]), 0)
        conferencias.append({
            "id": c["id"], "data": c["data"].isoformat(), "dia_conferido": c["dia"],
            "mercadinho_id": c["mercadinho_id"], "mercadinho_nome": c["mercadinho_nome"], "situacao": c["situacao"],
            "operador_id": c["operador_id"], "operador_nome": c["operador_nome"],
            "inicio": c["inicio"], "termino": c["termino"], "minutos": c["minutos"], "ocorrencias": n,
            "minutos_por_ocorrencia": round(c["minutos"] / n, 1) if n and c["minutos"] is not None else None,
            "almoco_minutos_no_dia": almoco, "almoco_longo": almoco > ALMOCO_LIMITE, "direto": c["direto"],
        })
    conferencias.sort(key=lambda c: (c["data"], c["termino"]), reverse=True)

    no_ranking = [c for c in conferencias if c["minutos_por_ocorrencia"] is not None]
    rapidas = sorted(no_ranking, key=lambda c: (c["minutos_por_ocorrencia"], c["minutos"]))[:RANKING]
    demoradas = sorted(no_ranking, key=lambda c: (-c["minutos_por_ocorrencia"], -c["minutos"]))[:RANKING]

    por_func: dict[str, dict] = {}
    for c in conferencias:
        f = por_func.setdefault(c["operador_id"], {
            "operador_id": c["operador_id"], "operador_nome": c["operador_nome"], "conferencias": 0, "ocorrencias": 0,
            "minutos": 0, "_medidas": 0, "_min_com_oc": 0, "_dias": set(), "_dias_almoco": set()})
        f["conferencias"] += 1
        f["ocorrencias"] += c["ocorrencias"]
        if c["minutos"] is not None:
            f["minutos"] += c["minutos"]
            f["_medidas"] += 1
            f["_dias"].add(c["data"])
            if c["ocorrencias"]:
                f["_min_com_oc"] += c["minutos"]
        if c["almoco_longo"]:
            f["_dias_almoco"].add(c["data"])
    funcionarios = []
    for f in por_func.values():
        dias = len(f.pop("_dias"))
        medidas, com_oc = f.pop("_medidas"), f.pop("_min_com_oc")
        f["dias_trabalhados"] = dias
        f["dias_almoco_longo"] = len(f.pop("_dias_almoco"))
        f["media_por_conferencia"] = round(f["minutos"] / medidas) if medidas else None
        f["media_por_dia"] = round(f["minutos"] / dias) if dias else None
        f["media_por_ocorrencia"] = round(com_oc / f["ocorrencias"], 1) if f["ocorrencias"] else None
        funcionarios.append(f)
    funcionarios.sort(key=lambda f: (f["media_por_ocorrencia"] is None, f["media_por_ocorrencia"] or 0, f["operador_nome"]))

    operadores = sorted(todos, key=lambda o: o[1])
    return {"desde": MEDIR_DESDE.isoformat(), "de": inicio.isoformat(), "ate": fim.isoformat() if fim else None,
            "almoco_limite_minutos": ALMOCO_LIMITE, "funcionarios": funcionarios, "mais_rapidas": rapidas,
            "mais_demoradas": demoradas, "conferencias": conferencias,
            "operadores": [{"id": i, "nome": n} for i, n in operadores]}
