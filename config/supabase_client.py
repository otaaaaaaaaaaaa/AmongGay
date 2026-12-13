import logging

from supabase import create_client

from config.settings import (
    SUPABASE_URL,
    SUPABASE_KEY,
)

logger = logging.getLogger(__name__)


# =====================================
# Supabase接続
# =====================================

if not SUPABASE_URL:
    raise RuntimeError(
        "環境変数 SUPABASE_URL が設定されていません。"
    )

if not SUPABASE_KEY:
    raise RuntimeError(
        "環境変数 SUPABASE_KEY が設定されていません。"
    )


try:
    supabase = create_client(
        SUPABASE_URL,
        SUPABASE_KEY,
    )

    logger.info("Supabaseへの接続クライアントを初期化しました")

except Exception as error:
    logger.exception("Supabaseの初期化に失敗しました")

    raise RuntimeError(
        "Supabaseの初期化に失敗しました。"
    ) from error
