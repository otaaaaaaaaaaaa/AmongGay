
import logging

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config.supabase_client import supabase

logger = logging.getLogger(__name__)

JST = ZoneInfo("Asia/Tokyo")


# =====================================
# 日時処理
# =====================================

def now_jst():
    """
    現在の日本時間を取得する。
    """

    return datetime.now(JST)


def format_jst(value):
    """
    datetimeをISO8601形式の文字列に変換する。
    """

    if value is None:
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)

    return value.astimezone(JST).isoformat(timespec="seconds")


def parse_jst(value):
    """
    ISO8601形式の文字列を日本時間のdatetimeに変換する。
    """

    if not value:
        return None

    try:
        result = datetime.fromisoformat(str(value))

        if result.tzinfo is None:
            result = result.replace(tzinfo=JST)

        return result.astimezone(JST)

    except (ValueError, TypeError):
        logger.exception("日時の変換に失敗しました: %s", value)
        return None


# =====================================
# ゲーム状態取得
# =====================================

def get_state():
    """
    game_stateテーブルの全データを取得する。

    戻り値：
    {
        "status": "running",
        "groupId": "...",
        ...
    }
    """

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


# =====================================
# 個別の状態取得
# =====================================

def get_value(key):
    """
    指定したキーの値を取得する。
    存在しない場合はNone。
    """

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


# =====================================
# 個別の状態保存
# =====================================

def set_value(key, value):
    """
    指定したキーの値を保存する。
    既存のキーがあれば更新する。
    """

    if value is None:
        value = ""

    supabase.table("game_state").upsert(
        {
            "key": str(key),
            "value": str(value),
            "updated_at": now_jst().isoformat()
        },
        on_conflict="key"
    ).execute()


# =====================================
# ゲーム状態の初期化
# =====================================

def reset_game_state():
    """
    ゲーム終了時などにゲーム関連の状態を初期化する。

    groupIdは維持する。
    """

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
        "pendingKillNotifyAt"
    ]

    for key in keys:
        set_value(key, "")

    if group_id:
        set_value("groupId", group_id)

    logger.info("ゲーム状態を初期化しました")


# =====================================
# キル通知予約
# =====================================

def schedule_kill_notification(
    user_id,
    display_name,
    killer_id
):
    """
    キル通知を10分後に予約する。

    戻り値：
    通知予定日時（datetime）
    """

    notify_at = now_jst() + timedelta(minutes=10)

    set_value("pendingKillUserId", user_id)
    set_value("pendingKillDisplayName", display_name)
    set_value("pendingKillKillerId", killer_id)
    set_value(
        "pendingKillNotifyAt",
        format_jst(notify_at)
    )

    logger.info(
        "キル通知を予約しました: %s",
        display_name
    )

    return notify_at


# =====================================
# キル通知予約取得
# =====================================

def get_pending_kill_notification():
    """
    予約中のキル通知を取得する。

    戻り値：
    {
        "userId": "...",
        "displayName": "...",
        "killerId": "...",
        "notifyAt": datetime
    }

    予約がない場合はNone。
    """

    user_id = get_value("pendingKillUserId")
    display_name = get_value("pendingKillDisplayName")
    killer_id = get_value("pendingKillKillerId")
    notify_at = get_value("pendingKillNotifyAt")

    if not any([
        user_id,
        display_name,
        killer_id,
        notify_at
    ]):
        return None

    return {
        "userId": user_id,
        "displayName": display_name,
        "killerId": killer_id,
        "notifyAt": parse_jst(notify_at)
    }


# =====================================
# キル通知予約削除
# =====================================

def clear_pending_kill_notification():
    """
    キル通知予約を削除する。
    """

    set_value("pendingKillUserId", "")
    set_value("pendingKillDisplayName", "")
    set_value("pendingKillKillerId", "")
    set_value("pendingKillNotifyAt", "")

    logger.info("キル通知予約を削除しました")


# =====================================
# 会議状態
# =====================================

def start_meeting(end_time):
    """
    会議を開始する。
    """

    set_value("meetingActive", "TRUE")
    set_value(
        "meetingEndTime",
        format_jst(end_time)
    )

    logger.info("会議を開始しました")


def stop_meeting():
    """
    会議を終了する。
    """

    set_value("meetingActive", "FALSE")
    set_value("meetingEndTime", "")

    logger.info("会議を終了しました")


def is_meeting_active():
    """
    会議中かどうかを取得する。
    """

    return (
        str(get_value("meetingActive")).upper()
        == "TRUE"
    )


# =====================================
# サボタージュ状態
# =====================================

def start_sabotage(sabotage_text, end_time):
    """
    サボタージュを開始する。
    """

    set_value("sabotageActive", "TRUE")
    set_value("sabotageText", sabotage_text)
    set_value(
        "sabotageEndTime",
        format_jst(end_time)
    )

    logger.info("サボタージュを開始しました")


def stop_sabotage():
    """
    サボタージュを終了する。
    """

    set_value("sabotageActive", "FALSE")
    set_value("sabotageText", "")
    set_value("sabotageEndTime", "")

    logger.info("サボタージュを終了しました")


def is_sabotage_active():
    """
    サボタージュ中かどうかを取得する。
    """

    return (
        str(get_value("sabotageActive")).upper()
        == "TRUE"
    )


# =====================================
# タスク総数
# =====================================

def set_total_tasks(value):
    """
    全体のタスク総数を設定する。
    """

    set_value("totalTasks", int(value))


def get_total_tasks():
    """
    全体のタスク総数を取得する。
    """

    try:
        return int(get_value("totalTasks") or 0)
    except (ValueError, TypeError):
        return 0


# =====================================
# 完了済みタスク数
# =====================================

def set_completed_tasks(value):
    """
    全体の完了タスク数を設定する。
    """

    set_value("completedTasks", int(value))


def get_completed_tasks():
    """
    全体の完了タスク数を取得する。
    """

    try:
        return int(get_value("completedTasks") or 0)
    except (ValueError, TypeError):
        return 0


# =====================================
# 完了済みタスク数の加算
# =====================================

def increment_completed_tasks():
    """
    全体の完了タスク数を1増やす。
    """

    current = get_completed_tasks()

    set_completed_tasks(current + 1)

    return current + 1
