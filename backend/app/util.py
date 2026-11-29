def saida(doc: dict | None) -> dict | None:
    """Prepara um documento do Mongo para a resposta da API."""
    if doc is None:
        return None
    d = {k: v for k, v in doc.items() if k not in {"senha_hash"}}
    d["id"] = d.pop("_id")
    return d
