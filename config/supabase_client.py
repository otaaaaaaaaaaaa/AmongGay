
import logging

from supabase import create_client
from config.settings import SUPABASE_URL, SUPABASE_KEY

logger = logging.getLogger(__name__)

if not SUPABASE_URL:
    raise RuntimeError(
        "環境変数 SUPABASE_URL が設定されていません"
    )

if not SUPABASE_KEY:
    raise RuntimeError(
        "環境変数 SUPABASE_KEY が設定されていません"
    )

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)

logger.info("Supabase接続設定完了")
