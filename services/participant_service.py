import logging

from services.user_service import (
    save_user,
    get_user,
    get_all_users,
    get_display_name,
    join_user,
    leave_user,
    is_user_joined,
    get_lobby_users,
    clear_lobby,
)

logger = logging.getLogger(__name__)


# =====================================
# 参加者取得
# =====================================

def get_participants():
    """
    ロビー参加者を取得する。
    """

    return get_lobby_users()


def get_all_participants():
    """
    登録済みユーザーをすべて取得する。
    """

    return get_all_users()


def participant_exists(user_id):
    """
    ロビーに参加しているか確認する。
    """

    return is_user_joined(user_id)


def get_participant_count():
    """
    ロビー参加者数を取得する。
    """

    return len(get_participants())


# =====================================
# 参加・離脱
# =====================================

def add_participant(user_id, display_name):
    """
    ユーザーを登録してロビーに参加させる。
    """

    user_id = str(user_id)

    if not save_user(user_id, display_name):
        return False

    return join_user(user_id)


def remove_participant(user_id):
    """
    ロビーから離脱させる。
    """

    return leave_user(user_id)


def clear_participants():
    """
    ロビー参加者を全員解除する。
    """

    return clear_lobby()


# =====================================
# 参加者情報
# =====================================

def get_participant(user_id):
    """
    指定ユーザーの情報を取得する。
    """

    return get_user(user_id)


def get_participant_name(user_id):
    """
    指定ユーザーの表示名を取得する。
    """

    return get_display_name(user_id)
