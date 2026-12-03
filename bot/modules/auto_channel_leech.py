from re import search as re_search
from collections import OrderedDict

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
# Start enabled unless the owner has previously saved an explicit OFF setting.
config_dict.setdefault(AUTO_LEECH_KEY, True)
auto_leech_enabled = config_dict.get(AUTO_LEECH_KEY, True)

# Prevent duplicate processing during one bot runtime.
_processing_messages = set()
_processed_messages = OrderedDict()
MAX_PROCESSED_MESSAGES = 5000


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
    if DATABASE_URL:
        await DbManger().update_config({AUTO_LEECH_KEY: enabled})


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


def extract_source_url(message):
    """Extract URLs from Telegram text entities and URL-style inline buttons."""
    button_urls = []
    markup = getattr(message, "reply_markup", None)
    for row in getattr(markup, "inline_keyboard", []) if markup else []:
        for button in row:
            label = " ".join((getattr(button, "text", "") or "").casefold().split())
            url = getattr(button, "url", None)
            if not url:
                login_url = getattr(button, "login_url", None)
                web_app = getattr(button, "web_app", None)
                url = (
                    getattr(login_url, "url", None)
                    or getattr(web_app, "url", None)
                )
            if url:
                button_urls.append((label, url))

    preferred_words = (
        "google drive", "gdrive", "drive link", "download", "gofile", "drive"
    )
    for label, url in button_urls:
        if any(word in label for word in preferred_words):
            return url

    # Telegram text_link entities store the target URL separately.
    entities = list(getattr(message, "entities", None) or [])
    entities += list(getattr(message, "caption_entities", None) or [])
    for entity in entities:
        if entity_url := getattr(entity, "url", None):
            return entity_url

    text = message.text or message.caption or ""
    match = re_search(r"(?:https?|ftp)://[^\s<>]+", text)
    if match:
        return match.group(0).rstrip(".,!?;:)]}>")

    if button_urls:
        return button_urls[0][1]

    # Callback-only buttons do not expose their target URL to channel listeners.
    if markup:
        button_info = [
            (getattr(button, "text", ""),
             bool(getattr(button, "callback_data", None)),
             bool(getattr(button, "url", None)))
            for row in getattr(markup, "inline_keyboard", [])
            for button in row
        ]
        LOGGER.warning(
            f"[AUTO-LEECH] Inline keyboard has no extractable URL | "
            f"message={message.id} | buttons={button_info}"
        )
    return None

async def auto_channel_leech(client, message):
    # Read config_dict at runtime because MongoDB settings load during startup.
    if not config_dict.get(AUTO_LEECH_KEY, True):
        return

    media = message.video or message.document
    source_url = extract_source_url(message) if media is None else None

    # Process external download links and native Telegram media from the source.
    if media is None and not source_url:
        return

    # Do not process files uploaded back by this bot; this prevents a loop.
    if message.from_user and message.from_user.id == bot.me.id:
        return

    key = (message.chat.id, message.id)
    if key in _processing_messages or key in _processed_messages:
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
        # External URLs are passed to WZML-X's normal link resolver.
        command_text = (
            f"/leech -ud {DUMP_CHANNEL_ID} {source_url}"
            if source_url
            else f"/leech -ud {DUMP_CHANNEL_ID}"
        )
        task_message = await client.send_message(
            chat_id=OWNER_ID,
            text=command_text,
            disable_notification=True,
        )

        task_message._client = client
        task_message.from_user = await client.get_users(OWNER_ID)

        if media and not source_url:
            task_message.reply_to_message = message
            task_message.reply_to_message_id = message.id

        await leech(client, task_message)
        _processed_messages[key] = None
        _processed_messages.move_to_end(key)
        while len(_processed_messages) > MAX_PROCESSED_MESSAGES:
            _processed_messages.popitem(last=False)
        LOGGER.info(
            f"[AUTO-LEECH] Leech pipeline queued | "
            f"source_message={message.id} | dump={DUMP_CHANNEL_ID} | "
            f"source={'external URL' if source_url else 'Telegram media'}"
        )
    except Exception:
        LOGGER.exception(
            f"[AUTO-LEECH] Failed to queue leech | source_message={message.id}"
        )
    finally:
        _processing_messages.discard(key)


# Owner-only private command and inline controls.
bot.add_handler(
    MessageHandler(
        auto_leech_control,
        filters=private & create(
            lambda _, __, message: (
                bool(message.from_user)
                and message.from_user.id == OWNER_ID
                and bool(message.text)
                and message.text.split()[0].split("@")[0].lstrip("/").casefold() == "aof"
            )
        ),
    ),
    group=-1,
)
bot.add_handler(CallbackQueryHandler(auto_leech_callback, filters=create(
    lambda _, __, query: query.data in ("auto_leech_on", "auto_leech_off")
)), group=-1)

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
