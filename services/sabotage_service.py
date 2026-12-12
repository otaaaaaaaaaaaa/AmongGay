
import logging

from datetime import timedelta

from services.game_state_service import (
    start_sabotage,
    stop_sabotage,
    is_sabotage_active,
    get_value,
    now_jst,
    parse_jst,
)

logger = logging.getLogger(__name__)


# =====================================
# サボタージュ入力待ち管理
# =====================================

waiting_users = set()


def begin_sabotage_input(user_id):
    """ユーザーをサボタージュ入力待ち状態にする。"""

    waiting_users.add(str(user_id))


def waiting_for_text(user_id):
    """ユーザーが入力待ち状態か確認する。"""

    return str(user_id) in waiting_users


def finish_input(user_id):
    """入力待ち状態を解除する。"""

    waiting_users.discard(str(user_id))


# =====================================
# サボタージュ開始
# =====================================

def activate_sabotage(sabotage_text):
    """サボタージュを開始し、終了期限を設定する。"""

    if is_sabotage_active():
        return None

    deadline = now_jst() + timedelta(hours=2)

    start_sabotage(
        sabotage_text,
        deadline,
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
    """サボタージュを解除する。"""

    if not is_sabotage_active():
        return False

    stop_sabotage()

    logger.info("サボタージュ解除")

    return True


# =====================================
# サボタージュ失敗判定
# =====================================

def sabotage_failed():
    """サボタージュの制限時間が終了したか確認する。"""

    if not is_sabotage_active():
        return False

    deadline = get_value("sabotageEndTime")

    if not deadline:
        return False

    deadline = parse_jst(deadline)

    if deadline is None:
        return False

    return now_jst() >= deadline
