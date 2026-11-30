from pyrogram.filters import channel, create, incoming
from pyrogram.handlers import MessageHandler

from bot import LOGGER, bot


# Authorized Telegram channel-to-channel auto-leech configuration.
SOURCE_CHANNEL_ID = -1003756851123
DUMP_CHANNEL_ID = -1002575745911
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # Only files strictly below 2 GB.


async def auto_channel_leech(client, message):
    media = message.video or message.document
    if media is None:
        return

    file_size = media.file_size or 0
    if file_size <= 0 or file_size >= MAX_FILE_SIZE:
        LOGGER.info(
            f"[AUTO-LEECH] Skipped unsupported size | "
            f"chat={message.chat.id} | message={message.id} | size={file_size}"
        )
        return

    try:
        copied = await client.copy_message(
            chat_id=DUMP_CHANNEL_ID,
            from_chat_id=SOURCE_CHANNEL_ID,
            message_id=message.id,
        )
        LOGGER.info(
            f"[AUTO-LEECH] Copied media to dump | "
            f"source_message={message.id} | dump_message={copied.id} | "
            f"size={file_size}"
        )
    except Exception:
        LOGGER.exception(
            f"[AUTO-LEECH] Failed to copy | "
            f"source_message={message.id} | size={file_size}"
        )


bot.add_handler(
    MessageHandler(
        auto_channel_leech,
        filters=channel
        & incoming
        & create(
            lambda _, __, message: message.chat.id == SOURCE_CHANNEL_ID
        ),
    ),
    group=1,
)
