"""
Camada de afiliados usada pelo pipeline para TODAS as lojas e TODOS os
servidores do Discord.

Cada servidor pode cadastrar o seu próprio link de afiliado para cada loja
(comando /afiliado). Na hora de publicar, o link é gerado a partir da URL
original do produto, então funciona para qualquer produto da loja.

Ordem de prioridade do link publicado num servidor:
  1. modelo cadastrado pelo servidor para a loja (/afiliado definir);
  2. link padrão do dono do bot (.env ou portal do Mercado Livre);
  3. URL original do produto.

Formatos de modelo aceitos (por servidor ou no .env):
  - Modelo de URL com marcadores, ex. deeplink de rede de afiliados:
      https://rede.exemplo/deeplink?id=SEU_ID&u={url_codificada}
    Marcadores: {url}, {url_codificada}, {caminho} (path + query da URL
    original, ex. p/abc/123/), {id} (id do produto, ex. ASIN).
  - Parâmetros a acrescentar na URL original:
      tag=seu-id-20                       (Amazon)
      matt_word=seu_nick&matt_tool=123    (Mercado Livre)
    Parâmetros com o mesmo nome já presentes na URL são substituídos.
  - Só o ID (atalho):
      Amazon: "seu-id-20"  -> tag=seu-id-20
      Mercado Livre: "seu_nick" -> matt_word=seu_nick

Configuração padrão do dono do bot (.env):
  AMAZON_ASSOCIATE_TAG=seu-id-20
  AFILIADO_TEMPLATE_<LOJA>=<modelo>   (LOJA = KABUM, PICHAU, TERABYTE,
                                        MAGALU, MERCADOLIVRE, AMAZON...)
  Sem modelo para o Mercado Livre, o padrão usa a fila do portal
  (services/afiliados_conversor.py).
"""

import hashlib
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

from dotenv import load_dotenv

from services.afiliados_db import (
    adicionar_url,
    buscar_modelo_servidor,
    buscar_url_afiliada,
    inicializar_banco,
    marcar_convertido,
)


load_dotenv(Path(__file__).resolve().parent.parent / ".env")


# Lojas conhecidas: chave -> nome exibido (usado nos comandos).
LOJAS = {
    "KABUM": "KaBuM!",
    "MERCADOLIVRE": "Mercado Livre",
    "PICHAU": "Pichau",
    "TERABYTE": "Terabyte",
    "MAGALU": "Magalu",
    "AMAZON": "Amazon",
}

# Atalho "só o ID" -> nome do parâmetro da loja.
PARAMETRO_ATALHO = {
    "AMAZON": "tag",
    "MERCADOLIVRE": "matt_word",
}

MARCADORES = ("{url}", "{url_codificada}", "{caminho}", "{id}")


def chave_loja(loja):
    """'KaBuM!' -> 'KABUM'; 'Mercado Livre' -> 'MERCADOLIVRE'."""

    return re.sub(r"[^A-Z0-9]", "", str(loja).upper())


def item_id_estavel(loja, url):
    """Identificador estável do produto (ASIN, id da loja ou hash da URL)."""

    for padrao in (
        r"/(?:dp|gp/product)/([A-Z0-9]{10})",   # Amazon
        r"(MLB-?\d{6,})",                        # Mercado Livre
        r"/produto/(\d+)",                       # KaBuM!, Terabyte
        r"/p/([a-z0-9]{6,})/?",                  # Magalu
    ):
        achado = re.search(padrao, url)

        if achado:
            return achado.group(1).replace("-", "")

    return hashlib.sha1(url.split("?")[0].encode()).hexdigest()[:16]


# ============================================================
# CONVERSÃO GENÉRICA POR MODELO
# ============================================================

def validar_modelo(loja, modelo):
    """Retorna None se o modelo é válido, ou a mensagem de erro."""

    modelo = (modelo or "").strip()

    if not modelo:
        return "o modelo está vazio"

    if any(m in modelo for m in MARCADORES):
        if not re.match(r"https?://", modelo):
            return "modelos com marcadores precisam começar com http(s)://"

        return None

    if "=" in modelo:
        if re.match(r"https?://", modelo):
            return (
                "URL sem marcador: use {url} ou {url_codificada} para "
                "indicar onde entra o link do produto"
            )

        return None

    if chave_loja(loja) in PARAMETRO_ATALHO:
        if re.fullmatch(r"[\w.\-]+", modelo):
            return None

        return "ID inválido (use letras, números, '-', '_' ou '.')"

    return (
        "para esta loja informe um modelo de URL com {url} / "
        "{url_codificada} ou parâmetros no formato chave=valor"
    )


def _acrescentar_parametros(url, parametros):
    partes = urlparse(url)

    novos = parse_qsl(parametros.lstrip("?&"), keep_blank_values=True)
    nomes = {k for k, _ in novos}

    consulta = [
        (k, v)
        for k, v in parse_qsl(partes.query, keep_blank_values=True)
        if k not in nomes
    ] + novos

    return urlunparse(partes._replace(query=urlencode(consulta)))


def converter_com_modelo(loja, url, modelo):
    """Aplica o modelo de afiliado à URL de qualquer produto da loja."""

    modelo = (modelo or "").strip()

    if not modelo or not url:
        return None

    if any(m in modelo for m in MARCADORES):
        partes = urlparse(url)
        caminho = partes.path.lstrip("/")

        if partes.query:
            caminho += "?" + partes.query

        return (
            modelo.replace("{url_codificada}", quote(url, safe=""))
            .replace("{url}", url)
            .replace("{caminho}", caminho)
            .replace("{id}", item_id_estavel(loja, url))
        )

    if "=" not in modelo:
        parametro = PARAMETRO_ATALHO.get(chave_loja(loja))

        if not parametro:
            return None

        modelo = f"{parametro}={modelo}"

    return _acrescentar_parametros(url, modelo)


# ============================================================
# PADRÃO DO DONO DO BOT (.env)
# ============================================================

def modelo_padrao(loja):
    chave = chave_loja(loja)

    modelo = os.getenv(f"AFILIADO_TEMPLATE_{chave}")

    if not modelo and chave == "AMAZON":
        tag = os.getenv("AMAZON_ASSOCIATE_TAG")
        modelo = f"tag={tag}" if tag else None

    return (modelo or "").strip() or None


def tem_regra(loja):
    """True se a loja converte por URL no padrão (sem portal)."""

    return modelo_padrao(loja) is not None


def converter_por_regra(loja, url):
    """Gera o link afiliado padrão por regra de URL, ou None."""

    return converter_com_modelo(loja, url, modelo_padrao(loja))


def aplicar_afiliado(produto):
    """
    Calcula o link afiliado PADRÃO (do dono do bot). Devolve uma cópia do
    produto com:
      url             -> URL padrão a publicar (afiliada quando disponível)
      url_original    -> URL sem afiliado (chave de histórico)
      url_afiliado    -> link afiliado padrão ou None
      status_afiliado -> 'convertido' | 'pendente' | 'sem_afiliado'
      item_id         -> id estável do produto

    O link de cada servidor é resolvido depois, com link_para_servidor().
    """

    produto = dict(produto)

    loja = produto["loja"]
    url_original = produto.get("url_original") or produto["url"]
    item_id = produto.get("item_id") or item_id_estavel(loja, url_original)

    produto["url_original"] = url_original
    produto["item_id"] = item_id

    url_afiliado = None

    try:
        inicializar_banco()

        regra = tem_regra(loja)
        ml = chave_loja(loja) == "MERCADOLIVRE"

        if not regra and not ml:
            produto.update(
                url=url_original,
                url_afiliado=None,
                status_afiliado="sem_afiliado",
            )
            return produto

        if regra:
            # Regra por URL é determinística: sempre recalcula, assim uma
            # mudança no .env vale também para produtos já vistos.
            url_afiliado = converter_por_regra(loja, url_original)

            if url_afiliado:
                adicionar_url(loja, item_id, url_original)
                marcar_convertido(loja, item_id, url_afiliado)

        else:
            adicionar_url(loja, item_id, url_original)
            url_afiliado = buscar_url_afiliada(loja, item_id)

    except Exception as erro:
        print(f"⚠️ Afiliados indisponíveis para {loja}: {erro}")
        url_afiliado = None

    if url_afiliado:
        produto.update(
            url=url_afiliado,
            url_afiliado=url_afiliado,
            status_afiliado="convertido",
        )

    else:
        produto.update(
            url=url_original,
            url_afiliado=None,
            status_afiliado="pendente",
        )

    return produto


# ============================================================
# LINK POR SERVIDOR
# ============================================================

def link_para_servidor(loja, url_original, guild_id, url_padrao=None):
    """
    Link a publicar no servidor `guild_id` para um produto da loja.

    Usa o modelo do servidor quando existir; senão o link padrão
    (url_padrao) ou a URL original.
    """

    if guild_id is not None:
        try:
            modelo = buscar_modelo_servidor(guild_id, chave_loja(loja))

        except Exception as erro:
            print(f"⚠️ Afiliado do servidor {guild_id} indisponível: {erro}")
            modelo = None

        if modelo:
            link = converter_com_modelo(loja, url_original, modelo)

            if link:
                return link

    return url_padrao or url_original


def produto_para_servidor(produto, guild_id):
    """Cópia do produto/oferta com a url do servidor `guild_id`."""

    produto = dict(produto)
    url_original = produto.get("url_original") or produto["url"]

    produto["url"] = link_para_servidor(
        produto["loja"],
        url_original,
        guild_id,
        url_padrao=produto.get("url_afiliado"),
    )

    return produto
