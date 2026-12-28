"""Importação do Planograma geral do TouchPay (Vendas › Planograma geral, versão Excel).

Um arquivo por mercadinho. O mesmo envio serve para duas bases:

1. Lista do mercadinho (produtos_mercadinho): sincroniza na hora.
   Está no Excel e não na base -> entra. Está na base e não no Excel -> sai (fica inativo, com histórico).
2. Estoque central (produtos_central). Cada mercadinho ativo envia UM arquivo por rodada.
   Em cada envio (22/12/2026): produto do arquivo que não está no central entra na hora, com saldo 0, e o que
   tinha sido excluído volta.
   Quando todos enviaram, o app avisa quais produtos do central não estão em nenhum arquivo e aparece o botão
   "Atualizar estoque central"; ao tocar, a rodada é concluída (quantidade e validade não são mexidas):
   - produto que já está no central -> nome, categoria e preço atualizados;
   - produto do central que não está em nenhum arquivo, com ou sem saldo -> marcado para exclusão.
   A exclusão só acontece com a confirmação do usuário. Produto com saldo também pode sair (o usuário
   retira fisicamente); a tela avisa o saldo antes, e os lotes do central não são mexidos.

A chave de comparação é o código de barras (único).

3. Datas de validade (TouchPay › Estoque › Relatórios operacionais › Produtos a vencer): um arquivo único com
   todos os mercadinhos; a coluna "Estoque" diz o ponto de venda, ligado ao mercadinho pelo código do TouchPay.
   Para cada mercadinho do arquivo, a validade da lista é substituída: produto da lista que não veio fica sem
   validade; produto do arquivo que não está na lista é ignorado (aparece na prévia). Não depende da rodada.
   A validade e a quantidade ficam no registro do produto na lista do mercadinho (base única, 04/12/2026):
   Validade e transferências, painel, conferência, acerto e lista de compra leem dali.

Regras de 11/12/2026:
- A importação do planograma só é aceita com a base limpa: se a lista de algum mercadinho já tem registros
  que não vieram de um envio da rodada aberta, o app avisa para tocar em "Limpar base" antes.
- As datas de validade só sobem depois do planograma do mesmo dia: cada mercadinho do arquivo precisa ter
  recebido o planograma hoje (fuso do app), antes da validade.
"""
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..auditoria import registrar
from ..config import settings
from ..db import get_db, marca_teste
from ..security import exige
from ..transferencias import RESERVADA_DA_LISTA
from .central import situacao_validade
from .compras import _avisar as avisar_item
from ..leitura_touchpay import _achar_cabecalho, _faltando, _ler, _linhas_de
from ..leitura_touchpay import interpretar as interpretar_touchpay
from .parametros import ler_parametros

router = APIRouter(prefix="/planograma", tags=["planograma"])
pode = exige("planograma")

NOME, ONDE = "Planograma geral", "TouchPay › Vendas › Planograma geral (versão Excel)"
# campo: (nome da coluna no TouchPay, tipo, obrigatório)
COLUNAS = {
    "codigo_barras": ("Código de barras", "codigo", True),
    "codigo_produto": ("Código Produto", "codigo", False),
    "touchpay_id": ("ID produto", "codigo", False),
    "nome": ("Descrição Produto", "texto", True),
    "categoria": ("Categoria produto", "texto", False),
    "preco": ("Preço", "preco", False),
    "capacidade_mola": ("Capacidade mola", "quantidade", False),
    "minimo_critico": ("Mínimo crítico", "quantidade", False),
    "nivel_par": ("Nível de par", "quantidade", False),
    "quantidade_atual": ("Quant. atual", "quantidade", False),
}
ABERTA = "aberta"


def interpretar(abas: list[tuple[str, list[list]]]) -> tuple[list[dict], list[str]]:
    """Lê o Planograma geral. Devolve (produtos, erros). Um produto por código de barras."""
    erros: list[str] = []
    registros: list[dict] = []
    achou = False
    for nome_aba, linhas in abas:
        achado = _achar_cabecalho(linhas, COLUNAS)
        if not achado:
            continue
        achou = True
        inicio, indices = achado
        registros += _linhas_de(linhas, inicio, indices, COLUNAS, nome_aba, erros)
    if not achou:
        faltam = _faltando(abas[0][1] if abas else [], COLUNAS)
        return [], [f'Este arquivo não parece ser o "{NOME}" do TouchPay ({ONDE}). Colunas que faltam: {", ".join(faltam)}.']
    vistos: dict[str, dict] = {}
    for r in registros:
        c = r.get("codigo_barras")
        if not c:
            continue
        if c in vistos:
            erros.append(f'{r["_aba"]}, linha {r["_linha"]}: código de barras {c} repetido '
                         f'(já está na linha {vistos[c]["_linha"]}).')
        else:
            vistos[c] = r
    if not vistos and not erros:
        erros.append("O arquivo não tem nenhum produto abaixo do cabeçalho.")
    return list(vistos.values()), erros[:101]


async def _mercadinho(mercadinho_id: str | None) -> dict:
    if not mercadinho_id:
        raise HTTPException(422, "Escolha de qual mercadinho é este planograma.")
    m = await get_db().mercadinhos.find_one({"_id": mercadinho_id})
    if not m:
        raise HTTPException(404, "Mercadinho não encontrado.")
    if not m.get("ativo", True):
        raise HTTPException(422, "Este mercadinho está inativo.")
    return m


async def _rodada_aberta() -> dict | None:
    return await get_db().rodadas_central.find_one({"situacao": ABERTA})


async def _mercadinhos_ativos() -> list[dict]:
    return [m async for m in get_db().mercadinhos.find({"ativo": True}, {"nome": 1}).sort("nome", 1)]


async def _comparar_mercadinho(mid: str, produtos: list[dict]) -> dict:
    db = get_db()
    codigos = {p["codigo_barras"] for p in produtos}
    na_base = {d["produto_codigo"]: d async for d in db.produtos_mercadinho.find({"mercadinho_id": mid, "ativo": True})}
    entram = [{"codigo": p["codigo_barras"], "nome": p["nome"]} for p in produtos if p["codigo_barras"] not in na_base]
    saem = [{"codigo": c, "nome": d.get("nome")} for c, d in na_base.items() if c not in codigos]
    return {"produtos": len(codigos), "ficam": len(codigos) - len(entram),
            "entram": sorted(entram, key=lambda x: x["nome"] or ""), "saem": sorted(saem, key=lambda x: x["nome"] or "")}


async def _preparar(arquivo: UploadFile, mercadinho_id: str | None) -> tuple[dict, list[dict]]:
    merc = await _mercadinho(mercadinho_id)
    produtos, erros = interpretar(await _ler(arquivo))
    if erros:
        raise HTTPException(422, {"mensagem": "O arquivo tem erros. Nada foi importado.", "erros": erros})
    return merc, produtos


async def _base_suja(rodada: dict | None) -> list[str]:
    """Mercadinhos com registros na lista que não vieram desta rodada (base não está vazia)."""
    db = get_db()
    enviados = list((rodada or {}).get("arquivos", {}))
    ids = await db.produtos_mercadinho.distinct("mercadinho_id", {"mercadinho_id": {"$nin": enviados}})
    if not ids:
        return []
    nomes = {m["_id"]: m["nome"] async for m in db.mercadinhos.find({"_id": {"$in": ids}}, {"nome": 1})}
    return sorted(nomes.get(i, "mercadinho excluído") for i in ids)


async def _exigir_base_limpa(rodada: dict | None) -> None:
    sujos = await _base_suja(rodada)
    if sujos:
        raise HTTPException(409, f'A base não está vazia: já há lista gravada de {", ".join(sujos)}. '
                                 f'Toque em "Limpar base" antes de importar o planograma.')


def _data_local(momento):
    if not momento:
        return None
    if isinstance(momento, str):
        momento = datetime.fromisoformat(momento)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(ZoneInfo(settings.fuso)).date()


async def _situacao_rodada(rodada: dict | None) -> dict:
    ativos = await _mercadinhos_ativos()
    enviados = (rodada or {}).get("arquivos", {})
    faltam = [m["nome"] for m in ativos if m["_id"] not in enviados]
    return {
        "id": rodada["_id"] if rodada else None,
        "aberta_em": rodada.get("aberta_em") if rodada else None,
        "mercadinhos": [{"id": m["_id"], "nome": m["nome"], "enviado": m["_id"] in enviados,
                         "enviado_em": enviados.get(m["_id"], {}).get("enviado_em"),
                         "enviado_por": enviados.get(m["_id"], {}).get("funcionario_nome"),
                         "produtos": enviados.get(m["_id"], {}).get("produtos")} for m in ativos],
        "faltam": faltam,
        # só dá para saber quem está fora de todos os planogramas depois que todos enviaram
        "fora_dos_planogramas": await _fora_dos_planogramas(rodada) if rodada and not faltam else [],
    }


def _codigos_da_rodada(rodada: dict) -> set[str]:
    return {p["codigo"] for env in rodada.get("arquivos", {}).values() for p in env["itens"]}


async def _fora_dos_planogramas(rodada: dict) -> list[dict]:
    """Produtos do estoque central que não estão em nenhum arquivo da rodada, com o saldo.

    Vale também para produto que só tem lote com saldo no central e nunca entrou na lista (lançado à mão).
    Produto que o usuário já excluiu não volta a ser avisado.
    """
    db = get_db()
    nos_arquivos = _codigos_da_rodada(rodada)
    cadastro = {d["produto_codigo"]: d async for d in db.produtos_central.find({})}
    fora = {c: d.get("nome") for c, d in cadastro.items() if d.get("ativo", True) and c not in nos_arquivos}
    async for l in db.lotes_central.find({"quantidade": {"$gt": 0}}, {"produto_codigo": 1, "produto_nome": 1}):
        c = l["produto_codigo"]
        if c not in cadastro and c not in nos_arquivos:
            fora[c] = l.get("produto_nome") or c
    saldos = await _saldos(list(fora))
    return sorted(({"codigo": c, "nome": n, "saldo": saldos.get(c, 0)} for c, n in fora.items()),
                  key=lambda x: x["nome"] or "")


async def _novos_no_central(produtos: list[dict]) -> list[dict]:
    """Produtos do arquivo que não estão (ativos) no estoque central."""
    ativos = set(await get_db().produtos_central.distinct("produto_codigo", {"ativo": {"$ne": False}}))
    return [p for p in produtos if p["codigo_barras"] not in ativos]


async def _gravar_cadastro_geral(p: dict, agora) -> None:
    """Cadastro geral: produto novo entra; nome, categoria e preço seguem o planograma."""
    await get_db().produtos.update_one({"codigo": p["codigo"]}, {
        "$set": {"nome": p["nome"], "codigo_barras": p["codigo"], "categoria": p.get("categoria"),
                 **({"preco_venda": p["preco"]} if p.get("preco") is not None else {}), "atualizado_em": agora},
        "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "criado_em": agora, "origem": f"TouchPay ({NOME})"})},
        upsert=True)


async def _dar_entrada_no_central(itens: list[dict], rodada_id: str, agora) -> dict[str, list[str]]:
    """Põe no estoque central, com saldo 0, os produtos do planograma que ainda não estão lá; o excluído volta.
    Produto que já está no central só perde a marca de exclusão (nome, categoria e preço mudam no fim da rodada)."""
    db = get_db()
    no_central = {d["produto_codigo"]: d async for d in db.produtos_central.find(
        {"produto_codigo": {"$in": [p["codigo"] for p in itens]}})}
    incluidos, reativados, marcados = [], [], []
    for p in itens:
        cod, atual = p["codigo"], no_central.get(p["codigo"])
        if atual and atual.get("ativo", True):
            if atual.get("marcado_exclusao"):
                marcados.append(cod)
            continue
        dados = {"nome": p["nome"], "categoria": p.get("categoria"), "preco_venda": p.get("preco"),
                 "atualizado_em": agora, "ativo": True, "marcado_exclusao": False, "rodada_id": rodada_id}
        if atual:
            dados["reativado_em"] = agora
        await db.produtos_central.update_one({"produto_codigo": cod}, {
            "$set": dados, "$unset": {"marcado_em": "", "excluido_em": "", "excluido_por": ""},
            "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "criado_em": agora})}, upsert=True)
        await _gravar_cadastro_geral(p, agora)
        (reativados if atual else incluidos).append(cod)
    if marcados:
        await db.produtos_central.update_many({"produto_codigo": {"$in": marcados}}, {
            "$set": {"marcado_exclusao": False}, "$unset": {"marcado_em": ""}})
    return {"incluidos": incluidos, "reativados": reativados}


@router.get("/layout")
async def layout(_: dict = Depends(pode)):
    return {"nome": NOME, "onde": ONDE, "colunas": [c for c, _, _ in COLUNAS.values()]}


@router.post("/previa")
async def previa(arquivo: UploadFile = File(...), mercadinho_id: str | None = Form(None), _: dict = Depends(pode)):
    merc, produtos = await _preparar(arquivo, mercadinho_id)
    rodada = await _rodada_aberta()
    ja_enviou = bool(rodada and merc["_id"] in rodada.get("arquivos", {}))
    if not ja_enviou:
        await _exigir_base_limpa(rodada)
    return {"ok": True, "mercadinho": {"id": merc["_id"], "nome": merc["nome"]},
            "lista_mercadinho": await _comparar_mercadinho(merc["_id"], produtos),
            "central": {"ja_enviou_nesta_rodada": ja_enviou,
                        "entram": sorted(({"codigo": p["codigo_barras"], "nome": p["nome"]}
                                          for p in await _novos_no_central(produtos)), key=lambda x: x["nome"] or "")}}


async def _alimentar_picklist(mid: str, produtos: list[dict], agora, imp_id: str) -> None:
    """04/12/2026: a importação do Picklist saiu do app. O planograma alimenta a mesma base (estoque_mercadinho)
    com as mesmas regras: quantidade pedida = nível de par − quantidade atual (atual negativa conta como zero).
    Assim a lista de compra (desconta o já enviado, o central cobre primeiro, o resto vai para o Comprar no
    mercado) e as outras rotinas que usavam o picklist continuam iguais. O que não está no planograma sai."""
    db = get_db()
    codigos = []
    for p in produtos:
        cod = p["codigo_barras"]
        codigos.append(cod)
        par, atual = p.get("nivel_par") or 0, p.get("quantidade_atual")
        await db.estoque_mercadinho.update_one({"mercadinho_id": mid, "produto_codigo": cod}, {
            "$set": {"nome": p["nome"], "codigo_barras": cod, "categoria": p.get("categoria"),
                     "touchpay_id": p.get("touchpay_id"), "quantidade_pedida": max(0, par - max(0, atual or 0)),
                     "estoque_local": atual, "estoque_desejado": p.get("nivel_par"),
                     "minimo_critico": p.get("minimo_critico"), "preco_planograma": p.get("preco"),
                     "origem": "planograma", "ativo": True, "atualizado_em": agora, "importacao_id": imp_id},
            "$unset": {"inativado_em": ""},
            "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "criado_em": agora})}, upsert=True)
    await _gravar_niveis(mid, produtos, agora)
    await db.estoque_mercadinho.update_many(
        {"mercadinho_id": mid, "ativo": True, "produto_codigo": {"$nin": codigos}},
        {"$set": {"ativo": False, "quantidade_pedida": 0, "inativado_em": agora, "importacao_id": imp_id}})
    await db.mercadinhos.update_one({"_id": mid}, {"$set": {"ultima_importacao_em": agora, "data_picklist": agora}})


async def _gravar_niveis(mid: str, produtos: list[dict], agora) -> None:
    """Base de níveis por mercadinho + código de barras (05/12/2026): Mínimo crítico, Capacidade de mola e Nível de
    par, para planejar o estoque crítico do central. Não é apagada pelo Limpar base; produto que saiu do planograma
    fica inativo (não entra na soma)."""
    db = get_db()
    codigos = []
    for p in produtos:
        cod = p["codigo_barras"]
        codigos.append(cod)
        await db.niveis_mercadinho.update_one({"_id": f"{mid}:{cod}"}, {
            "$set": {"mercadinho_id": mid, "produto_codigo": cod, "codigo_barras": cod, "nome": p["nome"], "ativo": True,
                     "minimo_critico": p.get("minimo_critico"), "capacidade_mola": p.get("capacidade_mola"),
                     "nivel_par": p.get("nivel_par"), "atualizado_em": agora},
            "$setOnInsert": marca_teste({})}, upsert=True)
    await db.niveis_mercadinho.update_many({"mercadinho_id": mid, "produto_codigo": {"$nin": codigos}, "ativo": True},
                                           {"$set": {"ativo": False, "atualizado_em": agora}})


async def _sincronizar_mercadinho(merc: dict, produtos: list[dict], agora, imp_id: str) -> dict:
    db = get_db()
    mid = merc["_id"]
    comp = await _comparar_mercadinho(mid, produtos)
    for p in produtos:
        await db.produtos_mercadinho.update_one(
            {"mercadinho_id": mid, "produto_codigo": p["codigo_barras"]},
            {"$set": {"ativo": True, "nome": p["nome"], "categoria": p.get("categoria"), "visto_em": agora,
                      "quantidade_estoque": p.get("quantidade_atual"), "quantidade_desejada": p.get("nivel_par"),
                      "importacao_id": imp_id},
             "$unset": {"excluido_em": ""},
             # a validade vem depois, pelo quadro Datas de validade
             "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "mercadinho_id": mid, "criado_em": agora,
                                          "validade": None, "quantidade_validade": 0})},
            upsert=True)
    saem = [s["codigo"] for s in comp["saem"]]
    if saem:
        await db.produtos_mercadinho.update_many(
            {"mercadinho_id": mid, "ativo": True, "produto_codigo": {"$in": saem}},
            {"$set": {"ativo": False, "excluido_em": agora, "importacao_id": imp_id}})
    await _alimentar_picklist(mid, produtos, agora, imp_id)
    await _gravar_precos(mid, produtos, agora, imp_id)
    await db.mercadinhos.update_one({"_id": mid}, {"$set": {"ultimo_planograma_em": agora}})
    return {"produtos": comp["produtos"], "entraram": len(comp["entram"]), "sairam": len(saem)}


async def _gravar_precos(mid: str, produtos: list[dict], agora, imp_id: str) -> None:
    """04/12/2026: o preço de venda de cada mercadinho vem da coluna "Preço" do planograma dele (antes vinha da
    Tabela de preços, na tela Importar do TouchPay, que saiu). Substitui a tabela do mercadinho: produto sem preço
    no arquivo, ou que não veio, fica sem preço no mercadinho."""
    db = get_db()
    await db.precos_mercadinho.delete_many({"mercadinho_id": mid})
    novos = [marca_teste({
        "_id": str(uuid.uuid4()), "mercadinho_id": mid, "produto_codigo": p["codigo_barras"], "nome": p["nome"],
        "codigo_barras": p["codigo_barras"], "categoria": p.get("categoria"), "preco_venda": p["preco"],
        "estoque_desejado": p.get("nivel_par"), "minimo_critico": p.get("minimo_critico"), "origem": "planograma",
        "atualizado_em": agora, "importacao_id": imp_id}) for p in produtos if p.get("preco") is not None]
    if novos:
        await db.precos_mercadinho.insert_many(novos)
    await db.mercadinhos.update_one({"_id": mid}, {"$set": {"ultima_tabela_precos_em": agora}})


async def _concluir_rodada(rodada: dict, usuario: dict, agora) -> dict:
    """Todos os mercadinhos enviaram: aplica no estoque central."""
    db = get_db()
    # junta os arquivos; o preço/nome/categoria que vale é o do arquivo enviado por último
    uniao: dict[str, dict] = {}
    for env in sorted(rodada["arquivos"].values(), key=lambda e: e["enviado_em"]):
        for p in env["itens"]:
            uniao[p["codigo"]] = p
    # os produtos novos já entraram em cada envio; aqui entra o que faltar (ex.: excluído no meio da rodada)
    entrada = await _dar_entrada_no_central(list(uniao.values()), rodada["_id"], agora)
    incluidos = set(rodada.get("incluidos", [])) | set(entrada["incluidos"])
    reativados = (set(rodada.get("reativados", [])) | set(entrada["reativados"])) - incluidos
    for cod, p in uniao.items():
        await db.produtos_central.update_one({"produto_codigo": cod}, {"$set": {
            "nome": p["nome"], "categoria": p.get("categoria"), "preco_venda": p.get("preco"), "atualizado_em": agora}})
        await _gravar_cadastro_geral(p, agora)
    # produto do central que não está em nenhum planograma: fica marcado e só sai com a confirmação do usuário
    fora = await _fora_dos_planogramas(rodada)
    for p in fora:
        await db.produtos_central.update_one({"produto_codigo": p["codigo"]}, {
            "$set": {"marcado_exclusao": True, "marcado_em": agora, "rodada_id": rodada["_id"]},
            "$setOnInsert": marca_teste({"_id": str(uuid.uuid4()), "nome": p["nome"], "ativo": True,
                                         "criado_em": agora})}, upsert=True)
    resultado = {"incluidos": len(incluidos), "reativados": len(reativados),
                 "atualizados": len(uniao) - len(incluidos) - len(reativados), "marcados_exclusao": len(fora)}
    await db.rodadas_central.update_one({"_id": rodada["_id"]}, {"$set": {
        "situacao": "concluida", "concluida_em": agora, "resultado": resultado}})
    await registrar("planograma_central_concluido", usuario, "rodada_central", rodada["_id"], resultado)
    return resultado


@router.post("/confirmar")
async def confirmar(arquivo: UploadFile = File(...), mercadinho_id: str | None = Form(None),
                    usuario: dict = Depends(pode)):
    merc, produtos = await _preparar(arquivo, mercadinho_id)
    db = get_db()
    agora = datetime.now(timezone.utc)
    rodada = await _rodada_aberta()
    if rodada and merc["_id"] in rodada.get("arquivos", {}):
        raise HTTPException(409, f'{merc["nome"]} já enviou o planograma nesta rodada do estoque central. '
                                 f'Só é permitido um arquivo por mercadinho em cada rodada.')
    await _exigir_base_limpa(rodada)
    if not rodada:
        rodada = marca_teste({"_id": str(uuid.uuid4()), "situacao": ABERTA, "aberta_em": agora, "arquivos": {}})
        await db.rodadas_central.insert_one(rodada)
    imp_id = str(uuid.uuid4())
    envio = {"enviado_em": agora, "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"],
             "arquivo": arquivo.filename, "produtos": len(produtos), "importacao_id": imp_id,
             "itens": [{"codigo": p["codigo_barras"], "nome": p["nome"], "categoria": p.get("categoria"),
                        "preco": p.get("preco")} for p in produtos]}
    r = await db.rodadas_central.update_one(
        {"_id": rodada["_id"], "situacao": ABERTA, f"arquivos.{merc['_id']}": {"$exists": False}},
        {"$set": {f"arquivos.{merc['_id']}": envio}})
    if r.modified_count == 0:
        raise HTTPException(409, "A rodada mudou ao mesmo tempo. Confira e tente de novo.")
    lista = await _sincronizar_mercadinho(merc, produtos, agora, imp_id)
    central = await _dar_entrada_no_central(envio["itens"], rodada["_id"], agora)
    await db.rodadas_central.update_one({"_id": rodada["_id"]}, {"$addToSet": {
        "incluidos": {"$each": central["incluidos"]}, "reativados": {"$each": central["reativados"]}}})
    entradas = {"incluidos": len(central["incluidos"]), "reativados": len(central["reativados"])}
    await db.importacoes.insert_one(marca_teste({
        "_id": imp_id, "tipo": "planograma", "mercadinho_id": merc["_id"], "mercadinho_nome": merc["nome"],
        "arquivo": arquivo.filename, "data": agora, "funcionario_id": usuario["_id"],
        "funcionario_nome": usuario["nome"], "resumo": lista, "rodada_id": rodada["_id"]}))
    await registrar("planograma_importado", usuario, "mercadinho", merc["_id"], {"arquivo": arquivo.filename, **lista, "central": entradas})
    rodada = await db.rodadas_central.find_one({"_id": rodada["_id"]})
    sit = await _situacao_rodada(rodada)
    # nomes, preços e a marca de remoção ficam para o botão "Atualizar estoque central", quando todos enviarem
    return {"mercadinho": {"id": merc["_id"], "nome": merc["nome"]}, "lista_mercadinho": lista, "central": entradas,
            "rodada": sit, "pronta_para_atualizar": not sit["faltam"]}


@router.post("/rodada/atualizar-central")
async def atualizar_central(usuario: dict = Depends(pode)):
    """Botão "Atualizar estoque central": só com a rodada completa (todos os mercadinhos ativos enviaram).

    Atualiza só a lista de produtos do central (nome/categoria/preço) e marca para exclusão o que não está em
    nenhum planograma.
    Não mexe em quantidade nem em validade.
    """
    rodada = await _rodada_aberta()
    if not rodada:
        raise HTTPException(404, "Não há rodada aberta.")
    sit = await _situacao_rodada(rodada)
    if sit["faltam"]:
        raise HTTPException(422, f'Ainda faltam os planogramas de: {", ".join(sit["faltam"])}.')
    return await _concluir_rodada(rodada, usuario, datetime.now(timezone.utc))


@router.get("/rodada")
async def rodada_atual(_: dict = Depends(pode)):
    db = get_db()
    sit = await _situacao_rodada(await _rodada_aberta())
    ultima = await db.rodadas_central.find_one({"situacao": "concluida"}, sort=[("concluida_em", -1)])
    sit["ultima_concluida"] = ({"id": ultima["_id"], "concluida_em": ultima["concluida_em"],
                                "resultado": ultima.get("resultado")} if ultima else None)
    sit["pronta_para_atualizar"] = bool(sit["id"]) and not sit["faltam"]
    sit["marcados_exclusao"] = await db.produtos_central.count_documents({"ativo": True, "marcado_exclusao": True})
    return sit


@router.post("/rodada/cancelar")
async def cancelar_rodada(usuario: dict = Depends(pode)):
    """Descarta os envios da rodada. A lista de cada mercadinho e os produtos que já entraram no central continuam."""
    r = await get_db().rodadas_central.update_one(
        {"situacao": ABERTA}, {"$set": {"situacao": "cancelada", "cancelada_em": datetime.now(timezone.utc),
                                         "cancelada_por": usuario["nome"]}})
    if r.modified_count == 0:
        raise HTTPException(404, "Não há rodada aberta.")
    await registrar("planograma_rodada_cancelada", usuario, "rodada_central", None, {})
    return {"ok": True}


async def _saldos(codigos: list[str]) -> dict[str, int]:
    saldos: dict[str, int] = {}
    async for l in get_db().lotes_central.find({"produto_codigo": {"$in": codigos}, "quantidade": {"$gt": 0}}):
        saldos[l["produto_codigo"]] = saldos.get(l["produto_codigo"], 0) + l["quantidade"]
    return saldos


@router.get("/central")
async def produtos_central(_: dict = Depends(pode)):
    """Produtos do estoque central (base do planograma), com o saldo e a marca de exclusão."""
    docs = [d async for d in get_db().produtos_central.find({"ativo": True}).sort("nome", 1)]
    saldos = await _saldos([d["produto_codigo"] for d in docs])
    return [{"codigo": d["produto_codigo"], "nome": d.get("nome"), "categoria": d.get("categoria"),
             "preco_venda": d.get("preco_venda"), "saldo": saldos.get(d["produto_codigo"], 0),
             "marcado_exclusao": bool(d.get("marcado_exclusao")), "marcado_em": d.get("marcado_em")} for d in docs]


@router.get("/mercadinhos")
async def resumo_mercadinhos(_: dict = Depends(pode)):
    """Quantos produtos cada mercadinho tem na sua lista e quando o planograma e a validade foram enviados."""
    db = get_db()
    contagem: dict[str, dict] = {}
    async for c in db.produtos_mercadinho.aggregate([
            {"$match": {"ativo": True}},
            {"$group": {"_id": "$mercadinho_id", "produtos": {"$sum": 1},
                        "com_validade": {"$sum": {"$cond": [{"$ifNull": ["$validade", False]}, 1, 0]}}}}]):
        contagem[c["_id"]] = c
    cur = db.mercadinhos.find({"ativo": True}, {"nome": 1, "ultimo_planograma_em": 1, "ultima_validade_planograma_em": 1})
    return [{"id": m["_id"], "nome": m["nome"], "produtos": contagem.get(m["_id"], {}).get("produtos", 0),
             "com_validade": contagem.get(m["_id"], {}).get("com_validade", 0),
             "ultimo_planograma_em": m.get("ultimo_planograma_em"),
             "ultima_validade_em": m.get("ultima_validade_planograma_em")} async for m in cur.sort("nome", 1)]


@router.get("/mercadinho/{mercadinho_id}")
async def lista_mercadinho(mercadinho_id: str, _: dict = Depends(pode)):
    cur = get_db().produtos_mercadinho.find({"mercadinho_id": mercadinho_id, "ativo": True}).sort("nome", 1)
    return [{"codigo": d["produto_codigo"], "nome": d.get("nome"), "categoria": d.get("categoria"),
             "quantidade_estoque": d.get("quantidade_estoque"), "quantidade_desejada": d.get("quantidade_desejada"),
             "validade": d.get("validade")} async for d in cur]


class Codigos(BaseModel):
    codigos: list[str] = Field(min_length=1)


@router.post("/central/excluir")
async def excluir_marcados(dados: Codigos, usuario: dict = Depends(pode)):
    """Confirma a exclusão dos marcados. Produto com saldo também sai (a tela avisa antes); os lotes não são mexidos."""
    db = get_db()
    agora = datetime.now(timezone.utc)
    marcados = {d["produto_codigo"]: d async for d in db.produtos_central.find(
        {"produto_codigo": {"$in": dados.codigos}, "ativo": True, "marcado_exclusao": True})}
    saldos = await _saldos(list(marcados))
    com_saldo = [{"codigo": c, "nome": marcados[c].get("nome"), "saldo": saldos[c]} for c in marcados if saldos.get(c)]
    excluir = list(marcados)
    if excluir:
        await db.produtos_central.update_many({"produto_codigo": {"$in": excluir}}, {"$set": {
            "ativo": False, "marcado_exclusao": False, "excluido_em": agora, "excluido_por": usuario["nome"]}})
        await registrar("planograma_central_excluidos", usuario, "produtos_central", None,
                        {"codigos": excluir, "com_saldo": com_saldo})
    return {"excluidos": len(excluir), "com_saldo": com_saldo,
            "nao_marcados": [c for c in dados.codigos if c not in marcados]}


@router.post("/central/manter")
async def manter_marcados(dados: Codigos, usuario: dict = Depends(pode)):
    """Tira a marca de exclusão (o produto continua no central)."""
    r = await get_db().produtos_central.update_many(
        {"produto_codigo": {"$in": dados.codigos}, "ativo": True, "marcado_exclusao": True},
        {"$set": {"marcado_exclusao": False}, "$unset": {"marcado_em": ""}})
    await registrar("planograma_central_mantidos", usuario, "produtos_central", None, {"codigos": dados.codigos})
    return {"mantidos": r.modified_count}


# ---------- Datas de validade (Produtos a vencer, todos os mercadinhos num arquivo só) ----------

async def _preparar_validade(arquivo: UploadFile, vinculos: str | None) -> tuple[list[dict], list[str]]:
    import json
    try:
        mapa = json.loads(vinculos or "{}")
        assert isinstance(mapa, dict)
    except Exception:
        raise HTTPException(422, "Ligação de ponto de venda inválida.")
    grupos, erros = interpretar_touchpay("validades", await _ler(arquivo))
    if erros:
        return grupos, erros
    erros = await _resolver_validade(grupos, mapa)
    return grupos, erros or await _exigir_planograma_hoje(grupos)


async def _exigir_planograma_hoje(grupos: list[dict]) -> list[str]:
    """11/12/2026: a validade só sobe depois da importação do planograma, no mesmo dia, de cada mercadinho do arquivo."""
    hoje = datetime.now(ZoneInfo(settings.fuso)).date()
    erros = []
    for g in grupos:
        merc = g.get("mercadinho")
        if merc and _data_local(merc.get("ultimo_planograma_em")) != hoje:
            erros.append(f'{merc["nome"]}: importe o planograma de hoje antes das datas de validade. '
                         f'A validade só pode subir depois do planograma, no mesmo dia.')
    return erros


async def _resolver_validade(grupos: list[dict], escolhas: dict) -> list[str]:
    """Liga cada ponto do arquivo a um mercadinho.

    A escolha feita na tela vale mais que a ligação gravada: assim dá para associar o ponto a outro mercadinho
    (a ligação passa para o mercadinho escolhido). Sem escolha, usa o código do TouchPay já ligado.
    """
    db = get_db()
    erros: list[str] = []
    por_codigo = {m["codigo_touchpay"]: m async for m in db.mercadinhos.find({"codigo_touchpay": {"$nin": [None, ""]}})}
    usados: dict[str, str] = {}
    for g in grupos:
        p = g["ponto"]
        escolhido = escolhas.get(p["codigo"])
        merc = None
        if escolhido:
            merc = await db.mercadinhos.find_one({"_id": escolhido, "ativo": True})
            if not merc:
                erros.append(f'Mercadinho escolhido para o ponto {p["codigo"]} não encontrado.')
            elif merc.get("codigo_touchpay") != p["codigo"]:
                g["vincular"] = True
        else:
            merc = por_codigo.get(p["codigo"])
            if not merc:
                erros.append(f'O ponto de venda {p["codigo"]} - {p["nome"]} não está ligado a nenhum mercadinho. Escolha o mercadinho dele.')
        if merc:
            if merc["_id"] in usados:
                erros.append(f'{merc["nome"]} foi escolhido para dois pontos ({usados[merc["_id"]]} e {p["codigo"]}). Escolha um mercadinho para cada ponto.')
            usados[merc["_id"]] = p["codigo"]
        g["mercadinho"] = merc
    return erros


async def _resumo_validade(g: dict, prazo: int) -> dict:
    db = get_db()
    mid = g["mercadinho"]["_id"]
    por_codigo: dict[str, str] = {}
    quantidades: dict[str, int] = {}
    nomes: dict[str, str] = {}
    for r in g["registros"]:  # se o produto vier mais de uma vez, vale a validade mais antiga (quantidades somam)
        c, v = r.get("codigo"), r.get("validade")
        if c and v:
            quantidades[c] = quantidades.get(c, 0) + (r.get("quantidade") or 0)
            if c not in por_codigo or v < por_codigo[c]:
                por_codigo[c] = v
                nomes[c] = r.get("nome")
    na_lista = {d["produto_codigo"] async for d in db.produtos_mercadinho.find({"mercadinho_id": mid, "ativo": True},
                                                                               {"produto_codigo": 1})}
    validos = {c: v for c, v in por_codigo.items() if c in na_lista}
    sits = [situacao_validade(v, prazo)[0] for v in validos.values()]
    g["validades"] = validos
    g["quantidades"] = {c: quantidades[c] for c in validos}
    return {"no_arquivo": len(por_codigo), "atualizados": len(validos), "sem_validade": len(na_lista - set(validos)),
            "vencidos": sits.count("vencido"), "vencendo": sits.count("alerta"),
            "fora_da_lista": sorted(({"codigo": c, "nome": nomes.get(c)} for c in por_codigo if c not in na_lista),
                                    key=lambda x: x["nome"] or "")}


def _pontos_validade(grupos: list[dict]) -> list[dict]:
    return [{"codigo": g["ponto"]["codigo"], "nome": g["ponto"]["nome"],
             "mercadinho_id": g["mercadinho"]["_id"] if g.get("mercadinho") else None,
             "mercadinho_nome": g["mercadinho"]["nome"] if g.get("mercadinho") else None,
             "produtos": len(g["registros"])} for g in grupos]


@router.post("/validade/previa")
async def previa_validade(arquivo: UploadFile = File(...), vinculos: str | None = Form(None), _: dict = Depends(pode)):
    grupos, erros = await _preparar_validade(arquivo, vinculos)
    pontos = _pontos_validade(grupos) if grupos and all("mercadinho" in g for g in grupos) else []
    if erros:
        return {"ok": False, "erros": erros, "pontos": pontos}
    prazo = (await ler_parametros())["prazo_alerta_validade_dias"]
    for p, g in zip(pontos, grupos):
        p["resumo"] = await _resumo_validade(g, prazo)
    return {"ok": True, "erros": [], "pontos": pontos}


@router.post("/validade/confirmar")
async def confirmar_validade(arquivo: UploadFile = File(...), vinculos: str | None = Form(None),
                             usuario: dict = Depends(pode)):
    grupos, erros = await _preparar_validade(arquivo, vinculos)
    if erros:
        raise HTTPException(422, {"mensagem": "O arquivo tem erros. Nada foi importado.", "erros": erros})
    db = get_db()
    agora = datetime.now(timezone.utc)
    prazo = (await ler_parametros())["prazo_alerta_validade_dias"]
    pontos = _pontos_validade(grupos)
    for p, g in zip(pontos, grupos):
        resumo = await _resumo_validade(g, prazo)
        p["resumo"] = {k: v for k, v in resumo.items() if k != "fora_da_lista"} | {"fora_da_lista": len(resumo["fora_da_lista"])}
        merc = g["mercadinho"]
        if g.get("vincular"):  # o ponto passa a ser deste mercadinho (sai do mercadinho que tinha a ligação)
            await db.mercadinhos.update_many({"codigo_touchpay": g["ponto"]["codigo"], "_id": {"$ne": merc["_id"]}},
                                             {"$set": {"codigo_touchpay": None, "nome_touchpay": None}})
            await db.mercadinhos.update_one({"_id": merc["_id"]}, {"$set": {"codigo_touchpay": g["ponto"]["codigo"],
                                                                             "nome_touchpay": g["ponto"]["nome"]}})
        # a validade (com a quantidade) fica no registro de cada produto da lista do mercadinho: é a base única
        # que Validade e transferências, o painel, a conferência e a lista de compra leem
        await db.produtos_mercadinho.update_many(
            {"mercadinho_id": merc["_id"], "produto_codigo": {"$nin": list(g["validades"])}},
            {"$set": {"validade": None, "quantidade_validade": 0, "validade_em": agora}})
        for cod, val in g["validades"].items():
            await db.produtos_mercadinho.update_one(
                {"mercadinho_id": merc["_id"], "produto_codigo": cod},
                {"$set": {"validade": val, "quantidade_validade": g["quantidades"][cod], "validade_em": agora}})
        await db.mercadinhos.update_one({"_id": merc["_id"]}, {"$set": {"ultima_validade_planograma_em": agora}})
        await db.importacoes.insert_one(marca_teste({
            "_id": str(uuid.uuid4()), "tipo": "validade_planograma", "mercadinho_id": merc["_id"],
            "mercadinho_nome": merc["nome"], "arquivo": arquivo.filename, "data": agora,
            "funcionario_id": usuario["_id"], "funcionario_nome": usuario["nome"], "resumo": p["resumo"]}))
        await registrar("planograma_validade_importada", usuario, "mercadinho", merc["_id"], p["resumo"])
    return {"pontos": pontos}



class ConfirmaLimpeza(BaseModel):
    confirmacao: str


@router.post("/limpar-base")
async def limpar_base(dados: ConfirmaLimpeza, usuario: dict = Depends(pode)):
    """Botão "Limpar base" (antes da rodada da semana): zera a lista de todos os mercadinhos, com as validades,
    cancela a rodada aberta e zera a lista do Comprar no mercado (e a base que a alimenta) (lista de compra atual e reservas do central
    ainda não separadas). O estoque central (lista, lotes e quantidades) não é mexido, e compras já feitas
    continuam valendo (entregas e entradas no central)."""
    if dados.confirmacao.strip().upper() != "LIMPAR":
        raise HTTPException(422, 'Para limpar a base, digite LIMPAR.')
    db = get_db()
    agora = datetime.now(timezone.utc)
    apagados = (await db.produtos_mercadinho.delete_many({})).deleted_count
    await db.mercadinhos.update_many({}, {"$unset": {"ultimo_planograma_em": "", "ultima_validade_planograma_em": ""}})
    r = await db.rodadas_central.update_many({"situacao": ABERTA}, {"$set": {
        "situacao": "cancelada", "cancelada_em": agora, "cancelada_por": usuario["nome"], "motivo": "Limpar base"}})
    # zera a base que alimenta a lista de compra (antes vinha do picklist)
    await db.estoque_mercadinho.update_many({"ativo": True}, {"$set": {
        "ativo": False, "quantidade_pedida": 0, "inativado_em": agora}})
    await db.mercadinhos.update_many({}, {"$unset": {"ultima_importacao_em": "", "data_picklist": ""}})
    # zera a lista do Comprar no mercado
    itens = [i async for i in db.itens_compra.find({"ativa": True})]
    if itens:
        await db.itens_compra.update_many({"_id": {"$in": [i["_id"] for i in itens]}},
                                          {"$set": {"ativa": False, "zerado_em": agora, "zerado_por": "Limpar base"}})
    await db.geracoes_lista.update_many({"ativa": True}, {"$set": {"ativa": False, "substituida_em": agora,
                                                                   "zerada_por": "Limpar base"}})
    reservas = await db.separacoes.update_many(RESERVADA_DA_LISTA, {"$set": {
        "situacao": "cancelada", "cancelada_em": agora, "cancelada_por": "Limpar base"}})
    for i in itens:  # quem estiver com o Comprar no mercado aberto vê a lista zerar na hora
        await avisar_item({**i, "ativa": False})
    res = {"produtos_apagados": apagados, "rodada_cancelada": r.modified_count > 0,
           "itens_compra_zerados": len(itens), "reservas_canceladas": reservas.modified_count}
    await registrar("planograma_base_limpa", usuario, "produtos_mercadinho", None, res)
    return res
