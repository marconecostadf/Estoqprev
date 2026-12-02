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


settings = Settings()
