
import os

from dotenv import load_dotenv

load_dotenv()

# LINE
CHANNEL_ACCESS_TOKEN = os.getenv(
    "CHANNEL_ACCESS_TOKEN"
)

CHANNEL_SECRET = os.getenv(
    "CHANNEL_SECRET"
)

# 管理者
ADMIN_ID = os.getenv("ADMIN_ID")

# Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL")

SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# 旧Google Sheets用
# 移行完了後に削除予定
SPREADSHEET_NAME = os.getenv(
    "SPREADSHEET_NAME"
)
