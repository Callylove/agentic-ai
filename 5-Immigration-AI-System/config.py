import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# Staff routing
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
PETER_EMAIL = os.getenv("PETER_EMAIL", "")

# SMTP — DreamHost (port 587 = STARTTLS)
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", ADMIN_EMAIL)

# Case plan revision limit — raise this in .env if the firm needs more rounds
MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "5"))

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
CASE_PLANS_FILE = os.path.join(DATA_DIR, "case_plans.json")
NAME_REGISTER_FILE = os.path.join(DATA_DIR, "name_register.json")
NOTIFICATIONS_FILE = os.path.join(DATA_DIR, "notifications.json")
