
import os
from dotenv import load_dotenv

load_dotenv()

# =====================================
# LINE Bot
# =====================================

CHANNEL_ACCESS_TOKEN = os.getenv("CHANNEL_ACCESS_TOKEN")
CHANNEL_SECRET = os.getenv("CHANNEL_SECRET")
ADMIN_ID = os.getenv("ADMIN_ID")

# =====================================
# Google Sheets（移行完了まで一時的に維持）
# =====================================

SPREADSHEET_NAME = os.getenv("SPREADSHEET_NAME")

# =====================================
# Supabase
# =====================================

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
