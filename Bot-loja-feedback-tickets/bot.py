import asyncio
import io
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv


load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("infinix-store")
PANEL_STORE = Path(".panel_messages.json")


def get_int(name: str, default: int = 0) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        log.warning("Variavel %s deve ser um numero inteiro. Usando %s.", name, default)
        return default


def get_str(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    token: str
    guild_id: int
    category_tickets_id: int
    support_channel_id: int
    store_channel_id: int
    feedback_channel_id: int
    transcript_channel_id: int
    staff_role_id: int
    support_banner_url: str
    store_banner_url: str
    feedback_banner_url: str
    pix_key: str
    store_catalog_url: str
    update_interval_minutes: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            token=get_str("DISCORD_TOKEN"),
            guild_id=get_int("GUILD_ID"),
            category_tickets_id=get_int("CATEGORY_TICKETS_ID"),
            support_channel_id=get_int("SUPPORT_CHANNEL_ID"),
            store_channel_id=get_int("STORE_CHANNEL_ID"),
            feedback_channel_id=get_int("FEEDBACK_CHANNEL_ID"),
            transcript_channel_id=get_int("TRANSCRIPT_CHANNEL_ID"),
            staff_role_id=get_int("STAFF_ROLE_ID"),
            support_banner_url=get_str("SUPPORT_BANNER_URL", "https://placehold.co/1200x400/png?text=Atendimento"),
            store_banner_url=get_str("STORE_BANNER_URL", "https://placehold.co/1200x400/png?text=Loja"),
            feedback_banner_url=get_str("FEEDBACK_BANNER_URL", "https://placehold.co/1200x400/png?text=Feedback"),
            pix_key=get_str("PIX_KEY", "Configure sua chave Pix no .env"),
            store_catalog_url=get_str("STORE_CATALOG_URL", "https://discord.com"),
            update_interval_minutes=max(5, get_int("UPDATE_INTERVAL_MINUTES", 15)),
        )


settings = Settings.from_env()

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = True


class StoreBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=intents)
        self.synced = False

    async def setup_hook(self) -> None:
        self.add_view(Atendimento())
        self.add_view(Loja())
        self.add_view(Feedback())
        self.add_view(CloseTicketView())

        if settings.guild_id:
            guild = discord.Object(id=settings.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Comandos sincronizados na guild %s.", settings.guild_id)
        else:
            await self.tree.sync()
            log.info("Comandos globais sincronizados.")

        auto_update_panels.start()

    async def on_ready(self) -> None:
        log.info("Bot online como %s (%s).", self.user, self.user.id if self.user else "sem id")


bot = StoreBot()


def staff_role(guild: discord.Guild) -> Optional[discord.Role]:
    return guild.get_role(settings.staff_role_id) if settings.staff_role_id else None


def is_staff(member: discord.Member) -> bool:
    if member.guild_permissions.manage_channels:
        return True
    role = staff_role(member.guild)
    return bool(role and role in member.roles)


def load_panel_store() -> dict[str, int]:
    if not PANEL_STORE.exists():
        return {}
    try:
        data = json.loads(PANEL_STORE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {str(key): int(value) for key, value in data.items() if str(value).isdigit()}


def save_panel_store(data: dict[str, int]) -> None:
    PANEL_STORE.write_text(json.dumps(data, indent=2), encoding="utf-8")


async def upsert_panel(channel_id: int, panel_key: str, view: discord.ui.LayoutView) -> None:
    if not channel_id:
        return
    channel = bot.get_channel(channel_id)
    if not isinstance(channel, discord.TextChannel):
        log.warning("Canal %s nao encontrado ou nao e de texto.", channel_id)
        return

    store = load_panel_store()
    message_id = store.get(panel_key)
    if message_id:
        try:
            message = await channel.fetch_message(message_id)
            await message.edit(view=view)
            return
        except discord.NotFound:
            store.pop(panel_key, None)

    message = await channel.send(view=view)
    store[panel_key] = message.id
    save_panel_store(store)


class Atendimento(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Container(
                discord.ui.MediaGallery(
                    discord.MediaGalleryItem(media=settings.support_banner_url),
                ),
                discord.ui.TextDisplay(
                    content=(
                        "## Atendimento\n"
                        "Abra um ticket para suporte, compras, parcerias ou duvidas. "
                        "Nossa equipe acompanha tudo por aqui com historico organizado."
                    )
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(OpenTicketButton()),
                accent_color=discord.Color.blurple(),
            )
        )


class Loja(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Container(
                discord.ui.MediaGallery(
                    discord.MediaGalleryItem(media=settings.store_banner_url),
                ),
                discord.ui.TextDisplay(
                    content=(
                        "## Loja\n"
                        "Escolha uma opcao abaixo para ver o catalogo, receber a chave Pix "
                        "ou falar com a equipe antes de finalizar."
                    )
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(CatalogButton(), PixButton(), BuyButton()),
                accent_color=discord.Color.green(),
            )
        )


class Feedback(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Container(
                discord.ui.MediaGallery(
                    discord.MediaGalleryItem(media=settings.feedback_banner_url),
                ),
                discord.ui.TextDisplay(
                    content=(
                        "## Feedback\n"
                        "Avalie sua experiencia com a loja. Seu feedback ajuda a equipe "
                        "a melhorar atendimento, prazo e qualidade dos produtos."
                    )
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(FeedbackButton()),
                accent_color=discord.Color.gold(),
            )
        )


class OpenTicketButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Abrir atendimento",
            style=discord.ButtonStyle.primary,
            custom_id="ticket:open",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Use este bot dentro do servidor.", ephemeral=True)
            return
        await create_ticket(interaction, "suporte")


class BuyButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Comprar",
            style=discord.ButtonStyle.success,
            custom_id="store:buy",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Use este bot dentro do servidor.", ephemeral=True)
            return
        await create_ticket(interaction, "compra")


class CatalogButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Catalogo",
            style=discord.ButtonStyle.link,
            url=settings.store_catalog_url,
        )


class PixButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Pix",
            style=discord.ButtonStyle.secondary,
            custom_id="store:pix",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            f"Chave Pix da loja:\n```text\n{settings.pix_key}\n```",
            ephemeral=True,
        )


class FeedbackButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Enviar feedback",
            style=discord.ButtonStyle.primary,
            custom_id="feedback:send",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(FeedbackModal())


class FeedbackModal(discord.ui.Modal, title="Feedback da loja"):
    nota = discord.ui.TextInput(
        label="Nota de 1 a 5",
        placeholder="Exemplo: 5",
        max_length=1,
    )
    comentario = discord.ui.TextInput(
        label="Comentario",
        style=discord.TextStyle.paragraph,
        placeholder="Conte como foi sua experiencia.",
        max_length=900,
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        channel = bot.get_channel(settings.feedback_channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Canal de feedback nao configurado.", ephemeral=True)
            return

        embed = discord.Embed(
            title="Novo feedback",
            color=discord.Color.gold(),
            description=self.comentario.value,
        )
        embed.add_field(name="Nota", value=f"{self.nota.value}/5", inline=True)
        embed.add_field(name="Cliente", value=interaction.user.mention, inline=True)
        embed.set_footer(text=f"ID: {interaction.user.id}")
        await channel.send(embed=embed)
        await interaction.response.send_message("Feedback enviado. Obrigado pela avaliacao!", ephemeral=True)


class CloseTicketView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Fechar ticket",
        style=discord.ButtonStyle.danger,
        custom_id="ticket:close",
    )
    async def close_ticket(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Use este bot dentro do servidor.", ephemeral=True)
            return
        if not is_staff(interaction.user):
            await interaction.response.send_message("Apenas a equipe pode fechar tickets.", ephemeral=True)
            return

        await interaction.response.send_message("Fechando ticket em 5 segundos...", ephemeral=True)
        await send_transcript(interaction.channel, interaction.user)
        await asyncio.sleep(5)
        if isinstance(interaction.channel, discord.TextChannel):
            await interaction.channel.delete(reason=f"Ticket fechado por {interaction.user}")


async def create_ticket(interaction: discord.Interaction, reason: str) -> None:
    assert interaction.guild is not None
    assert isinstance(interaction.user, discord.Member)

    slug = interaction.user.name.lower().replace(" ", "-")
    existing = discord.utils.get(
        interaction.guild.text_channels,
        name=f"ticket-{reason}-{slug}"[:100],
    )
    if existing:
        await interaction.response.send_message(f"Voce ja tem um ticket aberto: {existing.mention}", ephemeral=True)
        return

    overwrites = {
        interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            attach_files=True,
            read_message_history=True,
        ),
        interaction.guild.me: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            manage_channels=True,
            read_message_history=True,
        ),
    }
    role = staff_role(interaction.guild)
    if role:
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            attach_files=True,
            read_message_history=True,
            manage_channels=True,
        )

    category = interaction.guild.get_channel(settings.category_tickets_id)
    if not isinstance(category, discord.CategoryChannel):
        category = None

    channel = await interaction.guild.create_text_channel(
        name=f"ticket-{reason}-{slug}"[:100],
        category=category,
        overwrites=overwrites,
        topic=f"Ticket de {reason} | Cliente: {interaction.user} ({interaction.user.id})",
        reason=f"Ticket aberto por {interaction.user}",
    )

    embed = discord.Embed(
        title=f"Atendimento de {reason}",
        description=(
            f"{interaction.user.mention}, descreva sua solicitacao com detalhes.\n"
            "A equipe respondera assim que possivel."
        ),
        color=discord.Color.blurple(),
    )
    if role:
        content = f"{interaction.user.mention} {role.mention}"
    else:
        content = interaction.user.mention

    await channel.send(content=content, embed=embed, view=CloseTicketView())
    await interaction.response.send_message(f"Ticket criado: {channel.mention}", ephemeral=True)


async def send_transcript(channel: Optional[discord.abc.GuildChannel], closed_by: discord.Member) -> None:
    if not isinstance(channel, discord.TextChannel):
        return
    transcript_channel = bot.get_channel(settings.transcript_channel_id)
    if not isinstance(transcript_channel, discord.TextChannel):
        return

    lines: list[str] = []
    async for message in channel.history(limit=200, oldest_first=True):
        author = f"{message.author} ({message.author.id})"
        content = message.content or "[sem texto]"
        attachments = " ".join(attachment.url for attachment in message.attachments)
        lines.append(f"[{message.created_at:%Y-%m-%d %H:%M}] {author}: {content} {attachments}".strip())

    transcript = "\n".join(lines) or "Sem mensagens."
    file = discord.File(
        fp=io.BytesIO(transcript.encode("utf-8")),
        filename=f"{channel.name}.txt",
    )
    await transcript_channel.send(
        content=f"Transcript de {channel.mention} fechado por {closed_by.mention}.",
        file=file,
    )


@tasks.loop(minutes=settings.update_interval_minutes)
async def auto_update_panels() -> None:
    await upsert_panel(settings.support_channel_id, "atendimento", Atendimento())
    await upsert_panel(settings.store_channel_id, "loja", Loja())
    await upsert_panel(settings.feedback_channel_id, "feedback", Feedback())


@auto_update_panels.before_loop
async def before_auto_update_panels() -> None:
    await bot.wait_until_ready()


@bot.tree.command(name="atualizar-paineis", description="Atualiza os paineis da loja, feedback e atendimento.")
@app_commands.checks.has_permissions(administrator=True)
async def atualizar_paineis(interaction: discord.Interaction) -> None:
    await auto_update_panels()
    await interaction.response.send_message("Paineis atualizados com sucesso.", ephemeral=True)


@bot.tree.command(name="ticket", description="Abre um ticket de atendimento.")
async def ticket(interaction: discord.Interaction) -> None:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("Use este comando dentro do servidor.", ephemeral=True)
        return
    await create_ticket(interaction, "suporte")


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("Voce nao tem permissao para usar este comando.", ephemeral=True)
        return
    log.exception("Erro em comando slash", exc_info=error)
    if interaction.response.is_done():
        await interaction.followup.send("Ocorreu um erro ao executar o comando.", ephemeral=True)
    else:
        await interaction.response.send_message("Ocorreu um erro ao executar o comando.", ephemeral=True)


def validate_settings() -> None:
    missing = []
    if not settings.token:
        missing.append("DISCORD_TOKEN")
    for name, value in {
        "SUPPORT_CHANNEL_ID": settings.support_channel_id,
        "STORE_CHANNEL_ID": settings.store_channel_id,
        "FEEDBACK_CHANNEL_ID": settings.feedback_channel_id,
    }.items():
        if not value:
            missing.append(name)

    if missing:
        raise RuntimeError("Configure no .env: " + ", ".join(missing))


if __name__ == "__main__":
    validate_settings()
    bot.run(settings.token)
