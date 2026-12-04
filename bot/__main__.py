from time import time, monotonic
from datetime import datetime
from sys import executable
from os import execl as osexecl
from asyncio import Event, create_subprocess_exec, gather, run as asyrun
from uuid import uuid4
from random import choice
from base64 import b64decode
from importlib import import_module, reload

from requests import get as rget
import aiohttp
from pytz import timezone
from bs4 import BeautifulSoup
from signal import signal, SIGINT
from aiofiles.os import path as aiopath, remove as aioremove
from aiofiles import open as aiopen
from pyrogram.enums import ChatMemberStatus, ChatType
from pyrogram.handlers import MessageHandler, CallbackQueryHandler
from pyrogram.filters import command, private, photo, regex, text as text_filter, group, channel, incoming
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from bot import (
    OWNER_ID,
    bot,
    user,
    bot_name,
    config_dict,
    user_data,
    botStartTime,
    LOGGER,
    Interval,
    DATABASE_URL,
    QbInterval,
    INCOMPLETE_TASK_NOTIFIER,
    scheduler,
)
from bot.version import get_version
from .helper.ext_utils.fs_utils import start_cleanup, clean_all, exit_clean_up
from .helper.ext_utils.bot_utils import (
    get_readable_time,
    cmd_exec,
    sync_to_async,
    new_task,
    set_commands,
    update_user_ldata,
    get_stats,
)
from .helper.ext_utils.db_handler import DbManger
from .helper.telegram_helper.bot_commands import BotCommands
from .helper.telegram_helper.message_utils import (
    sendMessage,
    editMessage,
    editReplyMarkup,
    sendFile,
    deleteMessage,
    delete_all_messages,
)
from .helper.telegram_helper.filters import CustomFilters
from .helper.telegram_helper.button_build import ButtonMaker
from .helper.listeners.aria2_listener import start_aria2_listener
from .helper.themes import BotTheme
from .modules import (
    authorize,
    clone,
    gd_count,
    gd_delete,
    gd_list,
    cancel_mirror,
    mirror_leech,
    status,
    torrent_search,
    torrent_select,
    ytdlp,
    rss,
    shell,
    eval,
    users_settings,
    bot_settings,
    speedtest,
    save_msg,
    images,
    imdb,
    anilist,
    mediainfo,
    mydramalist,
    gen_pyro_sess,
    gd_clean,
    broadcast,
    category_select,
    fs,
    auto_channel_leech,
)




REACTIONS = [
    "🤝",
    "🦚",
    "🦋",
    "😇",
    "🤗",
    "😍",
    "👍",
    "🎅",
    "🥰",
    "🤩",
    "😱",
    "🤣",
    "😘",
    "👏",
    "😛",
    "😈",
    "🎉",
    "⚡️",
    "🫡",
    "🤓",
    "😎",
    "🏆",
    "🔥",
    "🤭",
    "🆒",
    "👻",
    "😁"
]


async def set_bot_api_reaction(message, emoji):
    """Set a reaction through Telegram Bot API (Pyrogram MTProto reactions are not supported for bot accounts)."""
    token = config_dict.get("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN is missing")

    url = f"https://api.telegram.org/bot{token}/setMessageReaction"
    payload = {
        "chat_id": message.chat.id,
        "message_id": message.id,
        "reaction": [{"type": "emoji", "emoji": emoji}],
        "is_big": True,
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as response:
            result = await response.json(content_type=None)

    if not result.get("ok"):
        raise RuntimeError(result.get("description", f"Telegram Bot API error: {result}"))
    return True


async def _apply_random_reaction(message, chat_label):
    if not message or not message.chat:
        return

    emoji = choice(REACTIONS)
    try:
        await set_bot_api_reaction(message, emoji)
        LOGGER.info(
            f"[REACTION] {chat_label} reacted with {emoji} | "
            f"chat={message.chat.id} | message={message.id}"
        )
    except Exception as error:
        LOGGER.warning(
            f"[REACTION] {chat_label} reaction {emoji} failed | "
            f"chat={message.chat.id} | message={message.id} | error={error}"
        )
        if emoji == "👍":
            return
        try:
            await set_bot_api_reaction(message, "👍")
            LOGGER.info(
                f"[REACTION] {chat_label} fallback 👍 succeeded | "
                f"chat={message.chat.id} | message={message.id}"
            )
        except Exception as fallback_error:
            LOGGER.error(
                f"[REACTION] {chat_label} fallback failed | "
                f"chat={message.chat.id} | message={message.id} | error={fallback_error}"
            )


async def random_private_reaction(client, message):
    # React to every incoming private message from users.
    if not message or not message.from_user:
        return
    await _apply_random_reaction(message, "PM")


async def random_channel_reaction(client, message):
    # React to every incoming post in channels where the bot can react.
    await _apply_random_reaction(message, "Channel")

async def stats(client, message):
    msg, btns = await get_stats(message)
    await sendMessage(message, msg, btns, photo="IMAGES")


@new_task
async def start(client, message):
    buttons = ButtonMaker()
    buttons.ubutton(BotTheme("ST_BN1_NAME"), BotTheme("ST_BN1_URL"))
    buttons.ubutton(BotTheme("ST_BN2_NAME"), BotTheme("ST_BN2_URL"))
    reply_markup = buttons.build_menu(2)
    if len(message.command) > 1 and message.command[1] == "wzmlx":
        await deleteMessage(message)
    elif len(message.command) > 1 and config_dict["TOKEN_TIMEOUT"]:
        userid = message.from_user.id
        encrypted_url = message.command[1]
        input_token, pre_uid = (b64decode(encrypted_url.encode()).decode()).split("&&")
        if int(pre_uid) != userid:
            return await sendMessage(message, BotTheme("OWN_TOKEN_GENERATE"))
        data = user_data.get(userid, {})
        if "token" not in data or data["token"] != input_token:
            return await sendMessage(message, BotTheme("USED_TOKEN"))
        elif (
            config_dict["LOGIN_PASS"] is not None
            and data["token"] == config_dict["LOGIN_PASS"]
        ):
            return await sendMessage(message, BotTheme("LOGGED_PASSWORD"))
        buttons.ibutton(BotTheme("ACTIVATE_BUTTON"), f"pass {input_token}", "header")
        reply_markup = buttons.build_menu(2)
        msg = BotTheme(
            "TOKEN_MSG",
            token=input_token,
            validity=get_readable_time(int(config_dict["TOKEN_TIMEOUT"])),
        )
        return await sendMessage(message, msg, reply_markup)
    elif await CustomFilters.authorized(client, message):
        start_string = BotTheme("ST_MSG", help_command=f"/{BotCommands.HelpCommand}")
        await sendMessage(message, start_string, reply_markup, photo="IMAGES")
    elif config_dict["BOT_PM"]:
        await sendMessage(message, BotTheme("ST_BOTPM"), reply_markup, photo="IMAGES")
    else:
        await sendMessage(message, BotTheme("ST_UNAUTH"), reply_markup, photo="IMAGES")
    await DbManger().update_pm_users(message.from_user.id)


pending_photo_links = {}


async def photo_caption_reply(_, message):
    user_id = message.from_user.id if message.from_user else "unknown"
    try:
        caption_lines = [
            line.strip()
            for line in (message.caption or "").splitlines()
            if line.strip()
        ]
        LOGGER.info(
            f"[PHOTO-CAPTION] Photo received | user={user_id} | "
            f"has_caption={bool(message.caption)} | caption_lines={len(caption_lines)}"
        )
        if not caption_lines:
            LOGGER.warning(
                f"[PHOTO-CAPTION] No caption/title found | user={user_id}"
            )
            return await message.reply_text("ಮೊದಲು Photo ಜೊತೆಗೆ Movie title ಕಳುಹಿಸಿ.")

        title = caption_lines[0]
        pending_photo_links[user_id] = {
            "photo_id": message.photo.file_id,
            "title": title,
        }
        LOGGER.info(
            f"[PHOTO-CAPTION] Title saved; waiting for link | user={user_id} | title={title!r}"
        )
        await message.reply_text("2ನೇ ಸಾಲಿಗೆ ಸೇರಿಸಬೇಕಾದ Link ಕಳುಹಿಸಿ.")
    except Exception:
        LOGGER.exception(f"[PHOTO-CAPTION] Handler failed | user={user_id}")
        raise


async def photo_link_reply(_, message):
    user_id = message.from_user.id if message.from_user else "unknown"
    pending = pending_photo_links.get(user_id)
    if not pending:
        return

    try:
        link = (message.text or "").strip()
        LOGGER.info(
            f"[PHOTO-CAPTION] Link message received | user={user_id} | "
            f"has_text={bool(link)}"
        )
        if not link.startswith(("https://", "http://", "t.me/")):
            LOGGER.warning(
                f"[PHOTO-CAPTION] Invalid link format | user={user_id}"
            )
            return await message.reply_text("ಸರಿಯಾದ Link ಕಳುಹಿಸಿ.")

        reply_caption = f'{pending["title"]}\n\n{link}'
        await bot.send_photo(
            chat_id=message.chat.id,
            photo=pending["photo_id"],
            caption=reply_caption,
        )
        LOGGER.info(
            f"[PHOTO-CAPTION] Photo sent successfully | user={user_id} | "
            f"title={pending['title']!r}"
        )
    except Exception:
        LOGGER.exception(f"[PHOTO-CAPTION] Failed to send photo/caption | user={user_id}")
        raise
    finally:
        pending_photo_links.pop(user_id, None)


async def token_callback(_, query):
    user_id = query.from_user.id
    input_token = query.data.split()[1]
    data = user_data.get(user_id, {})
    if "token" not in data or data["token"] != input_token:
        return await query.answer("Already Used, Generate New One", show_alert=True)
    update_user_ldata(user_id, "token", str(uuid4()))
    update_user_ldata(user_id, "time", time())
    await query.answer("Activated Temporary Token!", show_alert=True)
    kb = query.message.reply_markup.inline_keyboard[1:]
    kb.insert(
        0, [InlineKeyboardButton(BotTheme("ACTIVATED"), callback_data="pass activated")]
    )
    await editReplyMarkup(query.message, InlineKeyboardMarkup(kb))


async def login(_, message):
    if config_dict["LOGIN_PASS"] is None:
        return
    elif len(message.command) > 1:
        user_id = message.from_user.id
        input_pass = message.command[1]
        if user_data.get(user_id, {}).get("token", "") == config_dict["LOGIN_PASS"]:
            return await sendMessage(message, BotTheme("LOGGED_IN"))
        if input_pass != config_dict["LOGIN_PASS"]:
            return await sendMessage(message, BotTheme("INVALID_PASS"))
        update_user_ldata(user_id, "token", config_dict["LOGIN_PASS"])
        return await sendMessage(message, BotTheme("PASS_LOGGED"))
    else:
        await sendMessage(message, BotTheme("LOGIN_USED"))


async def restart(client, message):
    restart_message = await sendMessage(message, BotTheme("RESTARTING"))
    if scheduler.running:
        scheduler.shutdown(wait=False)
    await delete_all_messages()
    for interval in [QbInterval, Interval]:
        if interval:
            interval[0].cancel()
    await sync_to_async(clean_all)
    proc1 = await create_subprocess_exec(
        "pkill", "-9", "-f", "gunicorn|aria2c|qbittorrent-nox|ffmpeg|rclone"
    )
    proc2 = await create_subprocess_exec("python3", "update.py")
    await gather(proc1.wait(), proc2.wait())
    async with aiopen(".restartmsg", "w") as f:
        await f.write(f"{restart_message.chat.id}\n{restart_message.id}\n")
    osexecl(executable, executable, "-m", "bot")


async def ping(_, message):
    start_time = monotonic()
    reply = await sendMessage(message, BotTheme("PING"))
    end_time = monotonic()
    await editMessage(
        reply, BotTheme("PING_VALUE", value=int((end_time - start_time) * 1000))
    )


async def log(_, message):
    buttons = ButtonMaker()
    buttons.ibutton(
        BotTheme("LOG_DISPLAY_BT"), f"wzmlx {message.from_user.id} logdisplay"
    )
    buttons.ibutton(BotTheme("WEB_PASTE_BT"), f"wzmlx {message.from_user.id} webpaste")
    await sendFile(message, "log.txt", buttons=buttons.build_menu(1))


async def search_images():
    if not (query_list := config_dict["IMG_SEARCH"]):
        return
    try:
        total_pages = config_dict["IMG_PAGE"]
        base_url = "https://www.wallpaperflare.com/search"
        for query in query_list:
            query = query.strip().replace(" ", "+")
            for page in range(1, total_pages + 1):
                url = f"{base_url}?wallpaper={query}&width=1280&height=720&page={page}"
                r = rget(url)
                soup = BeautifulSoup(r.text, "html.parser")
                images = soup.select(
                    'img[data-src^="https://c4.wallpaperflare.com/wallpaper"]'
                )
                if len(images) == 0:
                    LOGGER.info(
                        "Maybe Site is Blocked on your Server, Add Images Manually !!"
                    )
                for img in images:
                    img_url = img["data-src"]
                    if img_url not in config_dict["IMAGES"]:
                        config_dict["IMAGES"].append(img_url)
        if len(config_dict["IMAGES"]) != 0:
            config_dict["STATUS_LIMIT"] = 2
        if DATABASE_URL:
            await DbManger().update_config(
                {
                    "IMAGES": config_dict["IMAGES"],
                    "STATUS_LIMIT": config_dict["STATUS_LIMIT"],
                }
            )
    except Exception as e:
        LOGGER.error(f"An error occurred: {e}")


async def bot_help(client, message):
    buttons = ButtonMaker()
    user_id = message.from_user.id
    buttons.ibutton(BotTheme("BASIC_BT"), f"wzmlx {user_id} guide basic")
    buttons.ibutton(BotTheme("USER_BT"), f"wzmlx {user_id} guide users")
    buttons.ibutton(BotTheme("MICS_BT"), f"wzmlx {user_id} guide miscs")
    buttons.ibutton(BotTheme("O_S_BT"), f"wzmlx {user_id} guide admin")
    buttons.ibutton(BotTheme("CLOSE_BT"), f"wzmlx {user_id} close")
    await sendMessage(message, BotTheme("HELP_HEADER"), buttons.build_menu(2))


async def restart_notification():
    now = datetime.now(timezone(config_dict["TIMEZONE"]))
    if await aiopath.isfile(".restartmsg"):
        with open(".restartmsg") as f:
            chat_id, msg_id = map(int, f)
    else:
        chat_id, msg_id = 0, 0

    async def send_incompelete_task_message(cid, msg):
        try:
            if msg.startswith("⌬ <b><i>Restarted Successfully!</i></b>"):
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=msg_id,
                    text=msg,
                    disable_web_page_preview=True,
                )
                await aioremove(".restartmsg")
            else:
                await bot.send_message(
                    chat_id=cid,
                    text=msg,
                    disable_web_page_preview=True,
                    disable_notification=True,
                )
        except Exception as e:
            LOGGER.error(e)

    if INCOMPLETE_TASK_NOTIFIER and DATABASE_URL:
        if notifier_dict := await DbManger().get_incomplete_tasks():
            for cid, data in notifier_dict.items():
                msg = (
                    BotTheme(
                        "RESTART_SUCCESS",
                        time=now.strftime("%I:%M:%S %p"),
                        date=now.strftime("%d/%m/%y"),
                        timz=config_dict["TIMEZONE"],
                        version=get_version(),
                    )
                    if cid == chat_id
                    else BotTheme("RESTARTED")
                )
                msg += "\n\n⌬ <b><i>Incomplete Tasks!</i></b>"
                for tag, links in data.items():
                    msg += f"\n➲ <b>User:</b> {tag}\n┖ <b>Tasks:</b>"
                    for index, link in enumerate(links, start=1):
                        msg_link, source = next(iter(link.items()))
                        msg += f" {index}. <a href='{source}'>S</a> ->  <a href='{msg_link}'>L</a> |"
                        if len(msg.encode()) > 4000:
                            await send_incompelete_task_message(cid, msg)
                            msg = ""
                if msg:
                    await send_incompelete_task_message(cid, msg)

    if await aiopath.isfile(".restartmsg"):
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=BotTheme(
                    "RESTART_SUCCESS",
                    time=now.strftime("%I:%M:%S %p"),
                    date=now.strftime("%d/%m/%y"),
                    timz=config_dict["TIMEZONE"],
                    version=get_version(),
                ),
            )
        except Exception as e:
            LOGGER.error(e)
        await aioremove(".restartmsg")


async def log_check():
    if config_dict["LEECH_LOG_ID"]:
        for chat_id in config_dict["LEECH_LOG_ID"].split():
            chat_id, *topic_id = chat_id.split(":")
            try:
                try:
                    chat = await bot.get_chat(int(chat_id))
                except Exception:
                    LOGGER.error(
                        f"Not Connected Chat ID : {chat_id}, Make sure the Bot is Added!"
                    )
                    continue
                if chat.type == ChatType.CHANNEL:
                    if not (
                        await chat.get_member(bot.me.id)
                    ).privileges.can_post_messages:
                        LOGGER.error(
                            f"Not Connected Chat ID : {chat_id}, Make the Bot is Admin in Channel to Connect!"
                        )
                        continue
                    if (
                        user
                        and not (
                            await chat.get_member(user.me.id)
                        ).privileges.can_post_messages
                    ):
                        LOGGER.error(
                            f"Not Connected Chat ID : {chat_id}, Make the User is Admin in Channel to Connect!"
                        )
                        continue
                elif chat.type == ChatType.SUPERGROUP:
                    if not (await chat.get_member(bot.me.id)).status in [
                        ChatMemberStatus.OWNER,
                        ChatMemberStatus.ADMINISTRATOR,
                    ]:
                        LOGGER.error(
                            f"Not Connected Chat ID : {chat_id}, Make the Bot is Admin in Group to Connect!"
                        )
                        continue
                    if user and not (await chat.get_member(user.me.id)).status in [
                        ChatMemberStatus.OWNER,
                        ChatMemberStatus.ADMINISTRATOR,
                    ]:
                        LOGGER.error(
                            f"Not Connected Chat ID : {chat_id}, Make the User is Admin in Group to Connect!"
                        )
                        continue
                LOGGER.info(f"Connected Chat ID : {chat_id}")
            except Exception as e:
                LOGGER.error(f"Not Connected Chat ID : {chat_id}, ERROR: {e}")


async def invite_command(_, message):
    """Create an invite link for a chat where the bot is an administrator."""
    if not message.from_user or message.from_user.id != OWNER_ID:
        return await message.reply_text("This command is for the bot owner only.")
    if len(message.command) < 2:
        return await message.reply_text("Usage: /invite -1001234567890")
    try:
        target_chat_id = int(message.command[1])
    except (TypeError, ValueError):
        return await message.reply_text(
            "Please provide a valid chat ID. Example: /invite -1001234567890"
        )
    try:
        member = await bot.get_chat_member(target_chat_id, bot.me.id)
        if member.status not in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
            return await message.reply_text(
                "The bot is not an admin in that chat. Promote it to admin first."
            )
        invite = await bot.create_chat_invite_link(
            chat_id=target_chat_id,
            name="Nathasha invite",
        )
        await message.reply_text(
            f"✅ Invite link created\\n\\n<code>{invite.invite_link}</code>",
            disable_web_page_preview=True,
        )
    except Exception as e:
        LOGGER.error(f"Invite link creation failed for chat {target_chat_id}: {e}")
        await message.reply_text(
            "Could not create the invite link. Check that the bot has the Invite Users permission."
        )


async def main():
    await gather(
        start_cleanup(),
        torrent_search.initiate_search_tools(),
        restart_notification(),
        search_images(),
        set_commands(bot),
        log_check(),
    )
    await sync_to_async(start_aria2_listener, wait=False)

    try:
        await bot.send_message(OWNER_ID, "I'm alive sir 🤓")
    except Exception as e:
        LOGGER.error(f"Failed to send startup notification to owner: {e}")


    bot.add_handler(
        MessageHandler(start, filters=command(BotCommands.StartCommand) & private)
    )
    bot.add_handler(
        MessageHandler(invite_command, filters=command("invite") & private)
    )
    # Keep PM and channel reactions separate, exactly like Naruto09.
    bot.add_handler(
        MessageHandler(random_private_reaction, filters=private & incoming), group=2
    )
    bot.add_handler(
        MessageHandler(random_channel_reaction, filters=channel & incoming), group=2
    )
    # Handle the photo -> link flow before general PM/command handlers.
    # The callbacks safely ignore messages when no photo is pending.
    bot.add_handler(
        MessageHandler(photo_caption_reply, filters=photo & private),
        group=-1,
    )
    bot.add_handler(
        MessageHandler(photo_link_reply, filters=text_filter & private),
        group=-1,
    )
    bot.add_handler(CallbackQueryHandler(token_callback, filters=regex(r"^pass")))
    bot.add_handler(
        MessageHandler(login, filters=command(BotCommands.LoginCommand) & private)
    )
    bot.add_handler(
        MessageHandler(
            log, filters=command(BotCommands.LogCommand) & CustomFilters.sudo
        )
    )
    bot.add_handler(
        MessageHandler(
            restart, filters=command(BotCommands.RestartCommand) & CustomFilters.sudo
        )
    )
    bot.add_handler(
        MessageHandler(
            ping,
            filters=command(BotCommands.PingCommand)
            & CustomFilters.authorized
            & ~CustomFilters.blacklisted,
        )
    )
    bot.add_handler(
        MessageHandler(
            bot_help,
            filters=command(BotCommands.HelpCommand)
            & CustomFilters.authorized
            & ~CustomFilters.blacklisted,
        )
    )
    bot.add_handler(
        MessageHandler(
            stats,
            filters=command(BotCommands.StatsCommand)
            & CustomFilters.authorized
            & ~CustomFilters.blacklisted,
        )
    )
    LOGGER.info(f"WZML-X Bot [@{bot_name}] Started!")
    if user:
        LOGGER.info(f"WZ's User [@{user.me.username}] Ready!")
    signal(SIGINT, exit_clean_up)


async def stop_signals():
    try:
        if user:
            await gather(bot.stop(), user.stop())
        else:
            await bot.stop()
    finally:
        if DATABASE_URL:
            await DbManger.close()


bot_run = bot.loop.run_until_complete
bot_run(main())
bot_run(Event().wait())
bot_run(stop_signals())
