# Modelos do reconhecimento de rostos

Usados por `app/rostos.py` com o OpenCV (`opencv-python-headless`). Rodam no próprio servidor, sem placa de vídeo e sem conta externa.

| Arquivo | O que faz | Origem | Licença |
|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | acha os rostos (YuNet) | OpenCV Zoo | MIT |
| `face_recognition_sface_2021dec.onnx` | gera a assinatura de 128 números do rosto (SFace) | OpenCV Zoo | Apache 2.0 |

Fonte: https://github.com/opencv/opencv_zoo (pastas `models/face_detection_yunet` e `models/face_recognition_sface`).

SHA-256:
- `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` face_detection_yunet_2023mar.onnx
- `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` face_recognition_sface_2021dec.onnx

As fotos de `tests/imagens/` (astronaut, camera, coffee) vêm do scikit-image e são de domínio público.
