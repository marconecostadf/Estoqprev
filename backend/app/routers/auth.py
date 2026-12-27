import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..modelo import modelo_prevencao
from .funcionarios import SENHA_MIN, email_livre, limpa_email, valida_nascimento
from ..security import confere_senha, cria_token, hash_senha, permissoes_do_perfil, usuario_atual

router = APIRouter(prefix="/auth", tags=["autenticação"])


class LoginEntrada(BaseModel):
    login: str
    senha: str


async def _dados_usuario(func: dict) -> dict:
    perfil = await get_db().perfis.find_one({"_id": func["perfil_id"]})
    return {
        "id": func["_id"],
        "nome": func["nome"],
        "login": func["login"],
        "email": func.get("email"),
        "perfil_id": func["perfil_id"],
        "perfil_nome": perfil["nome"] if perfil else func["perfil_id"],
        "permissoes": func.get("permissoes") or await permissoes_do_perfil(func["perfil_id"]),
        "modelo_prevencao": await modelo_prevencao(),
    }


@router.post("/login")
async def login(dados: LoginEntrada):
    """Entra pelo e-mail (ou pelo usuário antigo, para quem ainda não tem e-mail cadastrado)."""
    login_ = dados.login.strip().lower()
    func = await get_db().funcionarios.find_one({"$or": [{"email": login_}, {"login": login_}]})
    if not func or not confere_senha(dados.senha, func.get("senha_hash", "")):
        await registrar("login_falhou", None, "funcionario", func["_id"] if func else None, {"login": login_})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos.")
    if func.get("acesso") == "pendente":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sua conta está aguardando a aprovação do administrador.")
    if func.get("acesso") == "recusado":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "O acesso desta conta não foi aprovado. Procure o administrador.")
    if not func.get("ativo", True):
        await registrar("login_falhou", None, "funcionario", func["_id"], {"login": login_, "motivo": "inativo"})
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Funcionário inativo. Procure o administrador.")
    await registrar("login", func, "funcionario", func["_id"])
    return {"token": cria_token(func["_id"]), "usuario": await _dados_usuario(func)}


class NovaConta(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    email: str
    data_nascimento: date
    senha: str


@router.post("/criar-conta", status_code=201)
async def criar_conta(dados: NovaConta):
    """'Criar minha conta' na tela de login: a conta fica aguardando aprovação (o administrador escolhe o perfil)."""
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(422, "Informe o nome.")
    email = limpa_email(dados.email)
    if not email:
        raise HTTPException(422, "Informe o e-mail.")
    if len(dados.senha) < SENHA_MIN:
        raise HTTPException(422, "Informe a senha.")
    await email_livre(email)
    doc = marca_teste({
        "_id": str(uuid.uuid4()), "nome": nome, "email": email, "login": email,
        "data_nascimento": valida_nascimento(dados.data_nascimento), "senha_hash": hash_senha(dados.senha),
        "perfil_id": None, "ativo": False, "acesso": "pendente", "criado_em": datetime.now(timezone.utc),
    })
    await get_db().funcionarios.insert_one(doc)
    await registrar("conta_criada", None, "funcionario", doc["_id"], {"nome": nome, "email": email})
    return {"ok": True, "mensagem": "Conta criada. Aguarde a aprovação do administrador para entrar."}


def mascara_email(email: str) -> str:
    """'marcone.costa@gmail.com' -> 'ma***********@g****.com' (só dicas)."""
    usuario, dominio = email.split("@", 1)
    partes = dominio.split(".")
    nome_dom, resto = partes[0], ".".join(partes[1:])
    u = usuario[:2] + "*" * max(1, len(usuario) - 2)
    d = nome_dom[:1] + "*" * max(1, len(nome_dom) - 1)
    return f"{u}@{d}" + (f".{resto}" if resto else "")


class EsqueciEmail(BaseModel):
    email: str


class Redefinir(BaseModel):
    email: str
    confirmacao_email: str  # a pessoa digita o e-mail completo de novo, depois de ver o e-mail protegido
    data_nascimento: date
    nova_senha: str


TENTATIVAS_MAX = 5
JANELA = timedelta(minutes=15)


async def _conta_por_email(email_digitado: str) -> dict:
    email = limpa_email(email_digitado)
    f = await get_db().funcionarios.find_one({"email": email}) if email else None
    if not f:
        raise HTTPException(404, "Não encontramos uma conta com este e-mail.")
    return f


@router.post("/esqueci-senha")
async def esqueci_senha(dados: EsqueciEmail):
    """Passo 1: a pessoa informa o e-mail e vê o e-mail protegido (só com dicas) para conferir."""
    f = await _conta_por_email(dados.email)
    return {"email_protegido": mascara_email(f["email"]), "tem_data_nascimento": bool(f.get("data_nascimento"))}


@router.post("/redefinir-senha")
async def redefinir_senha(dados: Redefinir):
    """Passo 2: confirma a data de nascimento e cria uma senha nova (a senha antiga nunca é mostrada)."""
    db = get_db()
    f = await _conta_por_email(dados.email)
    agora = datetime.now(timezone.utc)
    erros = [t for t in f.get("tentativas_redefinir", []) if t > agora - JANELA]
    if len(erros) >= TENTATIVAS_MAX:
        raise HTTPException(429, "Muitas tentativas. Espere 15 minutos ou procure o administrador.")
    if (dados.confirmacao_email or "").strip().lower() != f["email"]:
        await db.funcionarios.update_one({"_id": f["_id"]}, {"$set": {"tentativas_redefinir": erros + [agora]}})
        await registrar("redefinir_senha_falhou", None, "funcionario", f["_id"], {"email": f["email"], "motivo": "e-mail"})
        raise HTTPException(422, "O e-mail digitado não confere.")
    if not f.get("data_nascimento"):
        raise HTTPException(422, "Esta conta não tem data de nascimento cadastrada. Peça ao administrador para trocar sua senha.")
    if f["data_nascimento"] != dados.data_nascimento.isoformat():
        await db.funcionarios.update_one({"_id": f["_id"]}, {"$set": {"tentativas_redefinir": erros + [agora]}})
        await registrar("redefinir_senha_falhou", None, "funcionario", f["_id"], {"email": f["email"]})
        raise HTTPException(422, "A data de nascimento não confere.")
    if len(dados.nova_senha) < SENHA_MIN:
        raise HTTPException(422, "Informe a nova senha.")
    await db.funcionarios.update_one({"_id": f["_id"]}, {"$set": {"senha_hash": hash_senha(dados.nova_senha),
                                                                  "tentativas_redefinir": []}})
    await registrar("senha_redefinida", f, "funcionario", f["_id"], {"email": f["email"]})
    return {"ok": True, "mensagem": "Senha nova criada. Entre com ela."}


@router.get("/eu")
async def eu(usuario: dict = Depends(usuario_atual)):
    return await _dados_usuario(usuario)


class TrocaSenha(BaseModel):
    senha_atual: str
    nova_senha: str


@router.post("/trocar-senha")
async def trocar_senha(dados: TrocaSenha, usuario: dict = Depends(usuario_atual)):
    """Qualquer funcionário logado pode trocar a própria senha, informando a atual."""
    if not confere_senha(dados.senha_atual, usuario.get("senha_hash", "")):
        raise HTTPException(422, "A senha atual está incorreta.")
    if len(dados.nova_senha) < SENHA_MIN:
        raise HTTPException(422, "Informe a nova senha.")
    await get_db().funcionarios.update_one({"_id": usuario["_id"]}, {"$set": {"senha_hash": hash_senha(dados.nova_senha)}})
    await registrar("senha_trocada", usuario, "funcionario", usuario["_id"])
    return {"ok": True}
