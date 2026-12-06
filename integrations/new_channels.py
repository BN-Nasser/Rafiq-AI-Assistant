import os
import logging
import asyncio
from typing import Dict, Any

logger = logging.getLogger(__name__)


def _allowed_ids(env_var: str) -> set:
    """Configured user/owner IDs for a channel.

    An empty set means nothing is configured, and callers must fail closed
    (ignore everyone) rather than fail open.
    """
    return {v.strip() for v in os.getenv(env_var, "").split(",") if v.strip()}

async def start_discord_bot(config: Dict[str, Any]):
    """
    Launches Discord Bot listener in the background using discord.py.
    Triggered dynamically if DISCORD_BOT_TOKEN is set in the environment.
    """
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        logger.info("Discord: DISCORD_BOT_TOKEN not found. Skipping startup.")
        return

    try:
        import discord
        from discord.ext import commands
    except ImportError:
        logger.warning("Discord: 'discord.py' is not installed. Run 'pip install discord.py' to enable.")
        return

    intents = discord.Intents.default()
    intents.message_content = True
    bot = commands.Bot(command_prefix="!", intents=intents)

    @bot.event
    async def on_ready():
        logger.info(f"Discord Bot: Logged in successfully as {bot.user} (ID: {bot.user.id})")

    @bot.event
    async def on_message(message):
        if message.author == bot.user:
            return

        # Authorization: only configured owner IDs may drive the assistant.
        # Fail closed: with DISCORD_OWNER_ID unset, ignore everyone.
        if str(message.author.id) not in _allowed_ids("DISCORD_OWNER_ID"):
            logger.warning(f"Discord: Blocked message from unauthorized user ID: {message.author.id}")
            return

        async with message.channel.typing():
            from graph.state_factory import create_initial_state
            from graph.pipeline import build_pipeline

            # Process attached media files
            uploaded_files = []
            has_files = False
            if message.attachments:
                has_files = True
                os.makedirs("data/uploads", exist_ok=True)
                for attachment in message.attachments:
                    file_path = f"data/uploads/discord_{attachment.id}_{attachment.filename}"
                    await attachment.save(file_path)
                    uploaded_files.append(file_path)

            pipeline = build_pipeline()
            initial_state = create_initial_state(
                user_input=message.content,
                sender_id=str(message.author.id),
                channel="discord",
                has_files=has_files,
                uploaded_files=uploaded_files
            )

            result = await pipeline.ainvoke(initial_state)
            reply = result.get("chat_reply", "")

            # Send back response accompanied by any generated report files
            report_path = result.get("report_path_pdf") or result.get("attachment")
            if report_path and os.path.exists(report_path):
                await message.channel.send(reply, file=discord.File(report_path))
            else:
                await message.channel.send(reply)

    try:
        if not _allowed_ids("DISCORD_OWNER_ID"):
            logger.warning("Discord: DISCORD_OWNER_ID not set - the bot will ignore ALL messages until it is.")
        logger.info("Discord Bot: Establishing connection...")
        await bot.start(token)
    except Exception as e:
        logger.error(f"Discord Bot runtime failure: {e}")


async def start_slack_bot(config: Dict[str, Any]):
    """
    Launches Slack SocketMode App in the background using slack-bolt.
    Triggered dynamically if SLACK_BOT_TOKEN and SLACK_APP_TOKEN are set in the environment.
    """
    token = os.getenv("SLACK_BOT_TOKEN")
    app_token = os.getenv("SLACK_APP_TOKEN")
    if not token or not app_token:
        logger.info("Slack: SLACK_BOT_TOKEN or SLACK_APP_TOKEN not found. Skipping startup.")
        return

    try:
        from slack_bolt.app.async_app import AsyncApp
        from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
    except ImportError:
        logger.warning("Slack: 'slack-bolt' is not installed. Run 'pip install slack-bolt' to enable.")
        return

    app = AsyncApp(token=token)

    @app.event("message")
    async def handle_message_events(body, say):
        event = body.get("event", {})
        if event.get("bot_id"):
            return  # Ignore messages from other bots or self

        user_input = event.get("text", "")
        sender_id = event.get("user", "")
        channel_id = event.get("channel", "")

        # Authorization: only configured user IDs may drive the assistant.
        # Fail closed: with SLACK_ALLOWED_USER_IDS unset, ignore everyone.
        if sender_id not in _allowed_ids("SLACK_ALLOWED_USER_IDS"):
            logger.warning(f"Slack: Blocked message from unauthorized user ID: {sender_id}")
            return

        from graph.state_factory import create_initial_state
        from graph.pipeline import build_pipeline

        pipeline = build_pipeline()
        initial_state = create_initial_state(
            user_input=user_input,
            sender_id=sender_id,
            channel="slack"
        )

        result = await pipeline.ainvoke(initial_state)
        reply = result.get("chat_reply", "")
        
        await say(text=reply, channel=channel_id)

    try:
        if not _allowed_ids("SLACK_ALLOWED_USER_IDS"):
            logger.warning("Slack: SLACK_ALLOWED_USER_IDS not set - the bot will ignore ALL messages until it is.")
        logger.info("Slack Bot: Establishing socket mode connection...")
        handler = AsyncSocketModeHandler(app, app_token)
        await handler.start_async()
    except Exception as e:
        logger.error(f"Slack Bot runtime failure: {e}")
