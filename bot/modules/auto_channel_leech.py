from re import search as re_search

from pyrogram.filters import channel, create, incoming
from pyrogram.handlers import MessageHandler

from bot import LOGGER, OWNER_ID, bot
from bot.modules.mirror_leech import leech


# Auto-leech media and GoFile links from the source channel.
SOURCE_CHANNEL_ID = -1003756851123
DUMP_CHANNEL_ID = -1002575745911
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # Strictly below 2 GB for Telegram media.

# Prevent duplicate processing during one bot runtime.
_processing_messages = set()


def extract_gofile_url(message):
    text = message.text or message.caption or ""
    match = re_search(
        r"https?://(?:www\\.)?gofile\\.io/d/[A-Za-z0-9]+[^\\s]*",
        text,
        flags=0,
    )
    if not match:
        return None
    return match.group(0).rstrip(".,!?;:)]}>")


async def auto_channel_leech(client, message):
    media = message.video or message.document
    gofile_url = extract_gofile_url(message) if media is None else None

    # Ignore text-only messages unless they contain a GoFile share link.
    if media is None and not gofile_url:
        return

    # Do not process files uploaded back by this bot; this prevents a loop.
    if message.from_user and message.from_user.id == bot.me.id:
        return

    key = (message.chat.id, message.id)
    if key in _processing_messages:
        return

    file_size = (media.file_size or 0) if media else 0
    if media and (file_size <= 0 or file_size >= MAX_FILE_SIZE):
        LOGGER.info(
            f"[AUTO-LEECH] Skipped unsupported size | "
            f"message={message.id} | size={file_size}"
        )
        return

    _processing_messages.add(key)
    try:
        # GoFile links are passed directly to WZML-X. Its existing
        # direct_link_generator already resolves gofile.io share links.
        command_text = (
            f"/leech -ud {DUMP_CHANNEL_ID} {gofile_url}"
            if gofile_url
            else f"/leech -ud {DUMP_CHANNEL_ID}"
        )
        task_message = await client.send_message(
            chat_id=OWNER_ID,
            text=command_text,
            disable_notification=True,
        )

        # WZML-X status helpers need a real client and an owner sender.
        task_message._client = client
        task_message.from_user = await client.get_users(OWNER_ID)

        # For Telegram media, use the source message as the reply target.
        if media:
            task_message.reply_to_message = message
            task_message.reply_to_message_id = message.id

        await leech(client, task_message)
        LOGGER.info(
            f"[AUTO-LEECH] Leech pipeline queued | "
            f"source_message={message.id} | dump={DUMP_CHANNEL_ID} | "
            f"source={'GoFile' if gofile_url else 'Telegram'}"
        )
    except Exception:
        _processing_messages.discard(key)
        LOGGER.exception(
            f"[AUTO-LEECH] Failed to queue leech | source_message={message.id}"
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
