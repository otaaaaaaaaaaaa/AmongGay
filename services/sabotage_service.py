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


# サボタージュ入力待ちのユーザー
waiting_users = set()


# サボタージュの制限時間
SABOTAGE_DURATION_HOURS = 2


def begin_sabotage_input(user_id):
    """
    サボタージュの文章入力を開始する。
    """

    waiting_users.add(str(user_id))


def waiting_for_text(user_id):
    """
    ユーザーがサボタージュ入力待ちか確認する。
    """

    return str(user_id) in waiting_users


def finish_input(user_id):
    """
    入力待ち状態を解除する。
    """

    user_id = str(user_id)

    if user_id in waiting_users:
        waiting_users.remove(user_id)


def clear_waiting_users():
    """
    すべての入力待ち状態を解除する。
    """

    waiting_users.clear()


def activate_sabotage(sabotage_text):
    """
    サボタージュを発動する。
    """

    if is_sabotage_active():
        return None

    sabotage_text = str(
        sabotage_text or ""
    ).strip()

    if not sabotage_text:
        return None

    end_time = (
        now_jst()
        + timedelta(
            hours=SABOTAGE_DURATION_HOURS
        )
    )

    start_sabotage(
        sabotage_text,
        end_time
    )

    add_game_event(
        f"サボタージュ発生：{sabotage_text}"
    )

    return end_time


def resolve_sabotage():
    """
    サボタージュを解除する。
    """

    if not is_sabotage_active():
        return False

    sabotage_text = get_value(
        "sabotageText"
    )

    stop_sabotage()

    add_game_event(
        f"サボタージュが解除されました：{sabotage_text or '内容不明'}"
    )

    return True


def sabotage_failed():
    """
    サボタージュの制限時間が切れたか確認する。
    """

    if not is_sabotage_active():
        return False

    end_time_value = get_value(
        "sabotageEndTime"
    )

    if not end_time_value:
        return False

    end_time = parse_jst(
        end_time_value
    )

    if not end_time:
        return False

    return now_jst() >= end_time
