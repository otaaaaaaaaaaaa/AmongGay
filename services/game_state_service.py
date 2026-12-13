import json
import logging

from datetime import datetime, timedelta, timezone

from config.supabase_client import supabase


logger = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9))


# =====================================
# 時刻処理
# =====================================

def now_jst():
    return datetime.now(JST)


def parse_jst(value):
    if not value:
        return None

    if isinstance(value, datetime):
        result = value
    else:
        try:
            result = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )
        except (ValueError, TypeError):
            return None

    if result.tzinfo is None:
        result = result.replace(tzinfo=JST)

    return result.astimezone(JST)


def _to_iso(value):
    if isinstance(value, datetime):
        return value.astimezone(JST).isoformat()

    return str(value)


# =====================================
# 基本的なゲーム状態
# =====================================

def get_value(key, default=None):
    try:
        result = (
            supabase.table("game_state")
            .select("value")
            .eq("key", str(key))
            .limit(1)
            .execute()
        )

        if not result.data:
            return default

        return result.data[0].get("value", default)

    except Exception:
        logger.exception(
            "ゲーム状態の取得に失敗しました: %s",
            key
        )
        return default


def set_value(key, value):
    try:
        if isinstance(value, datetime):
            value = _to_iso(value)
        elif isinstance(value, (dict, list)):
            value = json.dumps(
                value,
                ensure_ascii=False
            )
        elif value is None:
            value = ""

        (
            supabase.table("game_state")
            .upsert(
                {
                    "key": str(key),
                    "value": str(value),
                    "updated_at": now_jst().isoformat()
                },
                on_conflict="key"
            )
            .execute()
        )

        return True

    except Exception:
        logger.exception(
            "ゲーム状態の保存に失敗しました: %s",
            key
        )
        return False


def delete_value(key):
    try:
        (
            supabase.table("game_state")
            .delete()
            .eq("key", str(key))
            .execute()
        )
        return True

    except Exception:
        logger.exception(
            "ゲーム状態の削除に失敗しました: %s",
            key
        )
        return False


# =====================================
# 初期化
# =====================================

DEFAULT_GAME_STATE = {
    "status": "waiting",
    "groupId": "",
    "totalTasks": "0",
    "completedTasks": "0",
    "meetingActive": "false",
    "meetingEndTime": "",
    "sabotageActive": "false",
    "sabotageText": "",
    "sabotageEndTime": "",
    "pendingKill": "",
    "richMenuIds": "{}",
}


def reset_game_state():
    """
    ゲーム状態を初期化する。

    groupId と Rich Menu ID は維持する。
    """

    preserved = {
        "groupId": get_value("groupId", ""),
        "richMenuIds": get_value(
            "richMenuIds",
            "{}"
        )
    }

    for key, value in DEFAULT_GAME_STATE.items():
        if key in preserved:
            continue

        set_value(key, value)

    set_value("groupId", preserved["groupId"])
    set_value(
        "richMenuIds",
        preserved["richMenuIds"]
    )

    return True


# =====================================
# タスク進捗
# =====================================

def get_total_tasks():
    try:
        return int(get_value("totalTasks", "0"))
    except (TypeError, ValueError):
        return 0


def get_completed_tasks():
    try:
        return int(
            get_value("completedTasks", "0")
        )
    except (TypeError, ValueError):
        return 0


def set_total_tasks(count):
    return set_value(
        "totalTasks",
        max(0, int(count))
    )


def set_completed_tasks(count):
    return set_value(
        "completedTasks",
        max(0, int(count))
    )


def increment_completed_tasks(amount=1):
    """
    全体のタスク完了数を増やす。
    """

    current = get_completed_tasks()
    total = get_total_tasks()

    updated = min(
        current + max(0, int(amount)),
        total
    )

    return set_completed_tasks(updated)


# =====================================
# 会議
# =====================================

def start_meeting(end_time):
    if is_meeting_active():
        return False

    if not set_value("meetingEndTime", end_time):
        return False

    if not set_value("meetingActive", "true"):
        set_value("meetingEndTime", "")
        return False

    return True


def stop_meeting():
    set_value("meetingActive", "false")
    set_value("meetingEndTime", "")

    return True


def is_meeting_active():
    return (
        str(
            get_value("meetingActive", "false")
        ).lower() == "true"
    )


def get_meeting_end_time():
    return parse_jst(
        get_value("meetingEndTime", "")
    )


# =====================================
# サボタージュ
# =====================================

def start_sabotage(text, end_time):
    if is_sabotage_active():
        return False

    set_value("sabotageText", text)
    set_value("sabotageEndTime", end_time)

    if not set_value("sabotageActive", "true"):
        set_value("sabotageText", "")
        set_value("sabotageEndTime", "")
        return False

    return True


def stop_sabotage():
    set_value("sabotageActive", "false")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")

    return True


def is_sabotage_active():
    return (
        str(
            get_value("sabotageActive", "false")
        ).lower() == "true"
    )


def get_sabotage_end_time():
    return parse_jst(
        get_value("sabotageEndTime", "")
    )


# =====================================
# イベント履歴
# =====================================

def add_game_event(event_type, message):
    """
    ゲーム中の出来事を履歴として保存する。
    """

    try:
        result = (
            supabase.table("game_events")
            .insert({
                "event_type": str(event_type),
                "message": str(message),
                "created_at": now_jst().isoformat()
            })
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception(
            "ゲームイベントの保存に失敗しました"
        )
        return False


def get_game_events(limit=3):
    try:
        result = (
            supabase.table("game_events")
            .select("*")
            .order(
                "created_at",
                desc=True
            )
            .limit(max(1, int(limit)))
            .execute()
        )

        return result.data or []

    except Exception:
        logger.exception(
            "ゲームイベントの取得に失敗しました"
        )
        return []


def clear_game_events():
    try:
        (
            supabase.table("game_events")
            .delete()
            .neq("id", -1)
            .execute()
        )

        return True

    except Exception:
        logger.exception(
            "ゲームイベントの初期化に失敗しました"
        )
        return False


# =====================================
# リッチメニューID
# =====================================

def get_rich_menu_ids():
    raw = get_value(
        "richMenuIds",
        "{}"
    )

    if isinstance(raw, dict):
        return raw

    try:
        result = json.loads(raw or "{}")

        if isinstance(result, dict):
            return result

        return {}

    except (ValueError, TypeError):
        return {}


def save_rich_menu_ids(menu_ids):
    if not isinstance(menu_ids, dict):
        return False

    return set_value(
        "richMenuIds",
        menu_ids
    )


# =====================================
# ゲーム状態の確認
# =====================================

def is_game_running():
    return (
        get_value("status", "waiting")
        == "running"
    )


def set_game_running():
    return set_value("status", "running")


def set_game_waiting():
    return set_value("status", "waiting")
