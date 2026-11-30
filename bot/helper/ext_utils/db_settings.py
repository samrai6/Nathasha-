#!/usr/bin/env python3

DEFAULT_FS_DUMP_CHANNELS = [
    {"id": -1002638576408, "title": "Dump Channel 1"},
    {"id": -1002768484256, "title": "Dump Channel 2"},
    {"id": -1002327754723, "title": "Dump Channel 3"},
    {"id": -1001987788841, "title": "Dump Channel 4"},
    {"id": -1003294686985, "title": "Dump Channel 5"},
    {"id": -1003168185513, "title": "Dump Channel 6"},
    {"id": -1002850867487, "title": "Dump Channel 7"},
]


async def load_bot_settings(settings_collection, legacy_collection, bot_id):
    settings = await settings_collection.find_one({"_id": bot_id})
    if settings is None:
        legacy = await legacy_collection.find_one({"_id": bot_id}) or {}
        saved_dumps = legacy.get("FS_DUMP_CHANNELS", [])
        dumps = {int(item["id"]): item for item in DEFAULT_FS_DUMP_CHANNELS}
        for item in saved_dumps:
            dumps[int(item["id"])] = item
        settings = {
            "_id": bot_id,
            "FS_SOURCE_CHANNEL": legacy.get("FS_SOURCE_CHANNEL"),
            "FS_DUMP_CHANNELS": list(dumps.values()),
            "LEECH_ENABLED": legacy.get("LEECH_ENABLED", True),
        }
        await settings_collection.insert_one(settings)
    settings.pop("_id", None)
    settings.setdefault("FS_SOURCE_CHANNEL", None)
    settings.setdefault("FS_DUMP_CHANNELS", list(DEFAULT_FS_DUMP_CHANNELS))
    settings.setdefault("LEECH_ENABLED", True)
    return settings


async def save_bot_settings(settings_collection, bot_id, values):
    await settings_collection.update_one(
        {"_id": bot_id}, {"$set": values}, upsert=True
    )
