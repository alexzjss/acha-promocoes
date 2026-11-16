import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from database import criar_banco
from services.afiliados_db import inicializar_banco as criar_banco_afiliados
from services.deal_processor import processar_produto
from services.scheduler import iniciar_scheduler


load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")


intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


@bot.event
async def setup_hook():
    # Registra /melhores, /alerta etc. e sincroniza com o Discord.
    await bot.load_extension("services.comando_melhores")

    # /afiliado e /canal: configuração própria de cada servidor.
    await bot.load_extension("services.comando_config")

    guild_id = os.getenv("DISCORD_GUILD_ID")

    # Sincronização global: os comandos aparecem em todos os servidores
    # onde o bot está (pode levar alguns minutos na primeira vez).
    await bot.tree.sync()

    if guild_id:
        # Cópia no servidor de testes aparece na hora (lá os comandos
        # podem aparecer duplicados enquanto a global propaga).
        guild = discord.Object(id=int(guild_id))
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)


@bot.event
async def on_ready():
    criar_banco()
    criar_banco_afiliados()

    # on_ready pode disparar de novo em reconexões;
    # iniciar_scheduler ignora chamadas repetidas.
    iniciar_scheduler(bot)

    print("------------------------------")
    print("🔥 BOT DE PROMOÇÕES ONLINE!")
    print(f"🤖 Bot: {bot.user}")
    print(f"🆔 ID: {bot.user.id}")
    print("------------------------------")


@bot.command()
async def testar(ctx):
    produto = {
        "nome": "Logitech G502 HERO Gaming Mouse",
        "loja": "Loja de teste",
        "preco_anterior": 399.90,
        "preco_atual": 249.90,
        "url": "https://example.com/produto-002",
        "imagem": None
    }

    resultado = await processar_produto(
        bot,
        produto
    )

    status = resultado["status"]

    if status == "publicada":
        await ctx.send("✅ Oferta de teste publicada.")

    elif status == "duplicada":
        await ctx.send(
            "🛑 Essa oferta já foi publicada nesse preço."
        )

    elif status == "rejeitada":
        oferta = resultado["oferta"]

        await ctx.send(
            f"❌ Oferta rejeitada. "
            f"Score: {oferta['score']}/100"
        )

    elif status == "erro":
        await ctx.send(
            f"❌ Produto inválido: "
            f"{resultado['motivo']}"
        )

    elif status == "erro_envio":
        await ctx.send(
            "❌ Não consegui publicar essa oferta."
        )

    else:
        await ctx.send(
            f"⚠️ Oferta descartada: {status}"
        )


if __name__ == "__main__":
    if TOKEN is None:
        raise ValueError(
            "DISCORD_TOKEN não foi encontrado no arquivo .env"
        )

    bot.run(TOKEN)
