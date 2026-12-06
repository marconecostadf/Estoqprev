"""Estoque crítico e ideal do central, base de níveis por mercadinho, aviso de segunda e push (05/12/2026)."""
import struct
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app import avisos, webpush
from app.config import settings
from app.routers import push as push_router

from . import touchpay
from .test_planograma import COCA, AGUA, enviar, mercs  # noqa: F401

FUSO = ZoneInfo(settings.fuso)


async def produto_central(db, codigo, nome, saldo, critico=0, ideal=0):
    await db.produtos_central.insert_one({"_id": f"pc-{codigo}", "produto_codigo": codigo, "nome": nome, "ativo": True,
                                          "estoque_critico": critico, "estoque_ideal": ideal, "is_test": True})
    await db.produtos.insert_one({"_id": f"p-{codigo}", "codigo": codigo, "nome": nome, "preco_venda": 10.0, "is_test": True})
    if saldo:
        await db.lotes_central.insert_one({"_id": f"l-{codigo}", "produto_codigo": codigo, "produto_nome": nome,
                                           "validade": None, "quantidade": saldo, "custo_unitario": 5.0, "is_test": True})


async def test_planograma_monta_base_por_mercadinho_e_sugestao_soma_os_ativos(client, admin, mercs, db):  # noqa: F811
    a, b = mercs["TESTE A"], mercs["TESTE B"]
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA, AGUA]), a)
    await enviar(client, admin, "confirmar", touchpay.planograma([COCA]), b)
    n = await db.niveis_mercadinho.find_one({"_id": f"{a}:{COCA[0]}"})
    assert (n["minimo_critico"], n["capacidade_mola"], n["nivel_par"]) == (1, 0, 5)
    await db.produtos_central.update_one({"produto_codigo": COCA[0]}, {"$set": {"ativo": True, "nome": COCA[1]}}, upsert=True)
    lista = {i["produto_codigo"]: i for i in (await client.get("/api/central/niveis", headers=admin)).json()}
    coca = lista[COCA[0]]
    assert (coca["sugestao_critico"], coca["sugestao_ideal"], coca["mercadinhos"]) == (2, 10, 2)  # mola 0: usa o nível de par
    # fechou um mercadinho: a sugestão acompanha
    await db.mercadinhos.update_one({"_id": b}, {"$set": {"ativo": False}})
    coca = {i["produto_codigo"]: i for i in (await client.get("/api/central/niveis", headers=admin)).json()}[COCA[0]]
    assert (coca["sugestao_critico"], coca["mercadinhos"]) == (1, 1)
    # Limpar base não apaga a base de níveis
    await client.post("/api/planograma/limpar-base", headers=admin, json={"confirmacao": "LIMPAR"})
    assert await db.niveis_mercadinho.count_documents({}) == 3


async def test_niveis_e_compra_automatica_do_central_na_lista(client, admin, db, criar_funcionario):
    await produto_central(db, "8001", "TESTE Detergente", saldo=3)
    await produto_central(db, "8002", "TESTE Esponja", saldo=0, critico=0, ideal=0)   # crítico zero: não entra
    await produto_central(db, "8003", "TESTE Sabão", saldo=9, critico=5, ideal=12)    # acima do crítico
    r = await client.put("/api/central/niveis/8001", headers=admin, json={"estoque_critico": 5, "estoque_ideal": 5})
    assert r.status_code == 422
    r = await client.put("/api/central/niveis/8001", headers=admin, json={"estoque_critico": 5, "estoque_ideal": 20})
    assert r.status_code == 200, r.text
    assert (await client.put("/api/central/niveis/999", headers=admin, json={"estoque_critico": 1, "estoque_ideal": 2})).status_code == 404
    nec = (await client.get("/api/central/niveis/necessidade", headers=admin)).json()
    assert [(n["produto_codigo"], n["saldo"], n["comprar"]) for n in nec] == [("8001", 3, 17)]
    res = (await client.post("/api/lista-compra/gerar", headers=admin)).json()
    assert res["geracao"]["resumo"]["produtos_estoque_critico_central"] == 1
    itens = (await client.get("/api/compras/lista", headers=admin)).json()["itens"]
    central = [i for i in itens if i.get("destino") == "central"]
    assert [(i["produto_codigo"], i["quantidade"], i["origem"]) for i in central] == [("8001", 17, "estoque_critico")]
    assert central[0]["preco_compra"]  # preço de compra calculado pelo percentual
    # gerar de novo não duplica
    await client.post("/api/lista-compra/gerar", headers=admin)
    assert await db.itens_compra.count_documents({"ativa": True, "destino": "central"}) == 1
    d = (await client.get("/api/dashboard", headers=admin)).json()
    assert d["abastecer_central"]["unidades"] == 17
    _, h = await criar_funcionario("operador_mercadinho")
    assert (await client.get("/api/central/niveis", headers=h)).status_code == 403


async def test_aviso_de_segunda_uma_vez_por_semana(admin, db, monkeypatch):
    await produto_central(db, "8001", "TESTE Detergente", saldo=1, critico=4, ideal=10)
    enviados = []

    async def falso(titulo, texto, link="/"):
        enviados.append((titulo, texto, link))
        return 1
    monkeypatch.setattr(push_router, "avisar_administradores", falso)
    domingo = datetime(2026, 12, 6, 9, 0, tzinfo=FUSO)
    segunda_cedo = datetime(2026, 12, 7, 6, 59, tzinfo=FUSO)
    segunda = datetime(2026, 12, 7, 7, 5, tzinfo=FUSO)
    assert await avisos.aviso_semanal(domingo) is None
    assert await avisos.aviso_semanal(segunda_cedo) is None
    aviso = await avisos.aviso_semanal(segunda)
    assert aviso["produtos"] == 1 and aviso["unidades"] == 9 and aviso["push_enviados"] == 1
    assert enviados == [("Abastecer o estoque central", "1 produto(s) no estoque crítico ou abaixo: comprar 9 un até o estoque ideal.", "/compras")]
    assert await db.itens_compra.count_documents({"ativa": True, "destino": "central", "produto_codigo": "8001"}) == 1
    assert await avisos.aviso_semanal(datetime(2026, 12, 7, 15, 0, tzinfo=FUSO)) is None  # mesma semana
    assert len(enviados) == 1


def test_push_cifrado_e_decifravel_pelo_navegador():
    navegador = ec.generate_private_key(ec.SECP256R1())
    p256dh = webpush.b64e(webpush._publica_bytes(navegador.public_key()))
    auth = webpush.b64e(b"0123456789abcdef")
    corpo = webpush.cifrar(b'{"titulo":"oi"}', p256dh, auth)
    # o que o navegador faz (RFC 8291)
    salt, rs, idlen = corpo[:16], struct.unpack("!L", corpo[16:20])[0], corpo[20]
    as_pub, cifrado = corpo[21:21 + idlen], corpo[21 + idlen:]
    assert rs == 4096 and idlen == 65
    ecdh = navegador.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ua_pub = webpush.b64d(p256dh)
    ikm = webpush._hmac(webpush._hmac(webpush.b64d(auth), ecdh), b"WebPush: info\x00" + ua_pub + as_pub + b"\x01")
    prk = webpush._hmac(salt, ikm)
    cek = webpush._hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = webpush._hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    assert AESGCM(cek).decrypt(nonce, cifrado, None) == b'{"titulo":"oi"}\x02'


def test_vapid_assina_com_a_chave_do_servidor(monkeypatch):
    import jwt
    pub, priv = webpush.gerar_chaves()
    monkeypatch.setattr(settings, "vapid_publica", pub)
    monkeypatch.setattr(settings, "vapid_privada", priv)
    cab = webpush._vapid("https://fcm.googleapis.com/fcm/send/abc")
    token = cab.split("t=")[1].split(",")[0]
    chave = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), webpush.b64d(pub))
    assert jwt.decode(token, chave, algorithms=["ES256"], audience="https://fcm.googleapis.com")["sub"].startswith("mailto:")
    assert cab.endswith(f"k={pub}")


async def test_inscricao_de_push(client, admin, db, monkeypatch):
    r = await client.get("/api/push/chave", headers=admin)
    assert r.status_code == 200
    corpo = {"endpoint": "https://push.exemplo/abc", "keys": {"p256dh": "x", "auth": "y"}}
    assert (await client.post("/api/push/inscricao", headers=admin, json=corpo)).status_code == 201
    assert (await client.post("/api/push/inscricao", headers=admin, json=corpo)).status_code == 201  # sem duplicar
    assert await db.push_inscricoes.count_documents({}) == 1
    assert (await client.post("/api/push/inscricao", headers=admin, json={**corpo, "endpoint": "http://x"})).status_code == 422
    # envio: inscrição recusada (410) é apagada
    monkeypatch.setattr(settings, "vapid_publica", "a")
    monkeypatch.setattr(settings, "vapid_privada", "b")

    async def enviar_falso(inscricao, dados):
        return 410
    monkeypatch.setattr(webpush, "enviar", enviar_falso)
    assert await push_router.avisar_administradores("t", "x") == 0
    assert await db.push_inscricoes.count_documents({}) == 0
    assert (await client.request("DELETE", "/api/push/inscricao", headers=admin, json={"endpoint": "https://push.exemplo/abc"})).status_code == 200
