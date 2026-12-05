import os
from dotenv import load_dotenv

load_dotenv()


def _bool(v: str | None) -> bool:
    return str(v or "").strip().lower() in {"1", "true", "sim", "yes"}


class Settings:
    def __init__(self) -> None:
        self.mongo_url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
        self.db_name = os.getenv("DB_NAME", "estoqprev")
        self.jwt_secret = os.getenv("JWT_SECRET", "")
        self.jwt_expira_horas = int(os.getenv("JWT_EXPIRA_HORAS", "12"))
        self.cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
        self.admin_login = os.getenv("ADMIN_LOGIN", "")
        self.admin_senha = os.getenv("ADMIN_SENHA", "")
        self.admin_nome = os.getenv("ADMIN_NOME", "Administrador")
        self.modo_teste = _bool(os.getenv("MODO_TESTE"))
        self.fuso = os.getenv("FUSO_HORARIO", "America/Sao_Paulo")
        # Asaas (Etapa 4.2): sandbox nos testes; troque a URL para https://api.asaas.com/v3 em produção
        self.asaas_api_key = os.getenv("ASAAS_API_KEY", "")
        self.asaas_url = os.getenv("ASAAS_URL", "https://sandbox.asaas.com/api/v3")
        self.asaas_webhook_token = os.getenv("ASAAS_WEBHOOK_TOKEN", "")
        # Notificações push (05/12/2026): gere com `python -m scripts.gerar_chaves_push`
        self.vapid_publica = os.getenv("VAPID_CHAVE_PUBLICA", "")
        self.vapid_privada = os.getenv("VAPID_CHAVE_PRIVADA", "")
        self.vapid_contato = os.getenv("VAPID_CONTATO", "mailto:avisos@estoqprev.app")


settings = Settings()
