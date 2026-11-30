"""Importação dos 3 arquivos do TouchPay (colunas fixas: o TouchPay exporta sempre o mesmo layout).

1. Picklist (Estoque > Picklist): o que cada mercadinho precisa (a "Quantidade" já é desejada − atual).
   O ponto de venda vem no arquivo e é ligado ao mercadinho pelo código do TouchPay.
2. Tabela de preços (Vendas > Tabela de preço): preço de venda de cada produto. Cada mercadinho tem a sua,
   e o arquivo não diz de qual ponto é: o mercadinho é escolhido na importação.
3. Produtos a vencer (Estoque > Relatórios operacionais > Produtos a vencer): quantidade e validade por ponto.

Fluxo: POST /previa valida e mostra o resumo sem gravar; POST /confirmar grava (o arquivo é reenviado).
Cada arquivo substitui a base daquele mercadinho (o que não veio no arquivo deixa de valer).
"""
import json
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from ..auditoria import registrar
from ..db import get_db, marca_teste
from ..planilhas import ErroPlanilha, codigo, data, ler_abas, normal, numero, texto, vazio
from ..security import exige
from ..util import saida
from .central import hoje, situacao_validade
from .parametros import ler_parametros

router = APIRouter(prefix="/importacao", tags=["importação"])
pode = exige("importacao")

TAMANHO_MAX = 15 * 1024 * 1024
MAX_ERROS = 100

# campo: (nome da coluna no TouchPay, tipo, obrigatório)
LAYOUTS = {
    "picklist": {
        "nome": "Picklist", "onde": "TouchPay › Estoque › Picklist",
        "colunas": {
            "touchpay_id": ("ID produto", "codigo", False),
            "codigo": ("Código Produto", "codigo", True),
            "codigo_barras": ("Cód. barras produto", "codigo", False),
            "nome": ("Descrição Produto", "texto", True),
            "categoria": ("Categoria", "texto", False),
            "quantidade": ("Quantidade", "quantidade", True),
            "estoque_atual": ("Qtd. Atual", "quantidade", False),
            "estoque_desejado": ("Qtd. desejada", "quantidade", False),
            "minimo_critico": ("Mínimo crítico", "quantidade", False),
        },
    },
    "precos": {
        "nome": "Tabela de preços", "onde": "TouchPay › Vendas › Tabela de preço",
        "colunas": {
            "codigo": ("Código do Produto", "codigo", True),
            "nome": ("Descrição", "texto", True),
            "codigo_barras": ("Código de barras", "codigo", False),
            "categoria": ("Categoria", "texto", False),
            "preco_venda": ("Preço", "preco", True),
            "estoque_desejado": ("Quantidade Desejada", "quantidade", False),
            "minimo_critico": ("Mínimo Crítico", "quantidade", False),
        },
    },
    "validades": {
        "nome": "Produtos a vencer", "onde": "TouchPay › Estoque › Relatórios operacionais › Produtos a vencer",
        "colunas": {
            "ponto": ("Estoque", "texto", True),
            "touchpay_id": ("ID produto", "codigo", False),
            "codigo": ("Código Produto", "codigo", True),
            "nome": ("Descrição Produto", "texto", False),
            "categoria": ("Categoria", "texto", False),
            "quantidade": ("Qtd. Atual", "quantidade", True),
            "validade": ("Data de Validade", "data", True),
        },
    },
}


def _layout(tipo: str) -> dict:
    if tipo not in LAYOUTS:
        raise HTTPException(422, "Tipo de arquivo inválido.")
    return LAYOUTS[tipo]


def ponto_de_venda(valor) -> dict | None:
    """'144480 - MERIDIAN VALPARAISO 26069' -> {'codigo': '144480', 'nome': 'MERIDIAN VALPARAISO 26069'}."""
    t = texto(valor)
    if not t:
        return None
    m = re.match(r"^\s*(\d+)\s*-\s*(.+)$", t)
    return {"codigo": m.group(1), "nome": m.group(2).strip()} if m else {"codigo": t, "nome": t}


def _achar_cabecalho(linhas: list[list], colunas: dict) -> tuple[int, dict[str, int]] | None:
    """Procura nas primeiras linhas a que tem todas as colunas obrigatórias. Devolve (índice, {campo: coluna})."""
    for i, linha in enumerate(linhas[:20]):
        nomes = [normal(v) for v in linha]
        if all(normal(col) in nomes for col, _, obrig in colunas.values() if obrig):
            return i, {campo: nomes.index(normal(col)) for campo, (col, _, _) in colunas.items() if normal(col) in nomes}
    return None


def _converte(valor, tipo: str):
    if tipo == "texto":
        return texto(valor)
    if tipo == "codigo":
        return codigo(valor)
    if tipo == "data":
        return data(valor).isoformat()
    n = numero(valor)
    if tipo == "preco" and n < 0:
        raise ValueError
    if tipo == "quantidade":
        return max(0, int(round(n)))  # estoque negativo conta como zero
    return n


def _linhas_de(linhas: list[list], inicio: int, indices: dict, colunas: dict, aba: str, erros: list) -> list[dict]:
    registros = []
    for n, linha in enumerate(linhas[inicio + 1:], start=inicio + 2):
        if all(vazio(v) for v in linha):
            continue
        reg = {"_linha": n, "_aba": aba}
        for campo, idx in indices.items():
            col, tipo, obrig = colunas[campo]
            valor = linha[idx] if idx < len(linha) else None
            if vazio(valor):
                if obrig:
                    erros.append(f'{aba}, linha {n}: a coluna "{col}" está vazia.')
                reg[campo] = None
                continue
            try:
                reg[campo] = _converte(valor, tipo)
            except (ValueError, TypeError):
                erros.append(f'{aba}, linha {n}: valor inválido em "{col}": "{valor}".')
        registros.append(reg)
        if len(erros) >= MAX_ERROS:
            break
    return registros


def _faltando(linhas: list[list], colunas: dict) -> list[str]:
    obrig = [c for c, _, o in colunas.values() if o]
    melhor: list = []
    for l in linhas[:20]:
        nomes = [normal(v) for v in l]
        if sum(normal(c) in nomes for c in obrig) > sum(normal(c) in melhor for c in obrig):
            melhor = nomes
    return [c for c in obrig if normal(c) not in melhor]


def interpretar(tipo: str, abas: list[tuple[str, list[list]]]) -> tuple[list[dict], list[str]]:
    """Lê o arquivo do TouchPay. Devolve (grupos, erros); cada grupo = {ponto, registros, data_arquivo}."""
    lay = _layout(tipo)
    colunas, erros = lay["colunas"], []
    grupos: list[dict] = []
    for nome_aba, linhas in abas:
        achado = _achar_cabecalho(linhas, colunas)
        if not achado:
            continue
        inicio, indices = achado
        ponto, data_arquivo = None, None
        for i, linha in enumerate(linhas[:inicio]):  # bloco "Ponto de venda | ... | Data atualização" acima da tabela
            nomes = [normal(v) for v in linha]
            if "ponto de venda" in nomes and i + 1 < len(linhas):
                abaixo = linhas[i + 1]
                ponto = ponto_de_venda(abaixo[nomes.index("ponto de venda")])
                for chave in ("data atualizacao", "data criacao"):
                    if chave in nomes and isinstance(abaixo[nomes.index(chave)], datetime):
                        data_arquivo = abaixo[nomes.index(chave)].replace(tzinfo=timezone.utc)
                        break
        grupos.append({"aba": nome_aba, "ponto": ponto, "data_arquivo": data_arquivo,
                       "registros": _linhas_de(linhas, inicio, indices, colunas, nome_aba, erros)})
    if not grupos:
        faltam = _faltando(abas[0][1] if abas else [], colunas)
        return [], [f'Este arquivo não parece ser "{lay["nome"]}" do TouchPay ({lay["onde"]}). '
                    f'Colunas que faltam: {", ".join(faltam)}.']
    if tipo == "picklist":
        # A aba "Consolidado" soma os pick lists: só é usada quando não há aba com ponto de venda.
        com_ponto = [g for g in grupos if g["ponto"]]
        grupos = com_ponto or grupos[:1]
    if tipo == "validades":
        por_ponto: dict[str, dict] = {}
        for g in grupos:
            for r in g["registros"]:
                p = ponto_de_venda(r.get("ponto")) or {"codigo": "?", "nome": "?"}
                por_ponto.setdefault(p["codigo"], {"aba": g["aba"], "ponto": p, "data_arquivo": None, "registros": []})["registros"].append(r)
        grupos = list(por_ponto.values())
    if tipo != "validades":  # picklist e preços: um produto por linha em cada ponto
        for g in grupos:
            vistos: dict[str, int] = {}
            for r in g["registros"]:
                c = r.get("codigo")
                if c in vistos:
                    erros.append(f'{r["_aba"]}, linha {r["_linha"]}: produto {c} repetido (já está na linha {vistos[c]}).')
                elif c:
                    vistos[c] = r["_linha"]
    if not any(g["registros"] for g in grupos) and not erros:
        erros.append("O arquivo não tem nenhum produto abaixo do cabeçalho.")
    return grupos, erros[:MAX_ERROS + 1]


async def _ler(arquivo: UploadFile) -> list:
    conteudo = await arquivo.read()
    if not conteudo:
        raise HTTPException(422, "O arquivo está vazio.")
    if len(conteudo) > TAMANHO_MAX:
        raise HTTPException(422, "Arquivo muito grande (máximo 15 MB).")
    try:
        return ler_abas(conteudo, arquivo.filename or "")
    except ErroPlanilha as e:
        raise HTTPException(422, str(e))


async def _resolver(tipo: str, grupos: list[dict], mercadinho_id: str | None, vinculos: dict) -> list[str]:
    """Liga cada grupo a um mercadinho. Devolve erros (pontos sem mercadinho)."""
    db = get_db()
    erros = []
    por_codigo = {m["codigo_touchpay"]: m async for m in db.mercadinhos.find({"codigo_touchpay": {"$nin": [None, ""]}})}
    for g in grupos:
        merc = None
        p = g["ponto"]
        if tipo == "precos" or not p:
            merc = await db.mercadinhos.find_one({"_id": mercadinho_id}) if mercadinho_id else None
            if not merc:
                erros.append("Escolha de qual mercadinho é este arquivo.")
        else:
            merc = por_codigo.get(p["codigo"])
            if not merc and vinculos.get(p["codigo"]):
                merc = await db.mercadinhos.find_one({"_id": vinculos[p["codigo"]]})
                if merc and merc.get("codigo_touchpay") and merc["codigo_touchpay"] != p["codigo"]:
                    erros.append(f'{merc["nome"]} já está ligado ao ponto {merc["codigo_touchpay"]} do TouchPay.')
                    merc = None
                elif merc:
                    g["vincular"] = True
            if not merc and not erros:
                erros.append(f'O ponto de venda {p["codigo"]} - {p["nome"]} do TouchPay não está ligado a nenhum mercadinho. '
                             f'Escolha o mercadinho dele.')
        g["mercadinho"] = merc
    return erros


async def _resumo(tipo: str, g: dict) -> dict:
    db = get_db()
    regs, merc = g["registros"], g["mercadinho"]
    codigos = [r["codigo"] for r in regs if r.get("codigo")]
    no_cadastro = {p["codigo"] async for p in db.produtos.find({"codigo": {"$in": codigos}}, {"codigo": 1})}
    r = {"produtos": len(set(codigos)), "novos_no_cadastro": len(set(codigos) - no_cadastro)}
    if tipo == "picklist":
        r["unidades"] = sum(x.get("quantidade") or 0 for x in regs)
        r["com_necessidade"] = sum(1 for x in regs if (x.get("quantidade") or 0) > 0)
        if merc:
            r["sairam"] = await db.estoque_mercadinho.count_documents(
                {"mercadinho_id": merc["_id"], "ativo": True, "produto_codigo": {"$nin": codigos}})
    elif tipo == "precos":
        r["preco_medio"] = round(sum(x["preco_venda"] or 0 for x in regs) / len(regs), 2) if regs else 0
    else:
        prazo = (await ler_parametros())["prazo_alerta_validade_dias"]
        sits = [situacao_validade(x.get("validade"), prazo)[0] for x in regs]
        r.update({"linhas": len(regs), "vencidos": sits.count("vencido"), "vencendo": sits.count("alerta")})
    return r


async def _preparar(tipo, arquivo, mercadinho_id, vinculos):
    _layout(tipo)
    try:
        mapa = json.loads(vinculos or "{}")
        assert isinstance(mapa, dict)
    except Exception:
        raise HTTPException(422, "Ligação de ponto de venda inválida.")
    grupos, erros = interpretar(tipo, await _ler(arquivo))
    if erros:
        return grupos, erros
    return grupos, await _resolver(tipo, grupos, mercadinho_id, mapa)


def _pontos(grupos: list[dict]) -> list[dict]:
    return [{"codigo": g["ponto"]["codigo"] if g["ponto"] else None, "nome": g["ponto"]["nome"] if g["ponto"] else None,
             "mercadinho_id": g.get("mercadinho", {}) and g["mercadinho"]["_id"] if g.get("mercadinho") else None,
             "mercadinho_nome": g["mercadinho"]["nome"] if g.get("mercadinho") else None,
             "produtos": len(g["registros"])} for g in grupos]


@router.get("/tipos")
async def tipos(_: dict = Depends(pode)):
    return {t: {"nome": l["nome"], "onde": l["onde"], "colunas": [c for c, _, _ in l["colunas"].values()]}
            for t, l in LAYOUTS.items()}


@router.post("/previa")
async def previa(arquivo: UploadFile = File(...), tipo: str = Form(...), mercadinho_id: str | None = Form(None),
                 vinculos: str | None = Form(None), _: dict = Depends(pode)):
    grupos, erros = await _preparar(tipo, arquivo, mercadinho_id, vinculos)
    pontos = _pontos(grupos)
    if erros:
        return {"ok": False, "erros": erros, "pontos": pontos}
    for p, g in zip(pontos, grupos):
        p["resumo"] = await _resumo(tipo, g)
    return {"ok": True, "erros": [], "pontos": pontos}


async def _cadastro_geral(regs: list[dict], agora, origem: str) -> None:
    """Produto novo entra no cadastro geral (sem preço: o preço é de cada mercadinho)."""
    db = get_db()
    for r in regs:
        mud = {k: r[k] for k in ("codigo_barras", "categoria", "touchpay_id") if r.get(k)}
        if r.get("nome"):
            mud["nome"] = r["nome"]
        await db.produtos.update_one({"codigo": r["codigo"]}, {
            "$set": {**mud, "atualizado_em": agora},
            "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "criado_em": agora, "origem": origem})}, upsert=True)


async def _gravar(tipo: str, g: dict, agora, imp_id: str) -> None:
    db = get_db()
    merc, regs = g["mercadinho"], g["registros"]
    mid = merc["_id"]
    await _cadastro_geral([r for r in regs if r.get("nome")], agora, f"TouchPay ({LAYOUTS[tipo]['nome']})")
    if g.get("vincular"):
        await db.mercadinhos.update_one({"_id": mid}, {"$set": {"codigo_touchpay": g["ponto"]["codigo"],
                                                                "nome_touchpay": g["ponto"]["nome"]}})
    if tipo == "picklist":
        codigos = []
        for r in regs:
            codigos.append(r["codigo"])
            dados = {"nome": r.get("nome"), "codigo_barras": r.get("codigo_barras") or r["codigo"],
                     "categoria": r.get("categoria"), "touchpay_id": r.get("touchpay_id"),
                     "quantidade_pedida": r.get("quantidade") or 0, "estoque_local": r.get("estoque_atual"),
                     "estoque_desejado": r.get("estoque_desejado"), "minimo_critico": r.get("minimo_critico")}
            await db.estoque_mercadinho.update_one(
                {"mercadinho_id": mid, "produto_codigo": r["codigo"]},
                {"$set": {**dados, "ativo": True, "atualizado_em": agora, "importacao_id": imp_id},
                 "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "criado_em": agora})}, upsert=True)
        await db.estoque_mercadinho.update_many(
            {"mercadinho_id": mid, "ativo": True, "produto_codigo": {"$nin": codigos}},
            {"$set": {"ativo": False, "quantidade_pedida": 0, "inativado_em": agora, "importacao_id": imp_id}})
        await db.mercadinhos.update_one({"_id": mid}, {"$set": {
            "ultima_importacao_em": agora, "data_picklist": g.get("data_arquivo") or agora}})
    elif tipo == "precos":
        await db.precos_mercadinho.delete_many({"mercadinho_id": mid})
        await db.precos_mercadinho.insert_many([marca_teste({
            "_id": str(uuid.uuid4()), "mercadinho_id": mid, "produto_codigo": r["codigo"], "nome": r.get("nome"),
            "codigo_barras": r.get("codigo_barras") or r["codigo"], "categoria": r.get("categoria"),
            "preco_venda": r["preco_venda"], "estoque_desejado": r.get("estoque_desejado"),
            "minimo_critico": r.get("minimo_critico"), "atualizado_em": agora, "importacao_id": imp_id}) for r in regs])
        await db.mercadinhos.update_one({"_id": mid}, {"$set": {"ultima_tabela_precos_em": agora}})
    else:
        await db.validades_mercadinho.delete_many({"mercadinho_id": mid})
        await db.validades_mercadinho.insert_many([marca_teste({
            "_id": str(uuid.uuid4()), "mercadinho_id": mid, "produto_codigo": r["codigo"], "nome": r.get("nome"),
            "categoria": r.get("categoria"), "quantidade": r.get("quantidade") or 0, "validade": r["validade"],
            "atualizado_em": agora, "importacao_id": imp_id}) for r in regs])
        await db.mercadinhos.update_one({"_id": mid}, {"$set": {"ultima_validades_em": agora}})


@router.post("/confirmar")
async def confirmar(arquivo: UploadFile = File(...), tipo: str = Form(...), mercadinho_id: str | None = Form(None),
                    vinculos: str | None = Form(None), usuario: dict = Depends(pode)):
    grupos, erros = await _preparar(tipo, arquivo, mercadinho_id, vinculos)
    if erros:
        raise HTTPException(422, {"mensagem": "O arquivo tem erros. Nada foi importado.", "erros": erros})
    db = get_db()
    agora = datetime.now(timezone.utc)
    pontos = _pontos(grupos)
    for p, g in zip(pontos, grupos):
        p["resumo"] = await _resumo(tipo, g)
        imp_id = str(uuid.uuid4())
        await _gravar(tipo, g, agora, imp_id)
        await db.importacoes.insert_one(marca_teste({
            "_id": imp_id, "tipo": tipo, "mercadinho_id": g["mercadinho"]["_id"], "mercadinho_nome": g["mercadinho"]["nome"],
            "ponto_touchpay": g["ponto"], "arquivo": arquivo.filename, "data": agora, "total_linhas": len(g["registros"]),
            "resumo": p["resumo"], "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"]}))
        await registrar("importacao_confirmada", usuario, "importacao", imp_id, {
            "tipo": LAYOUTS[tipo]["nome"], "mercadinho": g["mercadinho"]["nome"], "arquivo": arquivo.filename, **p["resumo"]})
    return {"pontos": pontos, "data": agora}


@router.get("/historico")
async def historico(mercadinho_id: str | None = None, limite: int = Query(50, ge=1, le=200), _: dict = Depends(pode)):
    filtro = {"mercadinho_id": mercadinho_id} if mercadinho_id else {}
    cur = get_db().importacoes.find(filtro).sort("data", -1).limit(limite)
    return [saida(i) async for i in cur]


@router.get("/mercadinhos")
async def mercadinhos_para_importar(_: dict = Depends(pode)):
    """Lista enxuta para a tela de importação (quem importa não precisa da tela de cadastro)."""
    cur = get_db().mercadinhos.find({"ativo": True}, {"nome": 1, "codigo_touchpay": 1, "ultima_importacao_em": 1,
                                                       "ultima_tabela_precos_em": 1, "ultima_validades_em": 1}).sort("nome", 1)
    return [saida(m) async for m in cur]
