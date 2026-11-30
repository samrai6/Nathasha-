from copy import copy

from pyrogram.filters import channel, create, incoming
from pyrogram.handlers import MessageHandler

from bot import LOGGER, OWNER_ID, bot
from bot.modules.mirror_leech import leech


# Auto-leech media from the source channel into the configured dump channel.
SOURCE_CHANNEL_ID = -1003756851123
DUMP_CHANNEL_ID = -1002575745911
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # Strictly below 2 GB.

# Prevent duplicate processing during one bot runtime.
_processing_messages = set()


async def auto_channel_leech(client, message):
    media = message.video or message.document
    if media is None:
        return

    # Do not process files uploaded back by this bot; this prevents a loop.
    if message.from_user and message.from_user.id == bot.me.id:
        return

    if message.id in _processing_messages:
        return

    file_size = media.file_size or 0
    if file_size <= 0 or file_size >= MAX_FILE_SIZE:
        LOGGER.info(
            f"[AUTO-LEECH] Skipped unsupported size | "
            f"message={message.id} | size={file_size}"
        )
        return

    _processing_messages.add(message.id)
    try:
        # Reuse the real WZML-X leech pipeline. The synthetic command keeps
        # the original channel post as its replied media and directs output
        # to the configured dump channel.
        task_message = copy(message)
        task_message.from_user = await client.get_users(OWNER_ID)
        task_message.text = f"/leech -ud {DUMP_CHANNEL_ID}"
        task_message.reply_to_message = message
        task_message.reply_to_message_id = message.id

        await leech(client, task_message)
        LOGGER.info(
            f"[AUTO-LEECH] Leech pipeline started | "
            f"source_message={message.id} | dump={DUMP_CHANNEL_ID} | "
            f"size={file_size}"
        )
    except Exception:
        _processing_messages.discard(message.id)
        LOGGER.exception(
            f"[AUTO-LEECH] Failed to start leech | source_message={message.id}"
        )


bot.add_handler(
    MessageHandler(
        auto_channel_leech,
        filters=channel
        & incoming
        & create(lambda _, __, message: message.chat.id == SOURCE_CHANNEL_ID),
    ),
    group=1,
)
