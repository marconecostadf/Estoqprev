"""Reconhecimento de rostos no próprio servidor (sem conta externa).

Usa dois modelos gratuitos do OpenCV, que ficam em backend/modelos/:
  - YuNet: acha os rostos na foto ou no quadro do vídeo;
  - SFace: transforma cada rosto numa "assinatura" (128 números). Duas assinaturas parecidas = mesma pessoa.

Regras combinadas com o Marcone (02/12/2026):
  - o sistema só SUGERE ("parece ser a Pessoa #12, 92%") a partir da semelhança mínima dos Parâmetros (padrão 75%);
    quem confirma é sempre o usuário;
  - a comparação é só com as pessoas do mesmo mercadinho.

A semelhança em % é uma escala sobre o cosseno do SFace: o limite recomendado pelos autores do modelo para
"mesma pessoa" (0,363) vale 75%; 0,80 ou mais vale 100%.

Rosto é dado biométrico (sensível na LGPD): a assinatura fica só no banco do app e é apagada com as fotos.
"""
import asyncio
import os
import tempfile
import threading
from pathlib import Path

MODELOS = Path(__file__).resolve().parent.parent / "modelos"
DETECTOR = MODELOS / "face_detection_yunet_2023mar.onnx"
RECONHECEDOR = MODELOS / "face_recognition_sface_2021dec.onnx"

CONFIANCA_MINIMA = 0.8      # do detector: abaixo disso não é rosto
LADO_MINIMO = 20            # rosto menor que 20 px não dá assinatura confiável
MESMA_PESSOA_NA_OCORRENCIA = 0.45  # junta rostos da mesma ocorrência (fotos e quadros) num só
QUADROS_VIDEO = 12          # quadros espalhados pelo vídeo
LADO_MAXIMO_IMAGEM = 1600   # imagens maiores são reduzidas antes de procurar rostos
RECORTE_LADO_MINIMO = 360   # recorte menor que isso é ampliado (fica nítido na tela de até 420 px)
RECORTE_LADO_MAXIMO = 480   # recorte maior é reduzido (arquivo leve)

_trava = threading.Lock()
_detector = None
_reconhecedor = None


def _carregar():
    global _detector, _reconhecedor
    if _reconhecedor is None:
        import cv2
        _detector = cv2.FaceDetectorYN.create(str(DETECTOR), "", (320, 320), CONFIANCA_MINIMA)
        _reconhecedor = cv2.FaceRecognizerSF.create(str(RECONHECEDOR), "")
    return _detector, _reconhecedor


def disponivel() -> bool:
    """Liga por padrão. Desliga com RECONHECIMENTO_FACIAL=nao no .env (ou se faltar o OpenCV/modelos)."""
    if os.getenv("RECONHECIMENTO_FACIAL", "").lower() in ("nao", "não", "off", "0", "false"):
        return False
    try:
        with _trava:
            _carregar()
        return True
    except Exception:
        return False


def semelhanca(cosseno: float) -> int:
    """Cosseno do SFace -> 0 a 100%. 0,363 (limite do modelo) = 75%; 0,80 = 100%."""
    pontos = ((0.0, 0.0), (0.363, 75.0), (0.8, 100.0))
    if cosseno <= 0:
        return 0
    if cosseno >= pontos[-1][0]:
        return 100
    for (x0, y0), (x1, y1) in zip(pontos, pontos[1:]):
        if cosseno <= x1:
            return int(round(y0 + (cosseno - x0) * (y1 - y0) / (x1 - x0)))
    return 100


def parecido(vetores_a: list, vetores_b: list) -> float:
    """Maior cosseno entre duas listas de assinaturas (0 se alguma estiver vazia)."""
    return max((_cosseno(a, b) for a in vetores_a for b in vetores_b), default=0.0)


def _cosseno(a, b) -> float:
    import numpy as np
    a, b = np.asarray(a, dtype="float32"), np.asarray(b, dtype="float32")
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    return float(np.dot(a, b) / (na * nb)) if na and nb else 0.0


def comparar(vetor, outros: list) -> int:
    """Maior semelhança (%) entre uma assinatura e as assinaturas de uma pessoa."""
    return max((semelhanca(_cosseno(vetor, o)) for o in outros), default=0)


# ---------- extração (roda numa thread: o OpenCV é síncrono) ----------

def _reduzir(img):
    """Imagem menor para procurar rostos e o fator usado (1 = sem redução)."""
    import cv2
    h, w = img.shape[:2]
    lado = max(h, w)
    if lado > LADO_MAXIMO_IMAGEM:
        f = LADO_MAXIMO_IMAGEM / lado
        return cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA), f
    return img, 1.0


def _melhorar(rec):
    """Amplia o rosto pequeno sem inventar traços (13/12/2026): tira o ruído e os blocos do JPEG da câmera,
    amplia com Lanczos até RECORTE_LADO_MINIMO e dá uma nitidez leve. Recorte grande só é reduzido."""
    import cv2
    lado = max(rec.shape[:2])
    if lado > RECORTE_LADO_MAXIMO:
        f = RECORTE_LADO_MAXIMO / lado
        return cv2.resize(rec, (max(1, int(rec.shape[1] * f)), max(1, int(rec.shape[0] * f))), interpolation=cv2.INTER_AREA)
    if lado >= RECORTE_LADO_MINIMO:
        return rec
    rec = cv2.fastNlMeansDenoisingColored(rec, None, 4, 4, 5, 15)
    f = RECORTE_LADO_MINIMO / lado
    rec = cv2.resize(rec, (max(1, round(rec.shape[1] * f)), max(1, round(rec.shape[0] * f))), interpolation=cv2.INTER_LANCZOS4)
    borrada = cv2.GaussianBlur(rec, (0, 0), 1.2)
    return cv2.addWeighted(rec, 1.6, borrada, -0.6, 0)


def _recorte_jpeg(img, caixa) -> bytes:
    """Rosto com uma margem, tirado da imagem ORIGINAL (não da reduzida) e melhorado para a tela."""
    import cv2
    h, w = img.shape[:2]
    x, y, cw, ch = (int(round(v)) for v in caixa)
    m = int(max(cw, ch) * 0.35)
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(w, x + cw + m), min(h, y + ch + m)
    rec = _melhorar(img[y0:y1, x0:x1])
    return cv2.imencode(".jpg", rec, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def _rostos_da_imagem(original) -> list[dict]:
    img, fator = _reduzir(original)
    h, w = img.shape[:2]
    with _trava:
        det, rec = _carregar()
        det.setInputSize((w, h))
        _, faces = det.detect(img)
        if faces is None:
            return []
        achados = []
        for f in faces:
            caixa = [float(v) for v in f[:4]]
            if min(caixa[2], caixa[3]) < LADO_MINIMO:
                continue
            vetor = rec.feature(rec.alignCrop(img, f)).flatten()
            achados.append({"vetor": [round(float(v), 6) for v in vetor], "confianca": float(f[-1]),
                            "area": caixa[2] * caixa[3], "img": original, "caixa": [v / fator for v in caixa]})
    return achados


def _decodificar_imagem(dados: bytes):
    import cv2
    import numpy as np
    return cv2.imdecode(np.frombuffer(dados, dtype="uint8"), cv2.IMREAD_COLOR)


def _quadros_do_video(dados: bytes) -> list:
    import cv2
    quadros = []
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as t:
        t.write(dados)
        caminho = t.name
    try:
        cap = cv2.VideoCapture(caminho)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        posicoes = [int(total * (i + 0.5) / QUADROS_VIDEO) for i in range(QUADROS_VIDEO)] if total > 0 else []
        for p in posicoes:
            cap.set(cv2.CAP_PROP_POS_FRAMES, p)
            ok, q = cap.read()
            if ok and q is not None:
                quadros.append(q)
        if not posicoes:  # sem contagem de quadros: lê em sequência, pulando
            i = 0
            while len(quadros) < QUADROS_VIDEO:
                ok, q = cap.read()
                if not ok:
                    break
                if i % 15 == 0:
                    quadros.append(q)
                i += 1
        cap.release()
    finally:
        os.unlink(caminho)
    return quadros


def _agrupar(achados: list[dict]) -> list[dict]:
    """Junta os rostos da mesma pessoa (várias fotos/quadros) e fica com o melhor de cada grupo."""
    grupos: list[list[dict]] = []
    for a in sorted(achados, key=lambda a: -a["confianca"] * a["area"]):
        for g in grupos:
            if _cosseno(a["vetor"], g[0]["vetor"]) >= MESMA_PESSOA_NA_OCORRENCIA:
                g.append(a)
                break
        else:
            grupos.append([a])
    saida = []
    for g in grupos:
        melhor = g[0]
        saida.append({"vetores": [x["vetor"] for x in g[:5]], "vezes": len(g),
                      "recorte": _recorte_jpeg(melhor["img"], melhor["caixa"])})
    saida.sort(key=lambda s: -s["vezes"])
    return saida


def _extrair(arquivos: list[tuple[bytes, str]]) -> list[dict]:
    achados = []
    for dados, tipo in arquivos:
        try:
            imagens = [_decodificar_imagem(dados)] if tipo == "foto" else _quadros_do_video(dados)
        except Exception:
            continue
        for img in imagens:
            if img is not None:
                achados.extend(_rostos_da_imagem(img))
    return _agrupar(achados)


async def extrair(arquivos: list[tuple[bytes, str]]) -> list[dict]:
    """Rostos de várias fotos/vídeos: [{vetores, vezes, recorte (jpeg)}], quem aparece mais primeiro."""
    if not disponivel():
        return []
    return await asyncio.to_thread(_extrair, arquivos)


async def assinatura_da_foto(dados: bytes) -> list[float] | None:
    """Assinatura do maior rosto de uma foto (para quem foi cadastrado pela tela de Pessoas)."""
    if not disponivel():
        return None

    def _uma():
        img = _decodificar_imagem(dados)
        if img is None:
            return None
        achados = _rostos_da_imagem(img)
        return max(achados, key=lambda a: a["area"])["vetor"] if achados else None
    return await asyncio.to_thread(_uma)
