"""Gera planilhas no formato exportado pelo TouchPay (para os testes e para os exemplos)."""
import io
from datetime import datetime

import openpyxl

CAB_PICK = ["ID produto", "Código Produto", "Cód. barras produto", "Descrição Produto", "Categoria", "Quantidade",
            "Qtd. Atual", "Qtd. desejada", "Mínimo crítico", "Endereço no CD"]


def picklist(pontos: dict[str, list[tuple]], data=datetime(2026, 11, 29, 20, 38)) -> bytes:
    """pontos = {'144480 - TESTE MERIDIAN': [(id, codigo, nome, categoria, atual, desejada), ...]}"""
    wb = openpyxl.Workbook()
    cons = wb.active
    cons.title = "Consolidado"
    cons.append(CAB_PICK[:6])
    total: dict = {}
    for n, (ponto, itens) in enumerate(pontos.items()):
        ws = wb.create_sheet(f"Pick list {575125 + n}")
        ws.append(["Ponto de venda", "ID pick list", "Data criação", "Data atualização", "Status", "ID planograma"])
        ws.append([ponto, 575125 + n, data, data, "Pendente", 1943374])
        ws.append([])
        ws.append(CAB_PICK)
        for pid, cod, nome, cat, atual, desejada in itens:
            q = max(0, desejada - atual)
            ws.append([pid, cod, cod.strip(), nome, cat, q, atual, desejada, 1, None])
            t = total.setdefault(cod, [pid, cod, cod.strip(), nome, cat, 0])
            t[5] += q
    for linha in total.values():
        cons.append(linha)
    return _bytes(wb)


def precos(itens: list[tuple]) -> bytes:
    """itens = [(codigo, nome, categoria, preco)]"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Tabela de Preços"
    ws.append(["Código do Produto", "Descrição", "Código de barras", "Categoria", "Preço", "Quantidade Desejada",
               "Mínimo Crítico", "Última Atualização", "Responsável"])
    for cod, nome, cat, preco in itens:
        ws.append([cod, nome, cod.strip(), cat, preco, 5, 1, datetime(2026, 11, 29, 23, 47), "responsavel.teste"])
    return _bytes(wb)


def validades(itens: list[tuple]) -> bytes:
    """itens = [(ponto, id, codigo, nome, categoria, qtd, validade)]"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Produtos a vencer"
    ws.append(["Estoque", "ID produto", "Código Produto", "Descrição Produto", "Categoria", "Qtd. Atual", "Data de Validade"])
    for linha in itens:
        ws.append(list(linha))
    return _bytes(wb)


def _bytes(wb) -> bytes:
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


CAB_PLANOGRAMA = ["Seleção", "ID produto", "Código Produto", "Descrição Produto", "Categoria produto", "Preço",
                  "Código de barras", "Capacidade mola", "Mínimo crítico", "Nível de par", "Quant. atual", "Tipo do Produto"]


def planograma(itens: list[tuple]) -> bytes:
    """Planograma geral (Vendas › Planograma geral). itens = [(codigo_barras, nome, categoria, preco, qtd_atual)]"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Estoque"
    ws.append(CAB_PLANOGRAMA)
    for n, (cod, nome, cat, preco, qtd) in enumerate(itens):
        ws.append([0, 1000 + n, cod, nome, cat, preco, cod, 0, 1, 5, qtd, "Público"])
    return _bytes(wb)
