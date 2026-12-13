
import logging

from config.supabase_client import supabase
from config.line_client import get_profile

logger = logging.getLogger(__name__)


def user_exists(user_id):
    if not user_id:
        return False

    response = (
        supabase.table("users")
        .select("user_id")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )

    return bool(response.data)


def save_user(user_id):
    if not user_id:
        return False

    user_id = str(user_id)

    if user_exists(user_id):
        return False

    profile = get_profile(user_id)

    display_name = (
        profile.display_name
        if profile
        else "Unknown"
    )

    response = (
        supabase.table("users")
        .insert({
            "user_id": user_id,
            "display_name": display_name,
            "is_joined": False,
        })
        .execute()
    )

    if not response.data:
        return False

    logger.info("ユーザー登録: %s", user_id)

    return True


def join_user(user_id):
    user_id = str(user_id)

    if not user_exists(user_id):
        save_user(user_id)

    if not user_exists(user_id):
        return False

    response = (
        supabase.table("users")
        .update({"is_joined": True})
        .eq("user_id", user_id)
        .execute()
    )

    if not response.data:
        return False

    logger.info("参加登録: %s", user_id)

    return True


def leave_user(user_id):
    user_id = str(user_id)

    response = (
        supabase.table("users")
        .update({"is_joined": False})
        .eq("user_id", user_id)
        .execute()
    )

    if not response.data:
        return False

    logger.info("参加解除: %s", user_id)

    return True


def is_joined(user_id):
    response = (
        supabase.table("users")
        .select("is_joined")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )

    if not response.data:
        return False

    return bool(
        response.data[0].get("is_joined")
    )


def get_all_users():
    response = (
        supabase.table("users")
        .select("user_id, display_name")
        .eq("is_joined", True)
        .order("created_at")
        .execute()
    )

    return [
        {
            "userId": str(row["user_id"]),
            "displayName": str(row["display_name"]),
        }
        for row in (response.data or [])
    ]


def get_lobby_users():
    return get_all_users()


def get_display_name(user_id):
    response = (
        supabase.table("users")
        .select("display_name")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return response.data[0].get("display_name")
