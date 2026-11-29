"""Etapa 1.2 — Importação de planilhas com mapeamento de colunas.

Fluxo (o arquivo é reenviado em cada passo, nada fica pela metade no banco):
  1. POST /importacao/colunas   -> nomes das colunas + amostra + mapeamento salvo
  2. POST /importacao/previa    -> valida e mostra o resumo (X atualizados, Y novos, Z inativados), sem gravar
  3. POST /importacao/confirmar -> grava, salva o mapeamento e registra data/hora da importação
"""
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..planilhas import ErroPlanilha, cabecalho, codigo, data, ler_linhas, numero, texto, vazio
from ..security import exige
from ..util import saida

router = APIRouter(prefix="/importacao", tags=["importação"])
pode = exige("importacao")

TAMANHO_MAX = 15 * 1024 * 1024
MAX_ERROS = 100

# Campos de cada tipo de planilha: (chave, rótulo, tipo, obrigatório)
CAMPOS = {
    "produtos": [
        ("codigo", "Código", "codigo", True),
        ("nome", "Nome", "texto", True),
        ("codigo_barras", "Código de barras", "codigo", False),
        ("preco_venda", "Preço de venda", "preco", True),
        ("preco_compra", "Preço de compra", "preco", False),
    ],
    "mercadinho": [
        ("codigo", "Código", "codigo", True),
        ("nome", "Nome", "texto", True),
        ("codigo_barras", "Código de barras", "codigo", False),
        ("preco_compra", "Preço de compra", "preco", False),
        ("preco_venda", "Preço de venda", "preco", True),
        ("estoque_local", "Estoque local", "quantidade", True),  # negativo vira 0
        ("estoque_minimo", "Estoque mínimo", "quantidade_positiva", True),
        ("validade", "Data de validade", "data", False),
    ],
}
NOMES_TIPO = {"produtos": "Cadastro de produtos", "mercadinho": "Lista do mercadinho"}


def _tipo_valido(tipo: str) -> str:
    if tipo not in CAMPOS:
        raise HTTPException(422, "Tipo de planilha inválido.")
    return tipo


async def _ler_arquivo(arquivo: UploadFile) -> list[list]:
    conteudo = await arquivo.read()
    if not conteudo:
        raise HTTPException(422, "O arquivo está vazio.")
    if len(conteudo) > TAMANHO_MAX:
        raise HTTPException(422, "Arquivo muito grande (máximo 15 MB).")
    try:
        return ler_linhas(conteudo, arquivo.filename or "")
    except ErroPlanilha as e:
        raise HTTPException(422, str(e))


def _converte(valor, tipo: str):
    if tipo == "texto":
        return texto(valor)
    if tipo == "codigo":
        return codigo(valor)
    if tipo == "data":
        return data(valor).isoformat()
    n = numero(valor)
    if tipo in ("preco", "quantidade_positiva") and n < 0:
        raise ValueError
    if tipo == "quantidade" and n < 0:
        return 0.0  # regra: estoque negativo vindo do Excel é considerado zerado
    return n


def interpretar(linhas: list[list], tipo: str, mapeamento: dict, linha_cabecalho: int) -> tuple[list[dict], list[str]]:
    """Aplica o mapeamento e valida. Devolve (registros, erros). Colunas não mapeadas são ignoradas."""
    erros: list[str] = []
    try:
        colunas = cabecalho(linhas, linha_cabecalho)
    except ErroPlanilha as e:
        return [], [str(e)]

    indices: dict[str, int] = {}
    for chave, rotulo, _, obrig in CAMPOS[tipo]:
        col = mapeamento.get(chave)
        if not col:
            if obrig:
                erros.append(f'O campo "{rotulo}" é obrigatório: escolha a coluna correspondente.')
            continue
        if col not in colunas:
            erros.append(f'Coluna faltando: "{col}" (usada para "{rotulo}") não existe neste arquivo.')
            continue
        indices[chave] = colunas.index(col)
    if erros:
        return [], erros

    tipos = {c[0]: c[2] for c in CAMPOS[tipo]}
    rotulos = {c[0]: c[1] for c in CAMPOS[tipo]}
    obrigatorios = {c[0] for c in CAMPOS[tipo] if c[3]}
    registros: list[dict] = []
    vistos: dict[str, int] = {}
    for n, linha in enumerate(linhas[linha_cabecalho:], start=linha_cabecalho + 1):
        if all(vazio(v) for v in linha):
            continue
        reg: dict = {"_linha": n}
        for chave, idx in indices.items():
            valor = linha[idx] if idx < len(linha) else None
            col = colunas[idx]
            if vazio(valor):
                if chave in obrigatorios:
                    erros.append(f'Linha {n}: "{col}" ({rotulos[chave]}) está vazio.')
                reg[chave] = None
                continue
            try:
                reg[chave] = _converte(valor, tipos[chave])
            except (ValueError, TypeError):
                erros.append(f'Linha {n}: valor inválido em "{col}" ({rotulos[chave]}): "{valor}".')
        cod = reg.get("codigo")
        if cod:
            if cod in vistos:
                erros.append(f"Linha {n}: código {cod} repetido (já aparece na linha {vistos[cod]}).")
            vistos[cod] = n
        registros.append(reg)
        if len(erros) >= MAX_ERROS:
            erros.append(f"Mais de {MAX_ERROS} erros: corrija estes e envie de novo.")
            break
    if not registros and not erros:
        erros.append("A planilha não tem nenhuma linha de produto abaixo do cabeçalho.")
    return registros, erros


async def _calcular(tipo: str, registros: list[dict], mercadinho_id: str | None) -> dict:
    """Separa o que será atualizado, adicionado e inativado. Não grava nada."""
    db = get_db()
    codigos = [r["codigo"] for r in registros]
    if tipo == "produtos":
        existentes = {p["codigo"] async for p in db.produtos.find({"codigo": {"$in": codigos}}, {"codigo": 1})}
        return {
            "atualizados": [r for r in registros if r["codigo"] in existentes],
            "novos": [r for r in registros if r["codigo"] not in existentes],
            "inativados": [], "reativados": [], "novos_no_cadastro": [],
        }
    base = {e["produto_codigo"]: e async for e in db.estoque_mercadinho.find({"mercadinho_id": mercadinho_id})}
    no_cadastro = {p["codigo"] async for p in db.produtos.find({"codigo": {"$in": codigos}}, {"codigo": 1})}
    no_excel = set(codigos)
    atualizados = [r for r in registros if r["codigo"] in base]
    return {
        "atualizados": atualizados,
        "reativados": [r for r in atualizados if not base[r["codigo"]].get("ativo", True)],
        "novos": [r for r in registros if r["codigo"] not in base],
        "novos_no_cadastro": [r for r in registros if r["codigo"] not in no_cadastro],
        "inativados": [e for c, e in base.items() if c not in no_excel and e.get("ativo", True)],
    }


def _resumo(calc: dict) -> dict:
    return {k: len(v) for k, v in calc.items()}


def _amostra(itens: list[dict], limite: int = 20) -> list[dict]:
    return [{"codigo": i.get("codigo") or i.get("produto_codigo"), "nome": i.get("nome")} for i in itens[:limite]]


async def _preparar(arquivo, tipo, mercadinho_id, mapeamento, linha_cabecalho):
    _tipo_valido(tipo)
    try:
        mapa = json.loads(mapeamento)
        assert isinstance(mapa, dict)
    except Exception:
        raise HTTPException(422, "Mapeamento de colunas inválido.")
    merc = None
    if tipo == "mercadinho":
        merc = await get_db().mercadinhos.find_one({"_id": mercadinho_id}) if mercadinho_id else None
        if not merc:
            raise HTTPException(422, "Escolha o mercadinho desta planilha.")
    linhas = await _ler_arquivo(arquivo)
    registros, erros = interpretar(linhas, tipo, mapa, linha_cabecalho)
    return mapa, merc, registros, erros


@router.get("/campos")
async def campos(_: dict = Depends(pode)):
    return {t: [{"chave": c, "nome": r, "obrigatorio": o} for c, r, _, o in lst] for t, lst in CAMPOS.items()}


@router.post("/colunas")
async def colunas(arquivo: UploadFile = File(...), tipo: str = Form(...), linha_cabecalho: int | None = Form(None),
                  _: dict = Depends(pode)):
    _tipo_valido(tipo)
    salvo = await get_db().mapeamentos.find_one({"_id": tipo}) or {}
    linha = linha_cabecalho or salvo.get("linha_cabecalho", 1)
    linhas = await _ler_arquivo(arquivo)
    try:
        nomes = cabecalho(linhas, linha)
    except ErroPlanilha as e:
        raise HTTPException(422, str(e))
    amostra = [[texto(v) if not hasattr(v, "isoformat") else v.isoformat()[:10] for v in l]
               for l in linhas[linha:linha + 3]]
    return {"colunas": nomes, "amostra": amostra, "linha_cabecalho": linha,
            "mapeamento_salvo": salvo.get("campos", {}), "total_linhas": max(0, len(linhas) - linha)}


@router.post("/previa")
async def previa(arquivo: UploadFile = File(...), tipo: str = Form(...), mapeamento: str = Form(...),
                 linha_cabecalho: int = Form(1), mercadinho_id: str | None = Form(None), _: dict = Depends(pode)):
    _, _, registros, erros = await _preparar(arquivo, tipo, mercadinho_id, mapeamento, linha_cabecalho)
    if erros:
        return {"ok": False, "erros": erros}
    calc = await _calcular(tipo, registros, mercadinho_id)
    return {"ok": True, "erros": [], "total": len(registros), "resumo": _resumo(calc),
            "exemplos": {k: _amostra(v) for k, v in calc.items()}}


@router.post("/confirmar")
async def confirmar(arquivo: UploadFile = File(...), tipo: str = Form(...), mapeamento: str = Form(...),
                    linha_cabecalho: int = Form(1), mercadinho_id: str | None = Form(None),
                    usuario: dict = Depends(pode)):
    mapa, merc, registros, erros = await _preparar(arquivo, tipo, mercadinho_id, mapeamento, linha_cabecalho)
    if erros:
        raise HTTPException(422, {"mensagem": "A planilha tem erros. Nada foi importado.", "erros": erros})
    db = get_db()
    agora = datetime.now(timezone.utc)
    calc = await _calcular(tipo, registros, mercadinho_id)
    imp_id = str(uuid.uuid4())

    if tipo == "produtos":
        for r in calc["novos"]:
            await db.produtos.insert_one(marca_teste({
                "_id": str(uuid.uuid4()), "codigo": r["codigo"], "nome": r["nome"],
                "codigo_barras": r.get("codigo_barras"), "preco_venda": r.get("preco_venda"),
                "preco_compra": r.get("preco_compra"), "criado_em": agora, "atualizado_em": agora,
            }))
        for r in calc["atualizados"]:
            mud = {k: r.get(k) for k in ("nome", "codigo_barras", "preco_venda", "preco_compra") if k in r}
            await db.produtos.update_one({"codigo": r["codigo"]}, {"$set": {**mud, "atualizado_em": agora}})
    else:
        for r in calc["novos_no_cadastro"]:
            await db.produtos.insert_one(marca_teste({
                "_id": str(uuid.uuid4()), "codigo": r["codigo"], "nome": r["nome"],
                "codigo_barras": r.get("codigo_barras"), "preco_venda": r.get("preco_venda"),
                "preco_compra": r.get("preco_compra"), "criado_em": agora, "atualizado_em": agora,
                "origem": f"lista do mercadinho {merc['nome']}",
            }))
        for r in registros:
            dados = {k: r.get(k) for k in ("nome", "codigo_barras", "preco_compra", "preco_venda",
                                            "estoque_local", "estoque_minimo", "validade")}
            await db.estoque_mercadinho.update_one(
                {"mercadinho_id": mercadinho_id, "produto_codigo": r["codigo"]},
                {"$set": {**dados, "ativo": True, "atualizado_em": agora, "importacao_id": imp_id},
                 "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "criado_em": agora})},
                upsert=True,
            )
        inativos = [e["_id"] for e in calc["inativados"]]
        if inativos:
            await db.estoque_mercadinho.update_many(
                {"_id": {"$in": inativos}}, {"$set": {"ativo": False, "inativado_em": agora, "importacao_id": imp_id}})
        await db.mercadinhos.update_one({"_id": mercadinho_id}, {"$set": {"ultima_importacao_em": agora}})

    await db.mapeamentos.update_one(
        {"_id": tipo}, {"$set": {"campos": mapa, "linha_cabecalho": linha_cabecalho, "atualizado_em": agora,
                                 "is_test": False}}, upsert=True)
    resumo = _resumo(calc)
    await db.importacoes.insert_one(marca_teste({
        "_id": imp_id, "tipo": tipo, "mercadinho_id": mercadinho_id, "mercadinho_nome": merc["nome"] if merc else None,
        "arquivo": arquivo.filename, "data": agora, "total_linhas": len(registros), "resumo": resumo,
        "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"],
    }))
    await registrar("importacao_confirmada", usuario, "importacao", imp_id,
                    {"tipo": tipo, "mercadinho": merc["nome"] if merc else None, "arquivo": arquivo.filename, **resumo})
    return {"id": imp_id, "resumo": resumo, "data": agora}


@router.get("/historico")
async def historico(mercadinho_id: str | None = None, limite: int = Query(50, ge=1, le=200), _: dict = Depends(pode)):
    filtro = {"mercadinho_id": mercadinho_id} if mercadinho_id else {}
    cur = get_db().importacoes.find(filtro).sort("data", -1).limit(limite)
    return [saida(i) async for i in cur]


@router.get("/mercadinhos")
async def mercadinhos_para_importar(_: dict = Depends(pode)):
    """Lista enxuta para a tela de importação (quem importa não precisa da tela de cadastro)."""
    cur = get_db().mercadinhos.find({"ativo": True}, {"nome": 1, "ultima_importacao_em": 1}).sort("nome", 1)
    return [saida(m) async for m in cur]
