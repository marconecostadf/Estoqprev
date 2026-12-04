"""Leitura dos arquivos do TouchPay (colunas fixas: o TouchPay exporta sempre o mesmo layout).

04/12/2026: a tela "Importar do TouchPay" saiu do app. O preço de venda de cada mercadinho vem do planograma
e a validade vem do quadro "Datas de validade" (Importar planograma). Aqui ficou só a leitura do arquivo
"Produtos a vencer" (Estoque > Relatórios operacionais > Produtos a vencer), usada por aquele quadro.
"""
import re
from datetime import datetime, timezone

from fastapi import HTTPException, UploadFile

from .planilhas import ErroPlanilha, codigo, data, ler_abas, normal, numero, texto, vazio

TAMANHO_MAX = 15 * 1024 * 1024
MAX_ERROS = 100

# campo: (nome da coluna no TouchPay, tipo, obrigatório)
LAYOUTS = {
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
    if tipo == "validades":
        por_ponto: dict[str, dict] = {}
        for g in grupos:
            for r in g["registros"]:
                p = ponto_de_venda(r.get("ponto")) or {"codigo": "?", "nome": "?"}
                por_ponto.setdefault(p["codigo"], {"aba": g["aba"], "ponto": p, "data_arquivo": None, "registros": []})["registros"].append(r)
        grupos = list(por_ponto.values())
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

