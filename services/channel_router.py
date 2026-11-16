import os
from pathlib import Path

from dotenv import load_dotenv

# Carrega o .env antes de ler CANAL_PC (este módulo pode ser importado
# antes do load_dotenv() do bot).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

CANAL_TESTE = 1565001094759714988


def _canal_env(nome):
    valor = os.getenv(nome, "").strip()

    return int(valor) if valor.isdigit() else None


CANAIS = {
    "monitor": 1565061780512964798,
    "acessorios": 1565061941175525507,
    "action_figures": 1565061993919021176,
    "processador": 1568785275931594852,
    "placa_mae": 1568784917473656944,
    "ram": 1568784983139680306,
    "placa_video": 1568785181492641833,
    "fonte": 1568785436787085332,
    "ssd_hd": 1568785742103183500,

    # Novas categorias
    "cooler": 1569121306069303317,
    "gabinete": 1569121326034321519,
    "outros": 1565001094759714988,

    # PCs completos. CANAL_PC no .env sobrescreve este ID.
    "pc": _canal_env("CANAL_PC") or 1569455971619569684,
}


def categoria_interna(categoria):
    """Normaliza a categoria do classificador para a chave de CANAIS."""

    categoria = str(categoria or "outros").lower().strip()

    mapa_categorias = {
        # Categorias internas
        "monitor": "monitor",
        "acessorios": "acessorios",
        "action_figures": "action_figures",
        "processador": "processador",
        "placa_mae": "placa_mae",
        "ram": "ram",
        "placa_video": "placa_video",
        "fonte": "fonte",
        "ssd_hd": "ssd_hd",
        "cooler": "cooler",
        "gabinete": "gabinete",
        "outros": "outros",

        # Monitores
        "monitores": "monitor",

        # Acessórios
        "mouse": "acessorios",
        "teclado": "acessorios",
        "headset": "acessorios",
        "fone": "acessorios",
        "microfone": "acessorios",
        "webcam": "acessorios",
        "mousepad": "acessorios",

        # Action Figures
        "action figure": "action_figures",
        "action figures": "action_figures",

        # Processadores
        "processadores": "processador",
        "cpu": "processador",

        # Placas-mãe
        "placa mae": "placa_mae",
        "placa mãe": "placa_mae",
        "placa-mãe": "placa_mae",
        "motherboard": "placa_mae",

        # Memória
        "memoria ram": "ram",
        "memória ram": "ram",

        # Placas de vídeo
        "placa de video": "placa_video",
        "placa de vídeo": "placa_video",
        "gpu": "placa_video",
        "rtx": "placa_video",

        # Fontes
        "psu": "fonte",
        "power supply": "fonte",

        # Armazenamento
        "ssd": "ssd_hd",
        "hd": "ssd_hd",
        "nvme": "ssd_hd",

        # Refrigeração
        "water cooler": "cooler",
        "watercooler": "cooler",
        "air cooler": "cooler",
        "fan": "cooler",
        "fans": "cooler",
        "ventoinha": "cooler",

        # PCs completos
        "pc": "pc",
        "pcs": "pc",
        "computador": "pc",

        # Gabinetes
        "case": "gabinete",
        "gabinete gamer": "gabinete",

        # Cadeiras ficam em outros
        "cadeira": "outros",
        "cadeira gamer": "outros",
        "cadeira escritorio": "outros"
    }

    interna = mapa_categorias.get(categoria)

    if interna is None:
        print(
            f"⚠️ Categoria desconhecida: {categoria}. "
            "Enviando para #outros."
        )

        interna = "outros"

    return interna


def escolher_canal(categoria):
    """Canal padrão (IDs fixos acima) para a categoria."""

    interna = categoria_interna(categoria)
    canal_id = CANAIS[interna]

    print(
        f"🧭 Roteamento: "
        f"{categoria} -> {interna} -> {canal_id}"
    )

    return canal_id


def _guild_do_canal(bot, canal_id):
    canal = bot.get_channel(canal_id) if bot else None
    guild = getattr(canal, "guild", None)

    return guild.id if guild else None


def escolher_destinos(bot, categoria):
    """
    Lista de (guild_id, canal_id) onde a oferta deve ser publicada:
    um canal por servidor.

      - Servidores configurados com /canal usam o canal da categoria ou,
        na falta dele, o canal 'padrao' (sem nenhum dos dois: não recebem).
      - Os IDs fixos de CANAIS valem para o servidor deles enquanto esse
        servidor não tiver configuração própria.
    """

    # Import local: evita import circular database <-> services.
    from database import listar_canais_servidor

    interna = categoria_interna(categoria)

    try:
        por_servidor = listar_canais_servidor()

    except Exception as erro:
        print(f"⚠️ Canais por servidor indisponíveis: {erro}")
        por_servidor = {}

    destinos = []

    for guild_id, canais in por_servidor.items():
        canal_id = canais.get(interna) or canais.get("padrao")

        if canal_id:
            destinos.append((guild_id, canal_id))

    canal_fixo = CANAIS.get(interna)

    if canal_fixo:
        guild_fixo = _guild_do_canal(bot, canal_fixo)

        if guild_fixo not in por_servidor:
            destinos.append((guild_fixo, canal_fixo))

    print(
        f"🧭 Roteamento: {categoria} -> {interna} -> "
        + (", ".join(f"{g}:{c}" for g, c in destinos) or "nenhum canal")
    )

    return destinos