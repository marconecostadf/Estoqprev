"""Gera o par de chaves VAPID para as notificações push. Rode uma vez e guarde no .env do servidor:

    python -m scripts.gerar_chaves_push
"""
from app.webpush import gerar_chaves

if __name__ == "__main__":
    publica, privada = gerar_chaves()
    print(f"VAPID_CHAVE_PUBLICA={publica}")
    print(f"VAPID_CHAVE_PRIVADA={privada}")
