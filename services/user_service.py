
import logging

from config.supabase_client import supabase
from config.line_client import get_profile

logger = logging.getLogger(__name__)


# =====================================
# 全ユーザー取得
# =====================================

def get_all_users():
    """
    登録されている全ユーザーを取得する。

    戻り値は既存コードとの互換性を保つため、
    userId / displayName 形式にする。
    """

    response = (
        supabase
        .table("users")
        .select("user_id, display_name")
        .execute()
    )

    return [
        {
            "userId": str(row["user_id"]).strip(),
            "displayName": str(row["display_name"]).strip()
        }
        for row in (response.data or [])
        if row.get("user_id")
    ]


# =====================================
# ユーザー存在確認
# =====================================

def user_exists(user_id):
    """
    指定されたLINEユーザーIDが
    登録済みか確認する。
    """

    user_id = str(user_id)

    response = (
        supabase
        .table("users")
        .select("user_id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    return bool(response.data)


# =====================================
# ユーザー登録
# =====================================

def save_user(user_id):
    """
    LINEユーザーを登録する。

    すでに登録されている場合はFalse。
    新規登録できた場合はTrue。
    """

    user_id = str(user_id)

    if user_exists(user_id):
        return False

    # LINEプロフィール取得
    profile = get_profile(user_id)

    display_name = (
        profile.display_name
        if profile
        else "Unknown"
    )

    # Supabaseに登録
    supabase.table("users").insert({
        "user_id": user_id,
        "display_name": display_name
    }).execute()

    logger.info(
        "ユーザー登録完了: %s (%s)",
        display_name,
        user_id
    )

    return True


# =====================================
# 表示名取得
# =====================================

def get_display_name(user_id):
    """
    LINEユーザーIDから表示名を取得する。
    """

    user_id = str(user_id)

    response = (
        supabase
        .table("users")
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
