import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from utils.emailSender import send_lead_email_sync
from core.config import settings

def test():
    print("Testing Live Email Dispatch...")
    print(f"RESEND_API_KEY: {settings.resendApiKey[:6]}***")
    print(f"SENDER_EMAIL: {settings.senderEmail}")
    print(f"SENDER_PASSWORD: {'*' * len(settings.senderPassword)}")
    print(f"SUPPORT_EMAIL: {settings.supportEmail}")

    lead_data = {
        "name": "Live Test User",
        "company": "NETSOL Demo Company",
        "business_type": "Automotive Finance",
        "service_required": "Transcend Platform",
        "country": "Pakistan",
        "phone": "+92 300 1234567",
        "email": "test@netsoltech.com",
        "comments": "This is a live test lead email verification.",
        "timestamp": "2026-07-23 12:26:00"
    }

    print("\n--- ATTEMPTING DISPATCH ---")
    send_lead_email_sync(lead_data)

if __name__ == "__main__":
    test()
