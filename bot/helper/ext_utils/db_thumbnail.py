#!/usr/bin/env python3

from aiofiles import open as aiopen
from aiofiles.os import path as aiopath, makedirs


async def migrate_legacy_thumbnails(users_collection, thumbnails_collection):
    """Copy old embedded user thumbnails into the dedicated collection once."""
    async for user in users_collection.find({"thumb": {"$exists": True, "$ne": b""}}):
        thumb = user.get("thumb")
        if thumb:
            await thumbnails_collection.update_one(
                {"_id": user["_id"]},
                {"$setOnInsert": {"data": thumb}},
                upsert=True,
            )


async def restore_thumbnails(thumbnails_collection, user_data):
    rows = thumbnails_collection.find({})
    async for row in rows:
        uid = row["_id"]
        data = row.get("data")
        if not data:
            continue
        if not await aiopath.exists("Thumbnails"):
            await makedirs("Thumbnails")
        path = f"Thumbnails/{uid}.jpg"
        async with aiopen(path, "wb+") as thumb_file:
            await thumb_file.write(data)
        user_data.setdefault(uid, {})["thumb"] = path


async def save_thumbnail(thumbnails_collection, user_id, path=None):
    if path and await aiopath.exists(path):
        async with aiopen(path, "rb") as thumb_file:
            data = await thumb_file.read()
        await thumbnails_collection.update_one(
            {"_id": user_id}, {"$set": {"data": data}}, upsert=True
        )
    else:
        await thumbnails_collection.delete_one({"_id": user_id})
