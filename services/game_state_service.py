
import json
import logging

from datetime import datetime, timedelta, timezone

from config.supabase_client import supabase

logger = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9))


# =========================================================
# 日時
# =========================================================

def now_jst():
    return datetime.now(JST)


def format_jst(value=None):
    if value is None:
        value = now_jst()

    if isinstance(value, str):
        value = datetime.fromisoformat(value)

    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)
    else:
        value = value.astimezone(JST)

    return value.isoformat(timespec="seconds")


def parse_jst(value):
    if value in (None, ""):
        return None

    if isinstance(value, datetime):
        result = value
    else:
        try:
            result = datetime.fromisoformat(str(value).strip())
        except (TypeError, ValueError):
            return None

    if result.tzinfo is None:
        result = result.replace(tzinfo=JST)
    else:
        result = result.astimezone(JST)

    return result


# =========================================================
# 基本状態
# =========================================================

def get_state():
    response = (
        supabase
        .table("game_state")
        .select("key,value")
        .execute()
    )

    return {
        str(row["key"]): row.get("value", "")
        for row in (response.data or [])
        if row.get("key") is not None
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

    (
        supabase
        .table("game_state")
        .upsert(
            {
                "key": str(key),
                "value": str(value),
                "updated_at": now_jst().isoformat(),
            },
            on_conflict="key",
        )
        .execute()
    )


def delete_value(key):
    (
        supabase
        .table("game_state")
        .delete()
        .eq("key", str(key))
        .execute()
    )


def reset_game_state():
    """
    ゲーム固有の状態を初期化する。
    groupIdとRich Menu IDは維持する。
    """

    preserved_keys = {
        "groupId",
        "richMenuIds",
    }

    state = get_state()

    for key in state:
        if key not in preserved_keys:
            delete_value(key)

    set_value("status", "waiting")
    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")
    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")
    set_value("totalTasks", 0)
    set_value("completedTasks", 0)

    clear_pending_kill_notification()


# =========================================================
# 殺害予約
# =========================================================

def schedule_kill_notification(
    user_id,
    display_name,
    killer_id,
):
    """
    殺害処理とグループ通知を5分後に行う予約。
    """

    notify_at = now_jst() + timedelta(minutes=5)

    set_value("pendingKillUserId", user_id)
    set_value("pendingKillDisplayName", display_name)
    set_value("pendingKillKillerId", killer_id)
    set_value(
        "pendingKillNotifyAt",
        format_jst(notify_at),
    )

    return notify_at


def get_pending_kill_notification():
    notify_at = parse_jst(
        get_value("pendingKillNotifyAt")
    )

    if notify_at is None:
        return None

    user_id = get_value("pendingKillUserId")
    display_name = get_value("pendingKillDisplayName")
    killer_id = get_value("pendingKillKillerId")

    if not user_id or not display_name or not killer_id:
        return None

    return {
        "userId": str(user_id),
        "displayName": str(display_name),
        "killerId": str(killer_id),
        "notifyAt": notify_at,
    }


def clear_pending_kill_notification():
    set_value("pendingKillUserId", "")
    set_value("pendingKillDisplayName", "")
    set_value("pendingKillKillerId", "")
    set_value("pendingKillNotifyAt", "")


# =========================================================
# 会議
# =========================================================

def start_meeting(end_time):
    set_value("meetingActive", "TRUE")
    set_value("meetingEndTime", format_jst(end_time))


def stop_meeting():
    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")


def is_meeting_active():
    return str(
        get_value("meetingActive") or ""
    ).upper() == "TRUE"


# =========================================================
# サボタージュ
# =========================================================

def start_sabotage(sabotage_text, end_time):
    set_value("sabotageActive", "TRUE")
    set_value("sabotageText", sabotage_text)
    set_value("sabotageEndTime", format_jst(end_time))


def stop_sabotage():
    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")


def is_sabotage_active():
    return str(
        get_value("sabotageActive") or ""
    ).upper() == "TRUE"


# =========================================================
# タスク進捗
# =========================================================

def get_total_tasks():
    value = get_value("totalTasks")

    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def get_completed_tasks():
    value = get_value("completedTasks")

    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def set_total_tasks(value):
    set_value("totalTasks", int(value))


def set_completed_tasks(value):
    set_value("completedTasks", int(value))


def increment_completed_tasks():
    current = get_completed_tasks()
    set_completed_tasks(current + 1)


# =========================================================
# イベント履歴
# =========================================================

def get_game_events(limit=3):
    try:
        raw = get_value("gameEvents")

        if not raw:
            return []

        events = json.loads(raw)

        if not isinstance(events, list):
            return []

        return events[-max(1, int(limit)):][::-1]

    except Exception:
        logger.exception("イベント履歴の取得に失敗しました。")
        return []


def add_game_event(message):
    try:
        raw = get_value("gameEvents")
        events = json.loads(raw) if raw else []

        if not isinstance(events, list):
            events = []

        events.append({
            "message": str(message),
            "time": format_jst(),
        })

        events = events[-30:]

        set_value(
            "gameEvents",
            json.dumps(events, ensure_ascii=False),
        )

    except Exception:
        logger.exception("イベント履歴の保存に失敗しました。")


# =========================================================
# Rich Menu ID
# =========================================================

def save_rich_menu_ids(menu_ids):
    set_value(
        "richMenuIds",
        json.dumps(menu_ids, ensure_ascii=False),
    )


def get_rich_menu_ids():
    raw = get_value("richMenuIds")

    if not raw:
        return {}

    try:
        result = json.loads(raw)
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        logger.exception("Rich Menu IDの読み込みに失敗しました。")
        return {}
