def saida(doc: dict | None) -> dict | None:
    """Prepara um documento do Mongo para a resposta da API."""
    if doc is None:
        return None
    d = {k: v for k, v in doc.items() if k not in {"senha_hash"}}
    d["id"] = d.pop("_id")
    return d


# ---------- nomes dos operadores (08/12/2026) ----------
# Em toda a aplicação aparecem só os dois primeiros nomes de quem usa o sistema. O nome completo continua guardado
# (cadastro de funcionários); a redução é feita na saída da API, então vale também para registros antigos.
LIGACOES = {"da", "de", "do", "das", "dos", "e", "di", "du", "del"}

# Campos que guardam o nome de um operador (funcionário). Nome de pessoa da ocorrência, responsável, síndico,
# produto e mercadinho NÃO entram.
CAMPOS_OPERADOR = {"por_nome", "operador_nome", "funcionario_nome", "cancelada_por", "excluido_por",
                   "niveis_atualizados_por"}


def dois_nomes(nome):
    """Primeiro e segundo nome ("Maria Aparecida Souza" -> "Maria Aparecida"). Partícula de ligação vai junto
    com o nome seguinte ("João da Silva Santos" -> "João da Silva")."""
    if not isinstance(nome, str):
        return nome
    partes = nome.split()
    if len(partes) <= 2:
        return " ".join(partes)
    saida = [partes[0]]
    for p in partes[1:]:
        saida.append(p)
        if p.lower() not in LIGACOES:
            break
    return " ".join(saida)


def campo_de_operador(chave) -> bool:
    return isinstance(chave, str) and (chave in CAMPOS_OPERADOR or chave.endswith("_por_nome"))


def encurtar_nomes(obj):
    """Percorre a resposta (dicts e listas) e deixa só os dois primeiros nomes nos campos de operador."""
    if isinstance(obj, dict):
        return {k: (dois_nomes(v) if campo_de_operador(k) and isinstance(v, str) else encurtar_nomes(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [encurtar_nomes(v) for v in obj]
    return obj
