from re import search as re_search

from pyrogram.filters import channel, command, create, incoming, private
from pyrogram.handlers import MessageHandler, CallbackQueryHandler
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from bot import LOGGER, OWNER_ID, bot, config_dict, DATABASE_URL
from bot.helper.ext_utils.db_handler import DbManger
from bot.modules.mirror_leech import leech


# Auto-leech media and GoFile links from the source channel.
SOURCE_CHANNEL_ID = -1003756851123
DUMP_CHANNEL_ID = -1002575745911
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # Strictly below 2 GB for Telegram media.

# Persisted in MongoDB through config_dict.
AUTO_LEECH_KEY = "AUTO_CHANNEL_LEECH_ENABLED"
auto_leech_enabled = config_dict.get(AUTO_LEECH_KEY, True)

# Prevent duplicate processing during one bot runtime.
_processing_messages = set()


def _auto_leech_keyboard():
    return InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("🟢 ON", callback_data="auto_leech_on"),
            InlineKeyboardButton("🔴 OFF", callback_data="auto_leech_off"),
        ]]
    )


async def _set_auto_leech(enabled):
    global auto_leech_enabled
    auto_leech_enabled = enabled
    config_dict[AUTO_LEECH_KEY] = enabled
    if DATABASE_URL:\n        await DbManger().update_config({AUTO_LEECH_KEY: enabled})


async def auto_leech_control(_, message):
    # /AOF explicitly turns Auto Leech OFF, then shows the ON/OFF controls.
    await _set_auto_leech(False)
    await message.reply_text(
        "⚙️ <b>Auto Leech Settings</b>\n\n"
        "Status: 🔴 <b>OFF</b>\n"
        "Use the buttons below to enable or disable Auto Leech.",
        reply_markup=_auto_leech_keyboard(),
    )


async def auto_leech_callback(_, query):
    if query.from_user.id != OWNER_ID:
        return await query.answer("Only the bot owner can change this setting.", show_alert=True)

    if query.data == "auto_leech_on":
        await _set_auto_leech(True)
        status = "🟢 <b>ON</b>"
        answer = "Auto Leech enabled"
    elif query.data == "auto_leech_off":
        await _set_auto_leech(False)
        status = "🔴 <b>OFF</b>"
        answer = "Auto Leech disabled"
    else:
        return await query.answer()

    await query.answer(answer)
    await query.message.edit_text(
        "⚙️ <b>Auto Leech Settings</b>\n\n"
        f"Status: {status}\n"
        "Use the buttons below to change the setting.",
        reply_markup=_auto_leech_keyboard(),
    )


def extract_gofile_url(message):
    text = message.text or message.caption or ""
    match = re_search(
        r"https?://(?:www\.)?gofile\.io/d/[A-Za-z0-9]+[^\s]*",
        text,
    )
    if not match:
        return None
    return match.group(0).rstrip(".,!?;:)]}>")


async def auto_channel_leech(client, message):
    # Read config_dict at runtime because MongoDB settings load during startup.
    if not config_dict.get(AUTO_LEECH_KEY, True):
        return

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
        # GoFile links are passed directly to WZML-X's existing resolver.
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

        task_message._client = client
        task_message.from_user = await client.get_users(OWNER_ID)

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


# Owner-only private command and inline controls.
bot.add_handler(
    MessageHandler(
        auto_leech_control,
        filters=command("AOF") & private & create(
            lambda _, __, message: bool(message.from_user)
            and message.from_user.id == OWNER_ID
        ),
    ),
    group=0,
)
bot.add_handler(CallbackQueryHandler(auto_leech_callback, filters=create(
    lambda _, __, query: query.data in ("auto_leech_on", "auto_leech_off")
)), group=0)

# Source channel listener.
bot.add_handler(
    MessageHandler(
        auto_channel_leech,
        filters=channel
        & incoming
        & create(lambda _, __, message: message.chat.id == SOURCE_CHANNEL_ID),
    ),
    group=1,
)
