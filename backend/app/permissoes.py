"""Catálogo de permissões e perfis padrão.

Cada tela/rotina do app tem uma chave de permissão. Novas etapas acrescentam
chaves aqui. O perfil Administrador sempre tem todas as permissões.
"""

PERMISSOES: dict[str, str] = {
    "funcionarios": "Cadastro de funcionários",
    "acessos": "Aprovar acesso de contas novas",
    "perfis": "Perfis e permissões",
    "mercadinhos": "Cadastro de mercadinhos",
    "parametros": "Parâmetros",
    "auditoria": "Registro de auditoria",
    "ordem_menu": "Ordem do menu (grupos e ordem dos links, vale para todos)",
    "planograma": "Importar planograma (lista do mercadinho e estoque central)",
    "estoque_central": "Estoque central",
    "lista_compra": "Lista de compra (gerar e consultar)",
    "compras": "Comprar no mercado (lista compartilhada)",
    "separacao": "Separação e envio do estoque central",
    "recebimento": "Recebimento no mercadinho",
    "recebimento_central": "Recebimento estoque central (conferir compras e digitar a validade)",
    "validade": "Validade e transferências",
    "acerto_estoque": "Levantamento de quebras (estoque central)",
    "critica_perdas": "Crítica de quebra e divergência",
    "pessoas": "Pessoas e orçamento (quem levou sem pagar)",
    "cobranca": "Cobrança e pagamentos pendentes",
    "ocorrencias": "Ocorrências e reconhecimento de reincidentes",
    "base_perdas": "Base de perdas (produtos levados nas ocorrências até a dívida ser quitada)",
    "sindicos": "Síndicos: cadastro, envios pelo WhatsApp e acompanhamento das respostas",
}

PERFIL_ADMIN = "administrador"

PERFIS_PADRAO = [
    {"_id": PERFIL_ADMIN, "nome": "Administrador", "permissoes": list(PERMISSOES), "fixo": True},
    {"_id": "operador_mercadinho", "nome": "Operador de mercadinho", "permissoes": [], "fixo": False},
    # 06/12/2026: os perfis Comprador e Operador do estoque central deixaram de existir
]

PERFIS_EXCLUIDOS = ["comprador", "operador_central"]
