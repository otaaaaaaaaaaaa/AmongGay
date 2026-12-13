
import json
import logging

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config.supabase_client import supabase


logger = logging.getLogger(__name__)

JST = ZoneInfo("Asia/Tokyo")

EVENT_HISTORY_LIMIT = 30
EVENT_DISPLAY_LIMIT = 3


# =====================================
# 日時処理
# =====================================

def now_jst():
    return datetime.now(JST)


def format_jst(value):
    if value is None:
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)

    return value.astimezone(JST).isoformat(
        timespec="seconds"
    )


def parse_jst(value):
    if not value:
        return None

    try:
        result = datetime.fromisoformat(str(value))

        if result.tzinfo is None:
            result = result.replace(tzinfo=JST)

        return result.astimezone(JST)

    except (ValueError, TypeError):
        logger.exception(
            "日時の変換に失敗しました: %s",
            value
        )
        return None


# =====================================
# ゲーム状態の基本操作
# =====================================

def get_state():
    response = (
        supabase
        .table("game_state")
        .select("key, value")
        .execute()
    )

    return {
        str(row["key"]): row.get("value", "")
        for row in (response.data or [])
    }


def get_value(key):
    response = (
        supabase
        .table("game_state")
        .select("value")
        .eq("key", str(key))
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return response.data[0].get("value")


def set_value(key, value):
    if value is None:
        value = ""

    supabase.table("game_state").upsert(
        {
            "key": str(key),
            "value": str(value),
            "updated_at": now_jst().isoformat(),
        },
        on_conflict="key"
    ).execute()


# =====================================
# イベント履歴
# =====================================

def add_game_event(event_text):
    """イベント履歴に新しい記録を追加する。"""

    if not event_text:
        return

    current = get_value("eventHistory")

    try:
        history = json.loads(current) if current else []

    except (json.JSONDecodeError, TypeError):
        history = []

    if not isinstance(history, list):
        history = []

    event = {
        "text": str(event_text),
        "createdAt": format_jst(now_jst()),
    }

    history.insert(0, event)

    history = history[:EVENT_HISTORY_LIMIT]

    set_value(
        "eventHistory",
        json.dumps(history, ensure_ascii=False)
    )

    logger.info(
        "ゲームイベントを記録しました: %s",
        event_text
    )


def get_game_events(limit=EVENT_DISPLAY_LIMIT):
    """新しい順にイベント履歴を取得する。"""

    try:
        limit = max(
            0,
            min(int(limit), EVENT_HISTORY_LIMIT)
        )

    except (TypeError, ValueError):
        limit = EVENT_DISPLAY_LIMIT

    current = get_value("eventHistory")

    if not current:
        return []

    try:
        history = json.loads(current)

    except (json.JSONDecodeError, TypeError):
        logger.exception(
            "イベント履歴の読み込みに失敗しました"
        )
        return []

    if not isinstance(history, list):
        return []

    return history[:limit]


def clear_game_events():
    """イベント履歴を初期化する。"""

    set_value("eventHistory", "[]")

    logger.info(
        "ゲームイベント履歴を初期化しました"
    )


# =====================================
# ゲーム状態の初期化
# =====================================

def reset_game_state():
    """ゲーム進行情報を初期化する。"""

    group_id = get_value("groupId")

    keys = [
        "status",
        "imposterCount",
        "meetingActive",
        "meetingEndTime",
        "sabotageActive",
        "sabotageText",
        "sabotageEndTime",
        "totalTasks",
        "completedTasks",
        "pendingKillUserId",
        "pendingKillDisplayName",
        "pendingKillKillerId",
        "pendingKillNotifyAt",
        "eventHistory",
    ]

    for key in keys:
        set_value(key, "")

    clear_game_events()

    if group_id:
        set_value("groupId", group_id)

    logger.info("ゲーム状態を初期化しました")


# =====================================
# Rich Menu ID
# =====================================

def save_rich_menu_ids(
    common_id,
    crew_id,
    imposter_id
):
    """作成済みRich MenuのIDを保存する。"""

    set_value("richMenuCommonId", common_id)
    set_value("richMenuCrewId", crew_id)
    set_value("richMenuImposterId", imposter_id)


def get_rich_menu_ids():
    """保存済みRich Menu IDを取得する。"""

    return {
        "common": get_value("richMenuCommonId"),
        "crew": get_value("richMenuCrewId"),
        "imposter": get_value("richMenuImposterId"),
    }


# =====================================
# 殺害通知予約
# =====================================

def schedule_kill_notification(
    user_id,
    display_name,
    killer_id
):
    """5分後の殺害通知を予約する。"""

    notify_at = now_jst() + timedelta(minutes=5)

    set_value("pendingKillUserId", user_id)
    set_value("pendingKillDisplayName", display_name)
    set_value("pendingKillKillerId", killer_id)

    set_value(
        "pendingKillNotifyAt",
        format_jst(notify_at)
    )

    logger.info(
        "殺害通知を5分後に予約しました: %s",
        display_name
    )

    return notify_at


def get_pending_kill_notification():
    user_id = get_value("pendingKillUserId")
    display_name = get_value("pendingKillDisplayName")
    killer_id = get_value("pendingKillKillerId")
    notify_at = get_value("pendingKillNotifyAt")

    if not any([
        user_id,
        display_name,
        killer_id,
        notify_at,
    ]):
        return None

    return {
        "userId": user_id,
        "displayName": display_name,
        "killerId": killer_id,
        "notifyAt": parse_jst(notify_at),
    }


def clear_pending_kill_notification():
    keys = [
        "pendingKillUserId",
        "pendingKillDisplayName",
        "pendingKillKillerId",
        "pendingKillNotifyAt",
    ]

    for key in keys:
        set_value(key, "")

    logger.info("殺害通知予約を削除しました")


# =====================================
# 会議
# =====================================

def start_meeting(end_time):
    set_value("meetingActive", "TRUE")
    set_value(
        "meetingEndTime",
        format_jst(end_time)
    )

    logger.info("会議を開始しました")


def stop_meeting():
    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")

    logger.info("会議を終了しました")


def is_meeting_active():
    return (
        str(get_value("meetingActive")).upper()
        == "TRUE"
    )


# =====================================
# サボタージュ
# =====================================

def start_sabotage(sabotage_text, end_time):
    set_value("sabotageActive", "TRUE")
    set_value("sabotageText", sabotage_text)

    set_value(
        "sabotageEndTime",
        format_jst(end_time)
    )

    logger.info("サボタージュを開始しました")


def stop_sabotage():
    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")

    logger.info("サボタージュを終了しました")


def is_sabotage_active():
    return (
        str(get_value("sabotageActive")).upper()
        == "TRUE"
    )


# =====================================
# 全体タスク進捗
# =====================================

def set_total_tasks(value):
    set_value("totalTasks", int(value))


def get_total_tasks():
    try:
        return int(get_value("totalTasks") or 0)

    except (ValueError, TypeError):
        return 0


def set_completed_tasks(value):
    set_value("completedTasks", int(value))


def get_completed_tasks():
    try:
        return int(get_value("completedTasks") or 0)

    except (ValueError, TypeError):
        return 0


def increment_completed_tasks():
    current = get_completed_tasks()

    new_value = current + 1

    set_completed_tasks(new_value)

    return new_value
