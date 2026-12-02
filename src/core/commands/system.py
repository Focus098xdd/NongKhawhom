"""General ``/khawhom`` and ``/server`` command groups."""

from __future__ import annotations

from typing import Any

from discord import app_commands
from discord.ext import commands

from ..permissions.checks import has_level
from ..permissions.roles import PermissionLevel
from ..tools.embeds import error_embed, info_embed
from ..tools.pagination import Paginator, PaginatorView
from .help import build_help_pages


class KhawhomGroup(app_commands.Group, name="khawhom", description="Khawhom configuration and status"):
    """Commands for inspecting and managing the bot itself."""

    @app_commands.command(name="help", description="Display command documentation")
    async def help(self, interaction: Any) -> None:
        paginator = Paginator(build_help_pages(interaction.client), title="Khawhom commands")
        await PaginatorView(paginator, owner_id=interaction.user.id).send(interaction)

    @app_commands.command(name="status", description="Display bot status")
    async def status(self, interaction: Any) -> None:
        bot = interaction.client
        latency = round(getattr(bot, "latency", 0.0) * 1000)
        embed = info_embed(
            "Bot status",
            f"**Latency:** {latency} ms\n"
            f"**Guilds:** {len(getattr(bot, 'guilds', ()))}\n"
            f"**Extensions:** {len(bot.modules.loaded_names())}",
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="info", description="Display bot information")
    async def info(self, interaction: Any) -> None:
        embed = info_embed(
            "Khawhom",
            "Khawhom is a modular Discord bot.\n"
            "Use `/khawhom help` to see the available commands.",
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="modules", description="Display available modules")
    async def modules(self, interaction: Any) -> None:
        manager = interaction.client.modules
        loaded = manager.loaded_names()
        description = "\n".join(f"• `{name}`" for name in loaded) or "No modules loaded."
        await interaction.response.send_message(
            embed=info_embed("Loaded modules", description)
        )

    @app_commands.command(name="reload", description="Reload an extension")
    @has_level(PermissionLevel.ADMINISTRATOR)
    async def reload(self, interaction: Any, extension: str) -> None:
        try:
            await interaction.client.modules.reload(extension)
        except Exception as exc:
            await interaction.response.send_message(
                embed=error_embed("Reload failed", str(exc)), ephemeral=True
            )
            return
        await interaction.response.send_message(
            embed=info_embed("Extension reloaded", f"`{extension}` was reloaded."),
            ephemeral=True,
        )


class ServerGroup(app_commands.Group, name="server", description="Server information and administration"):
    """Read-only commands for inspecting the current guild."""

    @app_commands.command(name="info", description="Server information")
    async def info(self, interaction: Any) -> None:
        guild = interaction.guild
        await interaction.response.send_message(
            embed=info_embed(
                guild.name,
                f"**ID:** {guild.id}\n"
                f"**Members:** {guild.member_count}\n"
                f"**Created:** {guild.created_at:%Y-%m-%d}",
            )
        )

    @app_commands.command(name="members", description="Member statistics")
    async def members(self, interaction: Any) -> None:
        members = list(getattr(interaction.guild, "members", ()))
        bots = sum(1 for member in members if getattr(member, "bot", False))
        await interaction.response.send_message(
            embed=info_embed(
                "Member statistics",
                f"**Total:** {len(members)}\n**Humans:** {len(members) - bots}\n**Bots:** {bots}",
            )
        )

    @app_commands.command(name="roles", description="List server roles")
    async def roles(self, interaction: Any) -> None:
        roles = getattr(interaction.guild, "roles", ())
        lines = [f"• {role.name} (`{role.id}`)" for role in roles]
        paginator = Paginator(lines or ["This server has no roles."], title="Server roles")
        await PaginatorView(paginator, owner_id=interaction.user.id).send(interaction)

    @app_commands.command(name="channels", description="List server channels")
    async def channels(self, interaction: Any) -> None:
        lines = [f"• {channel.name} (`{channel.id}`)" for channel in getattr(interaction.guild, "channels", ())]
        paginator = Paginator(lines or ["This server has no channels."], title="Server channels")
        await PaginatorView(paginator, owner_id=interaction.user.id).send(interaction)

    @app_commands.command(name="audit", description="Inspect server configuration")
    @has_level(PermissionLevel.MODERATOR)
    async def audit(self, interaction: Any) -> None:
        bot = interaction.client
        level = bot.permissions.level_for(interaction.user, guild=interaction.guild)
        guild_id = getattr(interaction.guild, "id", None)
        disabled = bot.modules.disabled_in_guild(guild_id)
        await interaction.response.send_message(
            embed=info_embed(
                "Server audit",
                f"**Your level:** {level.name}\n"
                f"**Guild ID:** {guild_id}\n"
                f"**Disabled modules:** {', '.join(disabled) or 'none'}",
            ),
            ephemeral=True,
        )


class SystemCog(commands.Cog):
    """Register the Core application command groups."""

    def __init__(self, bot: Any) -> None:
        self.bot = bot
        self.khawhom = KhawhomGroup()
        self.server = ServerGroup()
        bot.tree.add_command(self.khawhom)
        bot.tree.add_command(self.server)

    async def cog_unload(self) -> None:
        """Remove the groups when the cog is unloaded."""
        self.bot.tree.remove_command(self.khawhom.name)
        self.bot.tree.remove_command(self.server.name)


async def setup(bot: Any) -> None:
    """Load the system cog."""
    await bot.add_cog(SystemCog(bot))
