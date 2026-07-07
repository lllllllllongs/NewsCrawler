# NewsCrawler configuration
import os

# Project root
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

# Supported news sources
NEWS_SOURCES = {
    "cctv_society": {"label": "社会新闻_央视网", "url": "https://news.cctv.com/society/"},
    "cctv_people": {"label": "人物频道_央视网", "url": "https://people.cctv.com/"},
}

# Default crawler settings
DEFAULT_MAX_COUNT = 20
DEFAULT_TIMEOUT = 15  # seconds
DEFAULT_RETRY = 2

# Ensure directories exist
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
