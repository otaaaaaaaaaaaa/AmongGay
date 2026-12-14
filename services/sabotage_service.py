import logging
from datetime import timedelta

from services.game_state_service import (
    start_sabotage,
    stop_sabotage,
    is_sabotage_active,
    get_value,
    now_jst,
    parse_jst,
    add_game_event,
)

logger = logging.getLogger(__name__)


# =====================================
# 入力待ち管理
# =====================================

waiting_users = set()


def begin_sabotage_input(user_id):
    """
    サボタージュ内容の入力待ちにする。
    """

    waiting_users.add(str(user_id))


def waiting_for_text(user_id):
    """
    入力待ちかどうかを確認する。
    """

    return str(user_id) in waiting_users


def finish_input(user_id):
    """
    入力待ち状態を解除する。
    """

    waiting_users.discard(str(user_id))


def clear_waiting_users():
    """
    全員の入力待ち状態を解除する。
    """

    waiting_users.clear()


# =====================================
# サボタージュ開始
# =====================================

SABOTAGE_DURATION_HOURS = 2


def activate_sabotage(text):
    """
    サボタージュを開始する。
    """

    text = str(text).strip()

    if not text:
        return {
            "success": False,
            "message": "サボタージュ内容が入力されていません。",
        }

    if is_sabotage_active():
        return {
            "success": False,
            "message": "すでにサボタージュが発生しています。",
        }

    now = now_jst()

    end_time = now + timedelta(
        hours=SABOTAGE_DURATION_HOURS
    )

    try:
        start_sabotage(
            text,
            end_time,
        )

        add_game_event(
            "sabotage",
            f"サボタージュ発生：{text}",
        )

        logger.info(
            "サボタージュ開始: %s",
            text,
        )

        return {
            "success": True,
            "message": "サボタージュを開始しました。",
            "text": text,
            "end_time": end_time,
        }

    except Exception:
        logger.exception("サボタージュ開始に失敗しました")

        return {
            "success": False,
            "message": "サボタージュの開始に失敗しました。",
        }


# =====================================
# サボタージュ解除
# =====================================

def resolve_sabotage():
    """
    サボタージュを解除する。
    """

    if not is_sabotage_active():
        return {
            "success": False,
            "message": "現在サボタージュは発生していません。",
        }

    try:
        stop_sabotage()

        add_game_event(
            "sabotage_end",
            "サボタージュが解除されました。",
        )

        logger.info("サボタージュ解除")

        return {
            "success": True,
            "message": "サボタージュを解除しました。",
        }

    except Exception:
        logger.exception("サボタージュ解除に失敗しました")

        return {
            "success": False,
            "message": "サボタージュの解除に失敗しました。",
        }


# =====================================
# 時間切れ判定
# =====================================

def sabotage_failed():
    """
    サボタージュの制限時間が過ぎたか判定する。
    """

    if not is_sabotage_active():
        return False

    end_time_value = get_value("sabotageEndAt")

    if not end_time_value:
        return False

    try:
        end_time = parse_jst(end_time_value)

        if end_time is None:
            return False

        if now_jst() >= end_time:
            return True

    except Exception:
        logger.exception("サボタージュ時間切れ判定に失敗しました")

    return False
