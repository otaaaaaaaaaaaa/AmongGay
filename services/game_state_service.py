import json
import logging
from datetime import datetime, timedelta, timezone

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


# =====================================
# 基本設定
# =====================================

JST = timezone(timedelta(hours=9))

MAX_GAME_EVENTS = 30

KILL_NOTIFICATION_DELAY_MINUTES = 5


# =====================================
# 日時処理
# =====================================

def now_jst():
    """
    現在時刻を日本時間で取得する。
    """

    return datetime.now(JST)


def parse_jst(value):
    """
    日時文字列を日本時間のdatetimeに変換する。
    """

    if value is None or value == "":
        return None

    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )
        except (ValueError, TypeError):
            logger.warning("日時の変換に失敗しました: %s", value)
            return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=JST)

    return dt.astimezone(JST)


def _format_datetime(value):
    """
    保存用の日時文字列に変換する。
    """

    if value is None:
        return ""

    if isinstance(value, str):
        parsed = parse_jst(value)
        if parsed is None:
            return value
        value = parsed

    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)

    return value.astimezone(JST).isoformat()


# =====================================
# ゲーム状態の基本操作
# =====================================

def get_value(key, default=None):
    """
    game_stateから値を取得する。
    """

    try:
        result = (
            supabase
            .table("game_state")
            .select("value")
            .eq("key", str(key))
            .limit(1)
            .execute()
        )

        if not result.data:
            return default

        value = result.data[0].get("value")

        if value is None or value == "":
            return default

        return value

    except Exception:
        logger.exception(
            "ゲーム状態の取得に失敗しました: %s",
            key
        )
        return default


def set_value(key, value):
    """
    game_stateに値を保存する。
    """

    try:
        if value is None:
            value = ""

        if not isinstance(value, str):
            value = str(value)

        (
            supabase
            .table("game_state")
            .upsert({
                "key": str(key),
                "value": value,
                "updated_at": now_jst().isoformat(),
            })
            .execute()
        )

        return True

    except Exception:
        logger.exception(
            "ゲーム状態の保存に失敗しました: %s",
            key
        )
        return False


# =====================================
# ゲーム状態の初期化
# =====================================

def reset_game_state():
    """
    ゲーム開始時にゲーム関連の状態を初期化する。

    リッチメニューIDは保持する。
    """

    initial_values = {
        "status": "starting",
        "groupId": "",
        "totalTasks": "0",
        "completedTasks": "0",

        "meetingActive": "false",
        "meetingEndAt": "",

        "sabotageActive": "false",
        "sabotageText": "",
        "sabotageEndAt": "",

        "pendingKillNotification": "",

        "gameEvents": "[]",
    }

    success = True

    for key, value in initial_values.items():
        if not set_value(key, value):
            success = False

    logger.info("ゲーム状態を初期化しました")

    return success


# =====================================
# 全体タスク進捗
# =====================================

def get_total_tasks():
    """
    全体のタスク総数を取得する。
    """

    try:
        return max(0, int(get_value("totalTasks", "0")))
    except (TypeError, ValueError):
        return 0


def get_completed_tasks():
    """
    全体の完了タスク数を取得する。
    """

    try:
        return max(0, int(get_value("completedTasks", "0")))
    except (TypeError, ValueError):
        return 0


def set_total_tasks(count):
    """
    全体のタスク総数を設定する。
    """

    try:
        count = max(0, int(count))
    except (TypeError, ValueError):
        return False

    return set_value("totalTasks", count)


def set_completed_tasks(count):
    """
    全体の完了タスク数を設定する。
    """

    try:
        count = max(0, int(count))
    except (TypeError, ValueError):
        return False

    total = get_total_tasks()
    count = min(count, total)

    return set_value("completedTasks", count)


def increment_completed_tasks():
    """
    全体の完了タスク数を1増やす。
    """

    completed = get_completed_tasks()
    total = get_total_tasks()

    if completed >= total:
        return completed

    completed += 1

    if set_value("completedTasks", completed):
        return completed

    return get_completed_tasks()


# =====================================
# ゲームイベント履歴
# =====================================

def get_game_events(limit=None):
    """
    イベント履歴を新しい順に取得する。
    """

    raw = get_value("gameEvents", "[]")

    try:
        events = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        logger.warning("イベント履歴の読み込みに失敗しました")
        return []

    if not isinstance(events, list):
        return []

    if limit is not None:
        events = events[:max(0, int(limit))]

    return events


def clear_game_events():
    """
    イベント履歴を初期化する。
    """

    return set_value("gameEvents", "[]")

def add_game_event(message):
    """
    イベント履歴に追加する。
    """

    if message is None:
        return False

    events = get_game_events()

    event = {
        "message": str(message),
        "created_at": now_jst().isoformat(),
    }

    events.insert(0, event)
    events = events[:MAX_GAME_EVENTS]

    try:
        return set_value(
            "gameEvents",
            json.dumps(events, ensure_ascii=False)
        )
    except Exception:
        logger.exception("イベント履歴の保存に失敗しました")
        return False


# =====================================
# 会議管理
# =====================================

def start_meeting(end_time):
    """
    会議を開始する。
    """

    if end_time is None:
        return False

    success = set_value("meetingEndAt", _format_datetime(end_time))

    if not success:
        return False

    success = set_value("meetingActive", "true")

    if success:
        logger.info("会議を開始しました")

    return success


def stop_meeting():
    """
    会議を終了する。
    """

    success = set_value("meetingActive", "false")
    set_value("meetingEndAt", "")

    if success:
        logger.info("会議を終了しました")

    return success


def is_meeting_active():
    """
    会議中かどうかを取得する。
    """

    return str(
        get_value("meetingActive", "false")
    ).lower() == "true"


def get_meeting_end_time():
    """
    会議終了予定時刻を取得する。
    """

    return parse_jst(
        get_value("meetingEndAt")
    )


# =====================================
# サボタージュ管理
# =====================================

def start_sabotage(text, end_time):
    """
    サボタージュを開始する。
    """

    if end_time is None:
        return False

    success = set_value("sabotageText", text)

    if not success:
        return False

    success = set_value(
        "sabotageEndAt",
        _format_datetime(end_time)
    )

    if not success:
        return False

    success = set_value("sabotageActive", "true")

    if success:
        logger.info("サボタージュを開始しました")

    return success


def stop_sabotage():
    """
    サボタージュを解除する。
    """

    success = set_value("sabotageActive", "false")

    set_value("sabotageText", "")
    set_value("sabotageEndAt", "")

    if success:
        logger.info("サボタージュを解除しました")

    return success


def is_sabotage_active():
    """
    サボタージュ中かどうかを取得する。
    """

    return str(
        get_value("sabotageActive", "false")
    ).lower() == "true"


# =====================================
# 殺害通知予約
# =====================================

def schedule_kill_notification(
    target_id,
    target_display_name,
    killer_id,
):
    """
    殺害通知を予約する。

    予約時刻から指定時間後に実行する。
    """

    now = now_jst()

    notify_at = now + timedelta(
        minutes=KILL_NOTIFICATION_DELAY_MINUTES
    )

    pending = {
        "targetId": str(target_id),
        "targetDisplayName": str(target_display_name),
        "killerId": str(killer_id),
        "notifyAt": notify_at.isoformat(),
        "createdAt": now.isoformat(),
    }

    try:
        success = set_value(
            "pendingKillNotification",
            json.dumps(pending, ensure_ascii=False)
        )

        if not success:
            return False

        logger.info(
            "殺害通知を予約しました: %s",
            target_display_name
        )

        return pending

    except Exception:
        logger.exception("殺害通知の予約に失敗しました")
        return False


def get_pending_kill_notification():
    """
    殺害通知の予約情報を取得する。
    """

    raw = get_value("pendingKillNotification")

    if not raw:
        return None

    try:
        pending = json.loads(raw)

        if not isinstance(pending, dict):
            return None

        return pending

    except (json.JSONDecodeError, TypeError):
        logger.warning("殺害予約情報が不正です")
        return None


def clear_pending_kill_notification():
    """
    殺害通知の予約を解除する。
    """

    return set_value(
        "pendingKillNotification",
        ""
    )


# =====================================
# リッチメニューID管理
# =====================================

def get_rich_menu_ids():
    """
    作成済みリッチメニューIDを取得する。
    """

    raw = get_value("richMenuIds", "{}")

    try:
        menu_ids = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}

    if not isinstance(menu_ids, dict):
        return {}

    return menu_ids


def save_rich_menu_ids(menu_ids):
    """
    リッチメニューIDを保存する。
    """

    if not isinstance(menu_ids, dict):
        return False

    try:
        return set_value(
            "richMenuIds",
            json.dumps(menu_ids, ensure_ascii=False)
        )

    except Exception:
        logger.exception("リッチメニューIDの保存に失敗しました")
        return False
