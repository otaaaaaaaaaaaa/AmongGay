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

waiting_users = set()


def begin_sabotage_input(user_id):
    waiting_users.add(str(user_id))


def waiting_for_text(user_id):
    return str(user_id) in waiting_users


def finish_input(user_id):
    waiting_users.discard(str(user_id))


def clear_waiting_users():
    waiting_users.clear()


def activate_sabotage(sabotage_text):
    if is_sabotage_active():
        return None

    sabotage_text = str(sabotage_text).strip()

    if not sabotage_text:
        return None

    deadline = now_jst() + timedelta(hours=2)

    start_sabotage(sabotage_text, deadline)

    try:
        add_game_event(
            f"サボタージュ発生: {sabotage_text}"
        )
    except Exception:
        logger.exception("サボタージュ履歴の記録に失敗しました。")

    logger.info("サボタージュ開始: %s", sabotage_text)

    return deadline


def resolve_sabotage():
    if not is_sabotage_active():
        return False

    sabotage_text = get_value("sabotageText")

    stop_sabotage()

    try:
        add_game_event(
            f"サボタージュ解決: {sabotage_text or '内容不明'}"
        )
    except Exception:
        logger.exception("サボタージュ解決履歴の記録に失敗しました。")

    logger.info("サボタージュ解除")

    return True


def sabotage_failed():
    if not is_sabotage_active():
        return False

    deadline = get_value("sabotageEndTime")

    if not deadline:
        return False

    deadline = parse_jst(deadline)

    if deadline is None:
        return False

    return now_jst() >= deadline
