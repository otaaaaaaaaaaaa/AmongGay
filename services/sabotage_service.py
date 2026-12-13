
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


# =====================================
# 入力待ち管理
# =====================================

def begin_sabotage_input(user_id):
    waiting_users.add(str(user_id))


def waiting_for_text(user_id):
    return str(user_id) in waiting_users


def finish_input(user_id):
    waiting_users.discard(str(user_id))


# =====================================
# サボタージュ開始
# =====================================

def activate_sabotage(sabotage_text):
    if is_sabotage_active():
        return None

    sabotage_text = str(sabotage_text).strip()

    if not sabotage_text:
        return None

    deadline = now_jst() + timedelta(hours=2)

    start_sabotage(
        sabotage_text,
        deadline
    )

    add_game_event(
        f"サボタージュ発生：{sabotage_text}"
    )

    logger.info(
        "サボタージュ開始: %s",
        sabotage_text
    )

    return deadline


# =====================================
# サボタージュ解除
# =====================================

def resolve_sabotage():
    if not is_sabotage_active():
        return False

    stop_sabotage()

    add_game_event("サボタージュが解除されました")

    logger.info("サボタージュ解除")

    return True


# =====================================
# サボタージュ失敗判定
# =====================================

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
