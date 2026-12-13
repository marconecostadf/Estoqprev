"""Refaz as fotos de rosto das ocorrências e das pessoas com a ampliação nova (13/12/2026).

Antes, o recorte do rosto saía da imagem já reduzida e nunca era ampliado: em foto de câmera o rosto tinha
20 a 60 px e ficava cheio de pixels na tela. Agora o recorte sai da imagem original e é ampliado sem inventar traços
(ver rostos._melhorar). Este passo refaz o que já estava gravado, a partir das fotos e vídeos da ocorrência que ainda
existem (os já apagados pelo prazo da LGPD ficam como estão).

Regras:
- cada rosto antigo da ocorrência é ligado ao rosto novo mais parecido (mesmo limite usado para juntar rostos);
- a foto da pessoa só é trocada quando ainda é a cópia exata do recorte antigo daquela ocorrência
  (quem trocou a foto à mão continua com a foto que escolheu);
- a ocorrência fica marcada (fotos_refeitas_em) e não é refeita de novo.
"""
from datetime import datetime, timezone

from . import midias, rostos


async def _ler(fid: str | None) -> bytes | None:
    if not fid:
        return None
    try:
        return (await midias.ler(fid))[0]
    except Exception:
        return None


async def refazer(db) -> dict:
    total = {"ocorrencias": 0, "rostos": 0, "pessoas": 0}
    filtro = {"rostos.0": {"$exists": True}, "midias_apagadas_em": None, "fotos_refeitas_em": None}
    async for o in db.ocorrencias.find(filtro):
        arquivos = []
        for m in o.get("midias", []):
            dados = await _ler(m["id"])
            if dados:
                arquivos.append((dados, m["tipo"]))
        if not arquivos:
            continue
        novos = await rostos.extrair(arquivos)
        teste = bool(o.get("is_test"))
        lista, trocados = [], 0
        for r in o["rostos"]:
            melhor = max(novos, key=lambda n: rostos.parecido(r.get("vetores", []), n["vetores"]), default=None)
            if not melhor or rostos.parecido(r.get("vetores", []), melhor["vetores"]) < rostos.MESMA_PESSOA_NA_OCORRENCIA:
                lista.append(r)
                continue
            antigo = await _ler(r.get("recorte_id"))
            novo_id = await midias.guardar(melhor["recorte"], f"rosto-{r['id']}.jpg", "image/jpeg", "foto",
                                           is_test=teste, ocorrencia_id=o["_id"])
            await midias.apagar(r.get("recorte_id"))
            lista.append({**r, "recorte_id": novo_id})
            trocados += 1
            if antigo is None:
                continue
            ligadas = {"$or": [{"criada_pela_ocorrencia": o["_id"]}, {"foto_da_ocorrencia": o["_id"]}], "foto_id": {"$ne": None}}
            async for p in db.pessoas.find(ligadas):
                if await _ler(p["foto_id"]) != antigo:
                    continue  # foto trocada à mão ou de outro rosto: não mexe
                foto = await midias.guardar(melhor["recorte"], "foto.jpg", "image/jpeg", "foto",
                                            is_test=bool(p.get("is_test")), pessoa_id=p["_id"])
                await midias.apagar(p["foto_id"])
                await db.pessoas.update_one({"_id": p["_id"]}, {"$set": {"foto_id": foto}})
                total["pessoas"] += 1
        await db.ocorrencias.update_one({"_id": o["_id"]}, {"$set": {
            "rostos": lista, "fotos_refeitas_em": datetime.now(timezone.utc)}})
        total["ocorrencias"] += 1
        total["rostos"] += trocados
    return total
