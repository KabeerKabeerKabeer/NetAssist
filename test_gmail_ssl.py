import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

sender = "netassistlead@gmail.com"
password = "ocyu hqya augj neyi"
receiver = "i232625@isb.nu.edu.pk"

print("Testing Gmail SMTP SSL (Port 465)...")
try:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "[NETASSIST TEST] Direct Gmail Test"
    msg["From"] = sender
    msg["To"] = receiver
    msg.attach(MIMEText("This is a direct Gmail SMTP SSL test.", "plain"))

    server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10)
    server.login(sender, password)
    server.sendmail(sender, [receiver], msg.as_string())
    server.quit()
    print("SUCCESS! Gmail SMTP SSL sent email to", receiver)
except Exception as e:
    print("FAILED Gmail SSL:", e)

print("\nTesting Gmail SMTP TLS (Port 587)...")
try:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "[NETASSIST TEST] Direct Gmail TLS Test"
    msg["From"] = sender
    msg["To"] = receiver
    msg.attach(MIMEText("This is a direct Gmail SMTP TLS test.", "plain"))

    server = smtplib.SMTP("smtp.gmail.com", 587, timeout=10)
    server.ehlo()
    server.starttls()
    server.login(sender, password)
    server.sendmail(sender, [receiver], msg.as_string())
    server.quit()
    print("SUCCESS! Gmail SMTP TLS sent email to", receiver)
except Exception as e:
    print("FAILED Gmail TLS:", e)
