"""
Configuração por servidor (somente quem tem "Gerenciar servidor"):

  /afiliado definir loja modelo   link de afiliado da loja neste servidor
  /afiliado remover loja          volta a usar o link padrão do bot
  /afiliado listar                mostra os afiliados do servidor
  /afiliado testar loja url       mostra o link gerado para um produto

  /canal definir categoria canal  canal que recebe a categoria
  /canal remover categoria
  /canal listar

Modelos de afiliado aceitos: veja services/afiliados.py.
"""

import discord
from discord import app_commands
from discord.ext import commands

from database import (
    definir_canal_servidor,
    listar_canais_servidor,
    remover_canal_servidor,
)
from services.afiliados import (
    LOJAS,
    converter_com_modelo,
    link_para_servidor,
    modelo_padrao,
    validar_modelo,
)
from services.afiliados_db import (
    definir_modelo_servidor,
    inicializar_banco,
    listar_modelos_servidor,
    remover_modelo_servidor,
)
from services.channel_router import CANAIS


ESCOLHAS_LOJA = [
    app_commands.Choice(name=nome, value=chave)
    for chave, nome in LOJAS.items()
]

CATEGORIAS_CANAL = ["padrao"] + list(CANAIS)

ESCOLHAS_CATEGORIA = [
    app_commands.Choice(
        name="padrao (categorias sem canal próprio)" if c == "padrao" else c,
        value=c,
    )
    for c in CATEGORIAS_CANAL
]

EXEMPLOS = {
    "AMAZON": "seu-id-20  (ou tag=seu-id-20)",
    "MERCADOLIVRE": "matt_word=SEU_NICK&matt_tool=SEU_ID",
    "MAGALU": "https://www.magazinevoce.com.br/magazineSUALOJA/{caminho}",
}

EXEMPLO_REDE = "https://rede.exemplo/deeplink?id=SEU_ID&u={url_codificada}"


def _encurtar(modelo, limite=120):
    return modelo if len(modelo) <= limite else modelo[: limite - 1] + "…"


class ConfigServidor(commands.Cog):
    afiliado = app_commands.Group(
        name="afiliado",
        description="Links de afiliado deste servidor",
        guild_only=True,
        default_permissions=discord.Permissions(manage_guild=True),
    )

    canal = app_commands.Group(
        name="canal",
        description="Canais que recebem as ofertas neste servidor",
        guild_only=True,
        default_permissions=discord.Permissions(manage_guild=True),
    )

    def __init__(self, bot):
        self.bot = bot
        inicializar_banco()

    # --------------------------------------------------------
    # /afiliado
    # --------------------------------------------------------

    @afiliado.command(
        name="definir",
        description="Define o link de afiliado de uma loja neste servidor",
    )
    @app_commands.describe(
        loja="Loja",
        modelo="ID, parâmetros (chave=valor) ou URL com {url_codificada}",
    )
    @app_commands.choices(loja=ESCOLHAS_LOJA)
    async def afiliado_definir(
        self,
        interaction: discord.Interaction,
        loja: app_commands.Choice[str],
        modelo: str,
    ):
        modelo = modelo.strip()
        erro = validar_modelo(loja.value, modelo)

        if erro:
            exemplo = EXEMPLOS.get(loja.value, EXEMPLO_REDE)

            await interaction.response.send_message(
                f"❌ Modelo inválido para **{loja.name}**: {erro}.\n"
                f"Exemplo: `{exemplo}`",
                ephemeral=True,
            )
            return

        definir_modelo_servidor(
            interaction.guild_id, loja.value, modelo, interaction.user.id
        )

        await interaction.response.send_message(
            f"✅ Afiliado da **{loja.name}** salvo para este servidor.\n"
            "Todas as próximas ofertas dessa loja usarão esse link.\n"
            "Use `/afiliado testar` para conferir com um produto.",
            ephemeral=True,
        )

    @afiliado.command(
        name="remover",
        description="Remove o afiliado da loja (volta ao padrão do bot)",
    )
    @app_commands.choices(loja=ESCOLHAS_LOJA)
    async def afiliado_remover(
        self,
        interaction: discord.Interaction,
        loja: app_commands.Choice[str],
    ):
        removido = remover_modelo_servidor(interaction.guild_id, loja.value)

        await interaction.response.send_message(
            f"🗑️ Afiliado da **{loja.name}** removido deste servidor."
            if removido
            else f"Este servidor não tinha afiliado da **{loja.name}**.",
            ephemeral=True,
        )

    @afiliado.command(
        name="listar", description="Mostra os afiliados deste servidor"
    )
    async def afiliado_listar(self, interaction: discord.Interaction):
        proprios = {
            m["loja"]: m["modelo"]
            for m in listar_modelos_servidor(interaction.guild_id)
        }

        linhas = []

        for chave, nome in LOJAS.items():
            if chave in proprios:
                linhas.append(
                    f"✅ **{nome}**: `{_encurtar(proprios[chave])}`"
                )

            elif modelo_padrao(chave) or chave == "MERCADOLIVRE":
                linhas.append(f"↩️ **{nome}**: link padrão do bot")

            else:
                linhas.append(f"➖ **{nome}**: sem afiliado (link original)")

        await interaction.response.send_message(
            "🔗 **Afiliados deste servidor**\n" + "\n".join(linhas),
            ephemeral=True,
        )

    @afiliado.command(
        name="testar",
        description="Mostra o link que seria publicado para um produto",
    )
    @app_commands.describe(loja="Loja", url="URL de um produto da loja")
    @app_commands.choices(loja=ESCOLHAS_LOJA)
    async def afiliado_testar(
        self,
        interaction: discord.Interaction,
        loja: app_commands.Choice[str],
        url: str,
    ):
        url = url.strip()

        if not url.startswith(("http://", "https://")):
            await interaction.response.send_message(
                "❌ Informe a URL completa do produto (https://...).",
                ephemeral=True,
            )
            return

        padrao = converter_com_modelo(
            loja.value, url, modelo_padrao(loja.value)
        )

        link = link_para_servidor(
            loja.value, url, interaction.guild_id, url_padrao=padrao
        )

        if link == url:
            origem = "sem afiliado (link original)"
        elif link == padrao:
            origem = "link padrão do bot"
        else:
            origem = "afiliado deste servidor"

        await interaction.response.send_message(
            f"🔗 **{loja.name}** — {origem}:\n{link}",
            ephemeral=True,
            suppress_embeds=True,
        )

    # --------------------------------------------------------
    # /canal
    # --------------------------------------------------------

    @canal.command(
        name="definir",
        description="Define o canal que recebe uma categoria de ofertas",
    )
    @app_commands.choices(categoria=ESCOLHAS_CATEGORIA)
    async def canal_definir(
        self,
        interaction: discord.Interaction,
        categoria: app_commands.Choice[str],
        canal: discord.TextChannel,
    ):
        permissoes = canal.permissions_for(interaction.guild.me)

        if not (permissoes.send_messages and permissoes.embed_links):
            await interaction.response.send_message(
                f"❌ Preciso de permissão para enviar mensagens e links "
                f"em {canal.mention}.",
                ephemeral=True,
            )
            return

        definir_canal_servidor(interaction.guild_id, categoria.value, canal.id)

        await interaction.response.send_message(
            f"✅ Ofertas de **{categoria.value}** irão para {canal.mention}.",
            ephemeral=True,
        )

    @canal.command(name="remover", description="Remove o canal de uma categoria")
    @app_commands.choices(categoria=ESCOLHAS_CATEGORIA)
    async def canal_remover(
        self,
        interaction: discord.Interaction,
        categoria: app_commands.Choice[str],
    ):
        removido = remover_canal_servidor(
            interaction.guild_id, categoria.value
        )

        await interaction.response.send_message(
            f"🗑️ Canal de **{categoria.value}** removido."
            if removido
            else f"Nenhum canal configurado para **{categoria.value}**.",
            ephemeral=True,
        )

    @canal.command(name="listar", description="Mostra os canais deste servidor")
    async def canal_listar(self, interaction: discord.Interaction):
        canais = listar_canais_servidor(interaction.guild_id)

        if not canais:
            await interaction.response.send_message(
                "Este servidor ainda não tem canais configurados. "
                "Use `/canal definir` (dica: comece pela categoria "
                "**padrao**, que recebe todas as ofertas).",
                ephemeral=True,
            )
            return

        linhas = [
            f"• **{c}** → <#{canais[c]}>"
            for c in CATEGORIAS_CANAL
            if c in canais
        ]

        await interaction.response.send_message(
            "📡 **Canais deste servidor**\n" + "\n".join(linhas),
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(ConfigServidor(bot))
