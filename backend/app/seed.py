"""Dados iniciais obrigatórios: perfis, parâmetros e administrador inicial.

Não são dados de teste: perfis e parâmetros são configuração do sistema.
"""
import uuid
from datetime import datetime, timezone

from .config import settings
from .db import get_db
from .permissoes import PERFIS_EXCLUIDOS, PERFIS_PADRAO
from .security import hash_senha

PARAMETROS_PADRAO = {
    "_id": "geral",
    "percentual_custo": 60.0,
    "prazo_alerta_validade_dias": 30,
    "dias_alerta_importacao": 2,
    "percentual_acrescimo_cobranca": 10.0,
    "dias_apagar_midia": 90,
    "endereco_cameras": "",
    "semelhanca_minima": 75,
    "dias_apagar_nao_identificado": 180,
    "usar_vencidos_central": True,  # 13/12/2026: vencido do central entra na lista de compra (marcado na separação)
    # 15/12/2026: recebedor do Pix copia e cola estático da cobrança em lote
    "pix_chave": "",
    "pix_nome": "",
    "pix_cidade": "",
    # 27/12/2026: "novo" ou "anterior" (ponto de restauração, ver modelo.py)
    "modelo_prevencao": "novo",
}


async def garantir_dados_iniciais() -> None:
    db = get_db()
    for perfil in PERFIS_PADRAO:
        await db.perfis.update_one({"_id": perfil["_id"]}, {"$setOnInsert": {**perfil, "is_test": False}}, upsert=True)
    await db.parametros.update_one({"_id": "geral"}, {"$setOnInsert": {**PARAMETROS_PADRAO, "is_test": False}}, upsert=True)
    # 04/12/2026: a tela Importar do TouchPay saiu; tira a permissão antiga dos perfis
    await db.perfis.update_many({"permissoes": "importacao"}, {"$pull": {"permissoes": "importacao"}})
    # 05/12/2026: a Conferência física saiu (o central usa o Levantamento de quebras)
    await db.perfis.update_many({"permissoes": "conferencia"}, {"$pull": {"permissoes": "conferencia"}})
    # 06/12/2026: os perfis Comprador e Operador do estoque central saíram. Quem estava neles passa para
    # Operador de mercadinho (o administrador pode trocar em Funcionários) e os dois perfis são apagados.
    await db.funcionarios.update_many({"perfil_id": {"$in": PERFIS_EXCLUIDOS}}, {"$set": {"perfil_id": "operador_mercadinho"}})
    await db.perfis.delete_many({"_id": {"$in": PERFIS_EXCLUIDOS}})

    if settings.admin_login and settings.admin_senha and await db.funcionarios.count_documents({}) == 0:
        await db.funcionarios.insert_one({
            "_id": str(uuid.uuid4()),
            "nome": settings.admin_nome,
            "login": settings.admin_login.strip().lower(),
            **({"email": settings.admin_login.strip().lower()} if "@" in settings.admin_login else {}),
            "acesso": "aprovado",
            "senha_hash": hash_senha(settings.admin_senha),
            "perfil_id": "administrador",
            "ativo": True,
            "criado_em": datetime.now(timezone.utc),
            "is_test": bool(settings.modo_teste),
        })
