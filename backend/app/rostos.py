"""Comparação automática de rostos (opcional, Fase 4).

Só funciona quando houver licença de um serviço configurada no .env (hoje: AWS Rekognition):
  RECONHECIMENTO_FACIAL=aws, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION (e `pip install boto3`).
Sem isso, o app usa só a comparação lado a lado, a olho. Rosto é dado biométrico (sensível na LGPD):
nada é guardado no serviço; cada comparação manda as duas fotos e recebe só a semelhança.
"""
import asyncio
import os


def disponivel() -> bool:
    if os.getenv("RECONHECIMENTO_FACIAL", "").lower() != "aws":
        return False
    if not (os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY")):
        return False
    try:
        import boto3  # noqa: F401
    except ImportError:
        return False
    return True


def _comparar_aws(foto: bytes, outras: list[tuple[str, bytes]]) -> dict[str, float]:
    import boto3
    cli = boto3.client("rekognition", region_name=os.getenv("AWS_REGION", "us-east-1"))
    res = {}
    for pid, img in outras:
        try:
            r = cli.compare_faces(SourceImage={"Bytes": foto}, TargetImage={"Bytes": img}, SimilarityThreshold=0)
            res[pid] = round(max((m["Similarity"] for m in r.get("FaceMatches", [])), default=0.0), 1)
        except Exception:
            res[pid] = None
    return res


async def comparar(foto: bytes, outras: list[tuple[str, bytes]]) -> dict[str, float | None]:
    """Semelhança (0 a 100) da foto nova com cada foto cadastrada."""
    return await asyncio.to_thread(_comparar_aws, foto, outras)
