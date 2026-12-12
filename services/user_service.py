
import logging

from config.supabase_client import supabase
from config.line_client import get_profile

logger = logging.getLogger(__name__)


# =====================================
# ユーザー登録
# =====================================

def save_user(user_id):
    """LINEユーザーを登録する。"""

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

    supabase.table("users").insert({
        "user_id": user_id,
        "display_name": display_name,
        "is_joined": False,
    }).execute()

    logger.info(
        "ユーザー登録完了: %s (%s)",
        display_name,
        user_id,
    )

    return True


# =====================================
# ユーザー存在確認
# =====================================

def user_exists(user_id):
    user_id = str(user_id)

    response = (
        supabase.table("users")
        .select("user_id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    return bool(response.data)


# =====================================
# 参加
# =====================================

def join_user(user_id):
    """ユーザーをゲーム参加者に登録する。"""

    user_id = str(user_id)

    if not user_exists(user_id):
        save_user(user_id)

    response = (
        supabase.table("users")
        .update({"is_joined": True})
        .eq("user_id", user_id)
        .execute()
    )

    if not response.data:
        return False

    logger.info("ゲーム参加: %s", user_id)
    return True


# =====================================
# 離脱
# =====================================

def leave_user(user_id):
    """ユーザーを参加者一覧から外す。"""

    user_id = str(user_id)

    response = (
        supabase.table("users")
        .update({"is_joined": False})
        .eq("user_id", user_id)
        .execute()
    )

    if not response.data:
        return False

    logger.info("ゲーム参加解除: %s", user_id)
    return True


# =====================================
# 参加状態確認
# =====================================

def is_joined(user_id):
    user_id = str(user_id)

    response = (
        supabase.table("users")
        .select("is_joined")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not response.data:
        return False

    return bool(response.data[0].get("is_joined"))


# =====================================
# 参加者一覧
# =====================================

def get_all_users():
    """参加登録済みユーザーだけを取得する。"""

    response = (
        supabase.table("users")
        .select("user_id, display_name")
        .eq("is_joined", True)
        .order("created_at")
        .execute()
    )

    return [
        {
            "userId": str(row["user_id"]).strip(),
            "displayName": str(row["display_name"]).strip(),
        }
        for row in (response.data or [])
        if row.get("user_id")
    ]


def get_lobby_users():
    """参加者一覧取得。"""

    return get_all_users()


# =====================================
# 表示名取得
# =====================================

def get_display_name(user_id):
    user_id = str(user_id)

    response = (
        supabase.table("users")
        .select("display_name")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    return str(
        response.data[0]["display_name"]
    ).strip()
