
import os

# Telegram private bot settings
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("CHAT_ID", "").strip()

# TON API settings
TONCENTER_API_KEY = os.getenv("TONCENTER_API_KEY", "").strip()
TONAPI_TOKEN = os.getenv("TONAPI_TOKEN", "").strip()

# Scanner settings
SCAN_INTERVAL_MINUTES = 30
RECHECK_INTERVAL_HOURS = 6

# Project database
DATABASE_FILE = "ton_radar.db"

# Project scoring
MIN_CREDIBILITY_SCORE = 0
MAX_CREDIBILITY_SCORE = 100

# Telegram settings
TELEGRAM_ENABLED = True
PRIVATE_CHAT_ONLY = True

# Scanner limits
MAX_PROJECTS_PER_RUN = 100
REQUEST_TIMEOUT = 20

# Logging
LOG_LEVEL = "INFO"
