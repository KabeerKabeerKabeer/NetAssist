import re
import asyncio
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime
from utils.emailSender import send_lead_email_async

BUSINESS_TYPE_OPTIONS = {
    "1": "Asset Finance & Leasing",
    "2": "Automotive Finance",
    "3": "Banking & Financial Services",
    "4": "Technology & IT Services",
    "5": "Healthcare / Retail / Manufacturing",
    "6": "Other"
}

SERVICE_OPTIONS = {
    "1": "Transcend Retail & Wholesale Platform",
    "2": "Appian Low-Code Solutions",
    "3": "AWS Cloud & DevOps Services",
    "4": "Professional IT Services & Consulting",
    "5": "Custom Software Development",
    "6": "Not Specified (Skipped)"
}

class LeadSession:
    def __init__(self):
        self.step: int = 1
        self.data: Dict[str, str] = {}

class LeadFormManager:
    """
    Manages active lead generation sessions, slot-filling steps, input validation,
    and automatic background email dispatching.
    """
    def __init__(self):
        self._sessions: Dict[str, LeadSession] = {}

    def _get_session_key(self, chat_history: List[Dict[str, str]]) -> str:
        """Derives a session key based on history or fallback."""
        if not chat_history:
            return "default_session"
        # Combine early user messages as a deterministic session identifier
        first_msg = chat_history[0].get("content", "")[:30]
        return f"session_{hash(first_msg)}"

    def is_contact_inquiry(self, user_query: str) -> bool:
        """
        Detects general contact inquiries, office queries, or representative contact requests.
        Matches stems and common typos like 'representatibe', 'represenative', etc.
        """
        clean_q = user_query.lower().strip()
        contact_stems = [
            "contact", "get in touch", "how to reach", "phone number", "email address",
            "office address", "headquarters", "representat", "represen", "speak with someone",
            "talk to someone", "connect with someone"
        ]
        return any(stem in clean_q for stem in contact_stems)

    def is_lead_trigger(self, user_query: str, chat_history: List[Dict[str, str]]) -> bool:
        """
        Determines if the query initiates or advances the automated lead form workflow.
        Triggers:
        1. Explicit initiation request ("start automated request", "forward my query", "connect me right now").
        2. Affirmative response ("yes", "yep", "sure", "start", "please", "okay") following a contact prompt.
        """
        clean_q = user_query.lower().strip()
        
        # 1. Explicit form triggers
        explicit_triggers = [
            "forward my query", "forward a query", "start automated", "fill form",
            "send query", "connect me directly", "forward details", "submit query"
        ]
        if any(trigger in clean_q for trigger in explicit_triggers):
            return True

        # 2. Contextual affirmative or start command following a contact offer
        affirmative_words = ["yes", "yeah", "yep", "sure", "please do", "please", "ok", "okay", "start", "begin", "connect me", "get in touch"]
        is_affirmative = any(clean_q == word or clean_q.startswith(word + " ") for word in affirmative_words)
        
        if is_affirmative:
            if chat_history:
                last_assistant_msg = ""
                for msg in reversed(chat_history):
                    if msg.get("role") == "assistant":
                        last_assistant_msg = msg.get("content", "").lower()
                        break
                if any(w in last_assistant_msg for w in ["representative", "contact", "forward", "reply", "automated request"]):
                    return True
            else:
                # If query is a single word affirmative like 'yes' or 'start', trigger directly
                if clean_q in ["yes", "start", "begin", "connect me"]:
                    return True

        return False

    def is_lead_in_progress(self, chat_history: List[Dict[str, str]]) -> bool:
        """Checks if a lead form process is currently ongoing for this conversation."""
        key = self._get_session_key(chat_history)
        if key in self._sessions and self._sessions[key].step <= 8:
            return True
            
        # History inspection fallback
        if chat_history:
            last_assistant_msg = ""
            for msg in reversed(chat_history):
                if msg.get("role") == "assistant":
                    last_assistant_msg = msg.get("content", "")
                    break
            if "Step " in last_assistant_msg and "of 8" in last_assistant_msg and "submitted successfully" not in last_assistant_msg:
                return True
        return False

    def reset_session(self, chat_history: List[Dict[str, str]]):
        key = self._get_session_key(chat_history)
        if key in self._sessions:
            del self._sessions[key]

    def _extract_history_state(self, chat_history: List[Dict[str, str]]) -> Tuple[int, Dict[str, str]]:
        """Reconstructs state if server restarted mid-questionnaire."""
        step = 1
        data = {}
        for msg in chat_history:
            content = msg.get("content", "")
            role = msg.get("role")
            if role == "assistant":
                match = re.search(r"Step (\d+) of 8", content)
                if match:
                    step = int(match.group(1))
        return step, data

    def process_turn(self, user_query: str, chat_history: List[Dict[str, str]]) -> str:
        """
        Main slot-filling state machine engine.
        Processes the user's input for the current step and advances to the next step.
        """
        clean_q = user_query.strip()
        key = self._get_session_key(chat_history)

        # Handle Cancellation
        if clean_q.lower() in ["cancel", "exit", "stop", "nevermind", "quit", "abort"]:
            self.reset_session(chat_history)
            return "The contact request procedure has been cancelled. How else can I assist you with NETSOL Technologies today?"

        # Retrieve or initialize active session
        if key not in self._sessions:
            # Try history reconstruction
            hist_step, hist_data = self._extract_history_state(chat_history)
            session = LeadSession()
            session.step = hist_step
            session.data = hist_data
            self._sessions[key] = session
        else:
            session = self._sessions[key]

        # Check if initiating new procedure
        if self.is_lead_trigger(user_query, chat_history) and session.step == 1 and not session.data:
            session.step = 1
            return (
                "Great! I will help connect you directly with a NETSOL Technologies representative. "
                "Please answer a few quick details so our customer support team can assist you.\n\n"
                "**Step 1 of 8:** What is your **full name**?\n\n"
                "*(You can type **'cancel'** at any time to exit)*"
            )

        current_step = session.step

        # Step 1: Processing Name
        if current_step == 1:
            if len(clean_q) < 2:
                return "Please enter a valid name.\n\n**Step 1 of 8:** What is your **full name**?"
            session.data["name"] = clean_q
            session.step = 2
            return f"Thank you, **{clean_q}**!\n\n**Step 2 of 8:** What is your **company or organization name**?"

        # Step 2: Processing Company Name
        elif current_step == 2:
            session.data["company"] = clean_q
            session.step = 3
            options_text = "\n".join([f"{k}. {v}" for k, v in BUSINESS_TYPE_OPTIONS.items()])
            return (
                f"Got it! **{clean_q}**.\n\n"
                "**Step 3 of 8:** What is your **business type / industry**?\n\n"
                f"You can select a number or type your own:\n{options_text}"
            )

        # Step 3: Processing Business Type
        elif current_step == 3:
            b_type = BUSINESS_TYPE_OPTIONS.get(clean_q, clean_q)
            session.data["business_type"] = b_type
            session.step = 4
            svc_text = "\n".join([f"{k}. {v}" for k, v in SERVICE_OPTIONS.items()])
            return (
                f"Understood: **{b_type}**.\n\n"
                "**Step 4 of 8:** What **type of service** are you interested in? *(Optional)*\n\n"
                f"Select a number, type your service, or enter **'skip'**:\n{svc_text}"
            )

        # Step 4: Processing Service Required (Optional)
        elif current_step == 4:
            if clean_q.lower() in ["skip", "none", "no", "n/a", "6"]:
                svc = "Not Specified (Skipped)"
            else:
                svc = SERVICE_OPTIONS.get(clean_q, clean_q)
            session.data["service_required"] = svc
            session.step = 5
            return f"Service noted: **{svc}**.\n\n**Step 5 of 8:** In which **country** is your business operating?"

        # Step 5: Processing Country
        elif current_step == 5:
            session.data["country"] = clean_q
            session.step = 6
            return f"Got it: **{clean_q}**.\n\n**Step 6 of 8:** What is your **contact phone number** (including country code)?"

        # Step 6: Processing Phone Number
        elif current_step == 6:
            session.data["phone"] = clean_q
            session.step = 7
            return f"Phone recorded: **{clean_q}**.\n\n**Step 7 of 8:** What is your **email address**?"

        # Step 7: Processing Email Address (Validation required)
        elif current_step == 7:
            email_pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
            if not re.match(email_pattern, clean_q):
                return (
                    "[INVALID EMAIL] Please enter a valid email address (e.g., `name@company.com`).\n\n"
                    "**Step 7 of 8:** What is your **email address**?"
                )
            session.data["email"] = clean_q
            session.step = 8
            return (
                f"Email recorded: **{clean_q}**.\n\n"
                "**Step 8 of 8:** Do you have any **additional comments or specific queries** for our team? "
                "*(Optional - type your message or enter **'skip'** / **'none'** to finish)*"
            )

        # Step 8: Processing Additional Comments & Submitting Email
        elif current_step == 8:
            if clean_q.lower() in ["skip", "none", "no", "n/a"]:
                comments = "None"
            else:
                comments = clean_q
            session.data["comments"] = comments
            session.data["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            lead_final_data = dict(session.data)

            # Reset session after gathering all details
            self.reset_session(chat_history)

            # Trigger background non-blocking email dispatch
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(send_lead_email_async(lead_final_data))
            except RuntimeError:
                asyncio.run(send_lead_email_async(lead_final_data))

            # Format clean completion summary for user
            return (
                "**Thank you! Your query has been forwarded to our team.**\n\n"
                "Here is a summary of the details sent to NETSOL Customer Support:\n\n"
                f"- **Name:** {lead_final_data.get('name')}\n"
                f"- **Company:** {lead_final_data.get('company')}\n"
                f"- **Business Type:** {lead_final_data.get('business_type')}\n"
                f"- **Service Required:** {lead_final_data.get('service_required')}\n"
                f"- **Country:** {lead_final_data.get('country')}\n"
                f"- **Contact Number:** {lead_final_data.get('phone')}\n"
                f"- **Email Address:** {lead_final_data.get('email')}\n"
                f"- **Comments:** {lead_final_data.get('comments')}\n\n"
                "[CONFIRMATION] An automated email notification has been sent to our customer support team. "
                "A NETSOL representative will get in touch with you shortly!"
            )

        return "I am ready to help you. How can I assist you with NETSOL Technologies?"

# Global Lead Manager Singleton
leadManager = LeadFormManager()
