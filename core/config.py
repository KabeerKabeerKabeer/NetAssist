import os
from dotenv import load_dotenv

# Ensure environment variables are loaded from the root .env file
load_dotenv(override=True)

def get_config_val(key: str, default: str = "") -> str:
    """Helper that checks os.getenv first, falling back to st.secrets if running on Streamlit Cloud."""
    val = os.getenv(key)
    if val:
        return val
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default

class AppSettings:
    def __init__(self):
        # 1. API Credentials
        self.geminiApiKey = get_config_val("GEMINI_API_KEY")
        if not self.geminiApiKey:
            raise ValueError("CRITICAL: GEMINI_API_KEY environment variable is missing.")

        # 2. Local File System Paths
        self.dbPath = get_config_val("DATABASE_PATH", "data/companyData.db")
        self.chromaStoragePath = get_config_val("CHROMA_STORAGE_PATH", "data/chromaStorage")
        self.employeeJsonPath = get_config_val("EMPLOYEE_JSON_PATH", "data/employeeProfiles.json")

        # 3. Scraper & Background Task Settings
        self.scraperBaseUrl = get_config_val("SCRAPER_BASE_URL", "https://netsoltech.com/")
        self.scraperMaxPages = int(get_config_val("SCRAPER_MAX_PAGES", "40"))
        self.syncIntervalHours = int(get_config_val("SYNC_INTERVAL_HOURS", "12"))

        # 4. Vector Database Configurations
        self.chromaCollectionName = get_config_val("CHROMA_COLLECTION_NAME", "netsolWebsite")

        # 5. Email & Lead Generation Configurations
        self.resendApiKey = get_config_val("RESEND_API_KEY", "")
        self.sendgridApiKey = get_config_val("SENDGRID_API_KEY", "")
        self.smtpServer = get_config_val("SMTP_SERVER", "smtp.gmail.com")
        self.smtpPort = int(get_config_val("SMTP_PORT", "587"))
        self.senderEmail = get_config_val("SENDER_EMAIL", "")
        self.senderPassword = get_config_val("SENDER_PASSWORD", "")
        self.supportEmail = get_config_val("SUPPORT_EMAIL", "support@netsoltech.com")
        self.jwtSecretKey = get_config_val("JWT_SECRET_KEY", "netsol_hybrid_intelligence_jwt_secret_key_2026")

# Instantiate a single global configuration instance to share across modules
settings = AppSettings()