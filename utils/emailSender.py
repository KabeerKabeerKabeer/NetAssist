import asyncio
import logging
import json
import smtplib
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime
from core.config import settings

logger = logging.getLogger("NetAssistEmailSender")

def build_lead_email_html(lead_data: dict) -> str:
    """
    Constructs a responsive, professional HTML email template for NETSOL Customer Support.
    """
    name = lead_data.get("name", "N/A")
    company = lead_data.get("company", "N/A")
    business_type = lead_data.get("business_type", "N/A")
    service_required = lead_data.get("service_required", "Not Specified")
    country = lead_data.get("country", "N/A")
    phone = lead_data.get("phone", "N/A")
    email = lead_data.get("email", "N/A")
    comments = lead_data.get("comments", "None")
    timestamp = lead_data.get("timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f6f9; margin: 0; padding: 20px; color: #333; }}
            .container {{ max-width: 650px; background-color: #ffffff; margin: 0 auto; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.1); border: 1px solid #e1e8ed; }}
            .header {{ background-color: #0b192c; color: #ffffff; padding: 24px; text-align: center; }}
            .header h2 {{ margin: 0; font-size: 22px; letter-spacing: 0.5px; }}
            .header p {{ margin: 5px 0 0 0; font-size: 13px; color: #00d2ff; font-weight: 600; }}
            .content {{ padding: 25px; }}
            .lead-table {{ width: 100%; border-collapse: collapse; margin-top: 15px; }}
            .lead-table th {{ text-align: left; background-color: #f8fafc; padding: 10px 14px; color: #475569; font-size: 13px; font-weight: 600; border-bottom: 2px solid #e2e8f0; width: 35%; }}
            .lead-table td {{ padding: 12px 14px; border-bottom: 1px solid #e2e8f0; font-size: 14px; color: #1e293b; }}
            .comments-box {{ background-color: #f8fafc; border-left: 4px solid #00d2ff; padding: 12px 16px; margin-top: 15px; border-radius: 0 4px 4px 0; font-style: italic; color: #334155; }}
            .footer {{ background-color: #f1f5f9; padding: 15px; text-align: center; font-size: 12px; color: #64748b; border-top: 1px solid #e2e8f0; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h2>NETSOL Technologies</h2>
                <p>⚡ New Customer Lead & Inquiry Forwarded</p>
            </div>
            <div class="content">
                <p>Hello Customer Support Team,</p>
                <p>A new query request has been submitted through <strong>NetAssist AI Chatbot</strong>. Below are the contact details collected from the user:</p>
                
                <table class="lead-table">
                    <tr><th>Customer Name</th><td><strong>{name}</strong></td></tr>
                    <tr><th>Company Name</th><td>{company}</td></tr>
                    <tr><th>Business Type</th><td>{business_type}</td></tr>
                    <tr><th>Service Required</th><td>{service_required}</td></tr>
                    <tr><th>Country of Business</th><td>{country}</td></tr>
                    <tr><th>Contact Phone</th><td><a href="tel:{phone}">{phone}</a></td></tr>
                    <tr><th>Email Address</th><td><a href="mailto:{email}">{email}</a></td></tr>
                    <tr><th>Submission Time</th><td>{timestamp}</td></tr>
                </table>

                <h4 style="margin-top: 20px; color: #1e293b;">Additional Comments / Notes:</h4>
                <div class="comments-box">{comments}</div>

                <p style="margin-top: 25px; font-size: 13px; color: #64748b;">Please follow up with the customer as soon as possible.</p>
            </div>
            <div class="footer">
                Automated Lead Dispatch System • NETSOL Technologies NetAssist Assistant
            </div>
        </div>
    </body>
    </html>
    """
    return html_content

def build_lead_email_text(lead_data: dict) -> str:
    """
    Constructs plain-text fallback content.
    """
    return f"""
NETSOL Technologies - New Customer Lead & Inquiry

A new customer request has been submitted through NetAssist AI Chatbot.

Customer Details:
-----------------
Name: {lead_data.get('name', 'N/A')}
Company: {lead_data.get('company', 'N/A')}
Business Type: {lead_data.get('business_type', 'N/A')}
Service Required: {lead_data.get('service_required', 'Not Specified')}
Country: {lead_data.get('country', 'N/A')}
Contact Phone: {lead_data.get('phone', 'N/A')}
Email: {lead_data.get('email', 'N/A')}
Submission Time: {lead_data.get('timestamp', datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}

Additional Comments:
{lead_data.get('comments', 'None')}

Please follow up with the customer promptly.
"""

def _send_via_resend(lead_data: dict, html_body: str, text_body: str) -> bool:
    """Sends email using Resend API (HTTP POST)."""
    api_key = settings.resendApiKey.strip()
    receiver = settings.supportEmail.strip()
    if not api_key:
        return False
    try:
        url = "https://api.resend.com/emails"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        # On Resend free tier, 'from' MUST be onboarding@resend.dev unless a custom domain is added
        payload = {
            "from": "onboarding@resend.dev",
            "to": [receiver],
            "subject": f"[NetAssist Lead] Inquiry from {lead_data.get('name', 'Customer')} ({lead_data.get('company', 'N/A')})",
            "html": html_body,
            "text": text_body
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
        with urllib.request.urlopen(req, timeout=10) as response:
            if response.status in [200, 201, 202]:
                print(f"[EMAIL SENDER] Successfully dispatched email via Resend API to {receiver}")
                return True
    except Exception as e:
        print(f"[EMAIL SENDER] Resend API failed: {e}")
        if "403" in str(e):
            print("[EMAIL SENDER] Note: Resend free tier allows sending ONLY to the email address used to register your Resend account.")
    return False

def _send_via_sendgrid(lead_data: dict, html_body: str, text_body: str) -> bool:
    """Sends email using SendGrid API (HTTP POST)."""
    api_key = settings.sendgridApiKey.strip()
    receiver = settings.supportEmail.strip()
    if not api_key:
        return False
    try:
        url = "https://api.sendgrid.com/v3/mail/send"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "personalizations": [{"to": [{"email": receiver}]}],
            "from": {"email": settings.senderEmail.strip() or "no-reply@netsoltech.com", "name": "NetAssist Lead Dispatch"},
            "subject": f"[NetAssist Lead] Inquiry from {lead_data.get('name', 'Customer')} ({lead_data.get('company', 'N/A')})",
            "content": [
                {"type": "text/plain", "value": text_body},
                {"type": "text/html", "value": html_body}
            ]
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
        with urllib.request.urlopen(req, timeout=10) as response:
            if response.status in [200, 202]:
                print(f"[EMAIL SENDER] Successfully dispatched email via SendGrid API to {receiver}")
                return True
    except Exception as e:
        print(f"[EMAIL SENDER] SendGrid API failed: {e}")
    return False

def _send_via_smtp(lead_data: dict, html_body: str, text_body: str) -> bool:
    """Sends email using standard SMTP server connection (SSL Port 465 or TLS Port 587)."""
    sender = settings.senderEmail.strip()
    password = settings.senderPassword.strip()
    receiver = settings.supportEmail.strip()
    smtp_host = settings.smtpServer.strip()
    port = settings.smtpPort

    if not sender or not password:
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[NetAssist Lead] Inquiry from {lead_data.get('name', 'Customer')} ({lead_data.get('company', 'N/A')})"
    msg["From"] = sender
    msg["To"] = receiver

    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    # 1. Try SSL (Port 465) first (highly reliable across all networks & ISPs)
    try:
        server = smtplib.SMTP_SSL(smtp_host, 465 if port == 587 else port, timeout=10)
        server.login(sender, password)
        server.sendmail(sender, [receiver], msg.as_string())
        server.quit()
        print(f"[EMAIL SENDER] Successfully dispatched email via SMTP SSL (Port 465) to {receiver}")
        return True
    except Exception as ssl_err:
        print(f"[EMAIL SENDER] SMTP SSL attempt failed: {ssl_err}")

    # 2. Fallback to TLS (Port 587)
    try:
        server = smtplib.SMTP(smtp_host, 587, timeout=10)
        server.ehlo()
        server.starttls()
        server.login(sender, password)
        server.sendmail(sender, [receiver], msg.as_string())
        server.quit()
        print(f"[EMAIL SENDER] Successfully dispatched email via SMTP TLS (Port 587) to {receiver}")
        return True
    except Exception as e:
        print(f"[EMAIL SENDER] SMTP TLS dispatch failed: {e}")
    return False

def send_lead_email_sync(lead_data: dict):
    """
    Synchronous worker method that tries API -> SMTP -> Safe Console Logger.
    """
    html_body = build_lead_email_html(lead_data)
    text_body = build_lead_email_text(lead_data)

    # 1. Try Resend API
    if settings.resendApiKey:
        if _send_via_resend(lead_data, html_body, text_body):
            return

    # 2. Try SendGrid API
    if settings.sendgridApiKey:
        if _send_via_sendgrid(lead_data, html_body, text_body):
            return

    # 3. Try SMTP
    if settings.senderEmail and settings.senderPassword:
        if _send_via_smtp(lead_data, html_body, text_body):
            return

    # 4. Fallback: Safe Console Logger (Ensures dev environment never loses lead data or crashes)
    print("\n=======================================================")
    print("[NETASSIST LEAD EMAIL GENERATED & LOGGED]")
    print(f"To: {settings.supportEmail}")
    print(f"Subject: [NetAssist Lead] Inquiry from {lead_data.get('name', 'Customer')}")
    print("-------------------------------------------------------")
    print(text_body.strip())
    print("=======================================================\n")

async def send_lead_email_async(lead_data: dict):
    """
    Non-blocking async launcher that offloads sending logic to a background thread.
    Guarantees sub-second latency for the chatbot response.
    """
    try:
        await asyncio.to_thread(send_lead_email_sync, lead_data)
    except Exception as e:
        logger.error(f"[EMAIL SENDER] Async dispatch error: {e}")
