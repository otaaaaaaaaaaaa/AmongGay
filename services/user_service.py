import logging

from config.supabase_client import supabase
from config.line_client import get_profile


logger = logging.getLogger(__name__)

TABLE_NAME = "users"


def user_exists(user_id):
    """
    ユーザーがusersテーブルに存在するか確認する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("user_id")
            .eq("user_id", str(user_id))
            .limit(1)
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ユーザー存在確認に失敗しました")
        return False


def save_user(user_id):
    """
    LINEプロフィールを取得してユーザーを登録する。
    既存ユーザーの場合は表示名を更新する。
    """

    user_id = str(user_id)

    try:
        profile = get_profile(user_id)
        display_name = profile.display_name or "Unknown"

        data = {
            "user_id": user_id,
            "display_name": display_name,
        }

        result = (
            supabase.table(TABLE_NAME)
            .upsert(
                data,
                on_conflict="user_id"
            )
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ユーザー登録に失敗しました")
        return False


def join_user(user_id):
    """
    ロビーに参加する。
    """

    user_id = str(user_id)

    try:
        if not user_exists(user_id):
            if not save_user(user_id):
                return False

        result = (
            supabase.table(TABLE_NAME)
            .update({"is_joined": True})
            .eq("user_id", user_id)
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ロビー参加に失敗しました")
        return False


def leave_user(user_id):
    """
    ロビーから離脱する。
    """

    user_id = str(user_id)

    try:
        result = (
            supabase.table(TABLE_NAME)
            .update({"is_joined": False})
            .eq("user_id", user_id)
            .execute()
        )

        return bool(result.data)

    except Exception:
        logger.exception("ロビー離脱に失敗しました")
        return False


def is_joined(user_id):
    """
    ユーザーがロビーに参加しているか確認する。
    """

    user_id = str(user_id)

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("is_joined")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )

        if not result.data:
            return False

        return bool(
            result.data[0].get("is_joined", False)
        )

    except Exception:
        logger.exception("参加状態の取得に失敗しました")
        return False


def get_all_users():
    """
    ロビー参加中のユーザー一覧を取得する。
    """

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("user_id, display_name")
            .eq("is_joined", True)
            .order("created_at")
            .execute()
        )

        return [
            {
                "userId": str(row["user_id"]),
                "displayName": row.get(
                    "display_name",
                    "Unknown"
                ),
            }
            for row in (result.data or [])
        ]

    except Exception:
        logger.exception("参加者一覧の取得に失敗しました")
        return []


def get_lobby_users():
    """
    ロビー参加者一覧を取得する。
    get_all_usersとの互換用。
    """

    return get_all_users()


def get_display_name(user_id):
    """
    ユーザーの表示名を取得する。
    """

    user_id = str(user_id)

    try:
        result = (
            supabase.table(TABLE_NAME)
            .select("display_name")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )

        if not result.data:
            return "Unknown"

        return result.data[0].get(
            "display_name",
            "Unknown"
        )

    except Exception:
        logger.exception("表示名の取得に失敗しました")
        return "Unknown"
