"""Leitura de planilhas Excel (.xlsx e .xls) e conversão dos valores das células."""
import io
import re
import unicodedata
from datetime import date, datetime

import openpyxl
import xlrd


class ErroPlanilha(Exception):
    pass


def ler_linhas(conteudo: bytes, nome_arquivo: str) -> list[list]:
    """Devolve todas as linhas da primeira aba, como listas de valores."""
    return ler_abas(conteudo, nome_arquivo)[0][1]


def ler_abas(conteudo: bytes, nome_arquivo: str) -> list[tuple[str, list[list]]]:
    """Devolve [(nome da aba, linhas)] de todas as abas."""
    nome = (nome_arquivo or "").lower()
    try:
        if nome.endswith(".xls"):
            livro = xlrd.open_workbook(file_contents=conteudo)
            abas = []
            for aba in livro.sheets():
                linhas = []
                for r in range(aba.nrows):
                    linha = []
                    for c in range(aba.ncols):
                        cel = aba.cell(r, c)
                        if cel.ctype == xlrd.XL_CELL_DATE:
                            linha.append(xlrd.xldate_as_datetime(cel.value, livro.datemode))
                        elif cel.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                            linha.append(None)
                        else:
                            linha.append(cel.value)
                    linhas.append(linha)
                abas.append((aba.name, linhas))
            return abas
        if nome.endswith(".xlsx") or nome.endswith(".xlsm"):
            livro = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
            return [(aba.title, [list(l) for l in aba.iter_rows(values_only=True)]) for aba in livro.worksheets]
    except Exception:
        raise ErroPlanilha("Não foi possível ler o arquivo. Confira se é uma planilha Excel válida (.xlsx ou .xls).")
    raise ErroPlanilha("Formato não aceito. Envie um arquivo Excel (.xlsx ou .xls).")


def cabecalho(linhas: list[list], linha_cabecalho: int) -> list[str]:
    if linha_cabecalho < 1 or linha_cabecalho > len(linhas):
        raise ErroPlanilha(f"A planilha não tem a linha {linha_cabecalho} para usar como cabeçalho.")
    nomes = []
    for i, v in enumerate(linhas[linha_cabecalho - 1]):
        n = texto(v) or ""
        nomes.append(n if n else f"(coluna {i + 1} sem nome)")
    return nomes


def normal(v) -> str:
    """Nome de coluna comparável: minúsculas, sem acento, sem pontuação e espaços extras."""
    t = unicodedata.normalize("NFKD", texto(v) or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def vazio(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def texto(v) -> str | None:
    if vazio(v):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def codigo(v) -> str | None:
    """Códigos vêm às vezes como número (123.0) ou com espaços: normaliza para texto."""
    t = texto(v)
    if t is None:
        return None
    if re.fullmatch(r"\d+\.0+", t):
        t = t.split(".")[0]
    return t


def numero(v) -> float:
    """Aceita 15.99, '15,99', 'R$ 1.234,56'. Lança ValueError se não for número."""
    if isinstance(v, bool):
        raise ValueError
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace("R$", "").replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", t):
        raise ValueError
    return float(t)


def data(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = str(v).strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(t.split(" ")[0], fmt).date()
        except ValueError:
            pass
    raise ValueError
