from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auditoria import registrar
from ..calculos import custo_pelo_percentual
from ..db import get_db
from ..permissoes import PERFIL_ADMIN
from ..pix import CIDADE_MAX, NOME_MAX
from ..security import exige
from ..seed import PARAMETROS_PADRAO

router = APIRouter(prefix="/parametros", tags=["parâmetros"])
pode = exige("parametros")

PRAZOS_VALIDOS = (30, 40)


class ParametrosEdicao(BaseModel):
    percentual_custo: float | None = None
    prazo_alerta_validade_dias: int | None = None
    dias_alerta_importacao: int | None = None
    percentual_acrescimo_cobranca: float | None = None
    dias_apagar_midia: int | None = None
    endereco_cameras: str | None = None
    semelhanca_minima: int | None = None
    dias_apagar_nao_identificado: int | None = None
    usar_vencidos_central: bool | None = None
    pix_chave: str | None = None
    pix_nome: str | None = None
    pix_cidade: str | None = None
    modelo_prevencao: Literal["novo", "anterior"] | None = None


async def ler_parametros() -> dict:
    doc = await get_db().parametros.find_one({"_id": "geral"}) or dict(PARAMETROS_PADRAO)
    return {"percentual_custo": doc["percentual_custo"], "prazo_alerta_validade_dias": doc["prazo_alerta_validade_dias"],
            "dias_alerta_importacao": doc.get("dias_alerta_importacao", PARAMETROS_PADRAO["dias_alerta_importacao"]),
            "percentual_acrescimo_cobranca": doc.get("percentual_acrescimo_cobranca", PARAMETROS_PADRAO["percentual_acrescimo_cobranca"]),
            "dias_apagar_midia": doc.get("dias_apagar_midia", PARAMETROS_PADRAO["dias_apagar_midia"]),
            "endereco_cameras": doc.get("endereco_cameras", PARAMETROS_PADRAO["endereco_cameras"]),
            "semelhanca_minima": doc.get("semelhanca_minima", PARAMETROS_PADRAO["semelhanca_minima"]),
            "dias_apagar_nao_identificado": doc.get("dias_apagar_nao_identificado", PARAMETROS_PADRAO["dias_apagar_nao_identificado"]),
            "usar_vencidos_central": doc.get("usar_vencidos_central", PARAMETROS_PADRAO["usar_vencidos_central"]),
            "pix_chave": doc.get("pix_chave", ""), "pix_nome": doc.get("pix_nome", ""), "pix_cidade": doc.get("pix_cidade", ""),
            "modelo_prevencao": doc.get("modelo_prevencao") or PARAMETROS_PADRAO["modelo_prevencao"]}


@router.get("")
async def obter(_: dict = Depends(pode)):
    return await ler_parametros()


@router.put("")
async def alterar(dados: ParametrosEdicao, usuario: dict = Depends(pode)):
    mud = dados.model_dump(exclude_none=True)
    if "percentual_custo" in mud and not (0 < mud["percentual_custo"] <= 100):
        raise HTTPException(422, "O percentual de custo deve ser maior que 0 e no máximo 100.")
    if "prazo_alerta_validade_dias" in mud and mud["prazo_alerta_validade_dias"] not in PRAZOS_VALIDOS:
        raise HTTPException(422, "O prazo de alerta de validade deve ser 30 ou 40 dias.")
    if "dias_alerta_importacao" in mud and not (1 <= mud["dias_alerta_importacao"] <= 60):
        raise HTTPException(422, "Os dias sem importar planilha devem ficar entre 1 e 60.")
    if "percentual_acrescimo_cobranca" in mud and not (0 <= mud["percentual_acrescimo_cobranca"] <= 100):
        raise HTTPException(422, "O acréscimo da cobrança deve ficar entre 0 e 100%.")
    if "dias_apagar_midia" in mud and not (1 <= mud["dias_apagar_midia"] <= 3650):
        raise HTTPException(422, "O prazo para apagar foto e vídeo deve ficar entre 1 e 3650 dias.")
    if "semelhanca_minima" in mud and not (50 <= mud["semelhanca_minima"] <= 99):
        raise HTTPException(422, "A semelhança mínima para sugerir deve ficar entre 50% e 99%.")
    if "dias_apagar_nao_identificado" in mud and not (7 <= mud["dias_apagar_nao_identificado"] <= 3650):
        raise HTTPException(422, "O prazo para quem nunca foi identificado deve ficar entre 7 e 3650 dias.")
    if "endereco_cameras" in mud:
        mud["endereco_cameras"] = mud["endereco_cameras"].strip()
        if mud["endereco_cameras"] and not mud["endereco_cameras"].lower().startswith(("http://", "https://")):
            raise HTTPException(422, "O endereço das câmeras deve começar com http:// ou https://.")
    for k in ("pix_chave", "pix_nome", "pix_cidade"):
        if k in mud:
            mud[k] = " ".join(mud[k].split())
    if len(mud.get("pix_chave", "")) > 77:
        raise HTTPException(422, "A chave Pix pode ter no máximo 77 caracteres.")
    if len(mud.get("pix_nome", "")) > NOME_MAX:
        raise HTTPException(422, f"O nome de quem recebe o Pix pode ter no máximo {NOME_MAX} letras.")
    if len(mud.get("pix_cidade", "")) > CIDADE_MAX:
        raise HTTPException(422, f"A cidade de quem recebe o Pix pode ter no máximo {CIDADE_MAX} letras.")
    if "modelo_prevencao" in mud and usuario.get("perfil_id") != PERFIL_ADMIN:
        raise HTTPException(403, "Só o administrador pode trocar o modelo da prevenção de perdas.")
    antes = await ler_parametros()
    if mud:
        await get_db().parametros.update_one({"_id": "geral"}, {"$set": mud}, upsert=True)
        await registrar("parametros_alterados", usuario, "parametros", "geral",
                        {"antes": {k: antes[k] for k in mud}, "depois": mud})
    return await ler_parametros()


@router.get("/custo-exemplo")
async def custo_exemplo(valor_venda: float, _: dict = Depends(pode)):
    p = await ler_parametros()
    return {"valor_venda": valor_venda, "percentual_custo": p["percentual_custo"],
            "custo": custo_pelo_percentual(valor_venda, p["percentual_custo"])}
