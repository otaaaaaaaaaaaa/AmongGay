import os
import logging

logger = logging.getLogger(__name__)


def _get_env(*names, default=None):
    """
    複数候補の環境変数から最初に設定された値を取得する。
    """

    for name in names:
        value = os.getenv(name)

        if value is not None and value.strip():
            return value.strip()

    return default


# =====================================
# LINE設定
# =====================================

LINE_CHANNEL_ACCESS_TOKEN = _get_env(
    "LINE_CHANNEL_ACCESS_TOKEN",
    "CHANNEL_ACCESS_TOKEN",
)

LINE_CHANNEL_SECRET = _get_env(
    "LINE_CHANNEL_SECRET",
    "CHANNEL_SECRET",
)


# =====================================
# 管理者設定
# =====================================

ADMIN_ID = _get_env(
    "ADMIN_ID",
    "ADMIN_USER_ID",
)

if not ADMIN_ID:
    logger.warning(
        "ADMIN_ID または ADMIN_USER_ID が設定されていません。"
        "管理者専用操作は利用できません。"
    )


# =====================================
# ゲーム設定
# =====================================

try:
    IMPOSTER_COUNT = max(
        1,
        int(_get_env("IMPOSTER_COUNT", default="1")),
    )
except (TypeError, ValueError):
    IMPOSTER_COUNT = 3


# =====================================
# Supabase設定
# =====================================

SUPABASE_URL = _get_env(
    "SUPABASE_URL",
)

SUPABASE_KEY = _get_env(
    "SUPABASE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
)
