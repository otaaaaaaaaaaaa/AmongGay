
import os

from dotenv import load_dotenv

load_dotenv()


# =====================================
# LINE Messaging API
# =====================================

CHANNEL_ACCESS_TOKEN = os.getenv("CHANNEL_ACCESS_TOKEN")
CHANNEL_SECRET = os.getenv("CHANNEL_SECRET")

# LINE_CHANNEL_形式との互換性
LINE_CHANNEL_ACCESS_TOKEN = CHANNEL_ACCESS_TOKEN
LINE_CHANNEL_SECRET = CHANNEL_SECRET


# =====================================
# 管理者
# =====================================

ADMIN_ID = os.getenv("ADMIN_ID")


# =====================================
# Supabase
# =====================================

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")


# =====================================
# Google Sheets（移行完了まで残す）
# =====================================

SPREADSHEET_NAME = os.getenv("SPREADSHEET_NAME")
