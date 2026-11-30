"""Cliente da Asaas (Etapa 4.2): link de pagamento em que a pessoa escolhe Pix, débito ou crédito.

Os testes automáticos trocam `criar_link` e `cancelar_link` por simulações (este ambiente não alcança a Asaas).
"""
import httpx
from fastapi import HTTPException

from .config import settings


def _headers() -> dict:
    if not settings.asaas_api_key:
        raise HTTPException(503, "A cobrança pela Asaas ainda não está configurada: coloque ASAAS_API_KEY no .env.")
    return {"access_token": settings.asaas_api_key, "Content-Type": "application/json", "User-Agent": "EstoqPrev"}


async def criar_link(valor: float, nome: str, descricao: str, referencia: str, dias: int = 7) -> dict:
    """Cria um link de pagamento de valor fixo. Devolve {"id", "url"}."""
    corpo = {"name": nome[:255], "description": descricao[:500], "value": round(valor, 2), "billingType": "UNDEFINED",
             "chargeType": "DETACHED", "dueDateLimitDays": dias, "maxInstallmentCount": 1,
             "notificationEnabled": False, "externalReference": referencia}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{settings.asaas_url}/paymentLinks", json=corpo, headers=_headers())
    except httpx.HTTPError:
        raise HTTPException(502, "Não foi possível falar com a Asaas agora. Tente de novo em instantes.")
    if r.status_code >= 400:
        try:
            msg = "; ".join(e.get("description", "") for e in r.json().get("errors", []))
        except Exception:
            msg = r.text[:200]
        raise HTTPException(502, f"A Asaas recusou o link: {msg or r.status_code}")
    d = r.json()
    return {"id": d["id"], "url": d["url"]}


async def cancelar_link(link_id: str) -> None:
    """Desativa um link antigo (quando um novo é gerado). Falha aqui não impede o novo link."""
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            await c.delete(f"{settings.asaas_url}/paymentLinks/{link_id}", headers=_headers())
    except Exception:
        pass
