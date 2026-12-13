import logging

from config.supabase_client import supabase

logger = logging.getLogger(__name__)


# =====================================
# ユーザー登録・更新
# =====================================

def save_user(user_id, display_name="Unknown"):
    """
    LINEユーザーを登録・更新する。

    既存ユーザーの参加状態は変更しない。
    """

    user_id = str(user_id)
    display_name = str(display_name or "Unknown")

    try:
        result = (
            supabase
            .table("users")
            .upsert({
                "user_id": user_id,
                "display_name": display_name,
            })
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ユーザー登録に失敗しました")
        return False


def get_user(user_id):
    """
    ユーザー情報を取得する。
    """

    try:
        result = (
            supabase
            .table("users")
            .select("*")
            .eq("user_id", str(user_id))
            .limit(1)
            .execute()
        )

        if not result.data:
            return None

        return result.data[0]

    except Exception:
        logger.exception("ユーザー情報の取得に失敗しました")
        return None


def get_all_users():
    """
    登録済みユーザーをすべて取得する。
    """

    try:
        result = (
            supabase
            .table("users")
            .select("user_id, display_name, is_joined")
            .order("created_at")
            .execute()
        )

        return result.data or []

    except Exception:
        logger.exception("ユーザー一覧の取得に失敗しました")
        return []


def get_display_name(user_id):
    """
    ユーザーの表示名を取得する。
    """

    user = get_user(user_id)

    if not user:
        return "Unknown"

    return user.get("display_name") or "Unknown"


# =====================================
# ロビー参加状態
# =====================================

def join_user(user_id, display_name=None):
    """
    ユーザーをロビー参加状態にする。
    """

    user_id = str(user_id)

    if display_name is not None:
        if not save_user(user_id, display_name):
            return False

    try:
        result = (
            supabase
            .table("users")
            .update({
                "is_joined": True,
            })
            .eq("user_id", user_id)
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ロビー参加処理に失敗しました")
        return False


def leave_user(user_id):
    """
    ユーザーをロビーから離脱させる。
    """

    try:
        result = (
            supabase
            .table("users")
            .update({
                "is_joined": False,
            })
            .eq("user_id", str(user_id))
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ロビー離脱処理に失敗しました")
        return False


def is_user_joined(user_id):
    """
    ユーザーがロビーに参加しているか確認する。
    """

    user = get_user(user_id)

    if not user:
        return False

    return user.get("is_joined") is True


def get_lobby_users():
    """
    ロビー参加中のユーザー一覧を取得する。
    """

    try:
        result = (
            supabase
            .table("users")
            .select("user_id, display_name")
            .eq("is_joined", True)
            .order("created_at")
            .execute()
        )

        return result.data or []

    except Exception:
        logger.exception("ロビー参加者一覧の取得に失敗しました")
        return []


def clear_lobby():
    """
    全ユーザーのロビー参加状態を解除する。
    """

    try:
        result = (
            supabase
            .table("users")
            .update({
                "is_joined": False,
            })
            .neq("user_id", "")
            .execute()
        )

        return result.data is not None

    except Exception:
        logger.exception("ロビー初期化に失敗しました")
        return False
