import asyncio
import os
import sys

# Ensure root directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from agent.graph import chatbotApp
from agent.state import ChatbotState
from agent.lead_manager import leadManager
from utils.emailSender import build_lead_email_html, build_lead_email_text

async def run_tests():
    print("==================================================")
    print("RUNNING NETASSIST LEAD GENERATION & CONTACT TESTS")
    print("==================================================\n")

    # TEST 1: Contact Inquiry
    print("--- TEST 1: Contact Inquiry Query ---")
    state1 = ChatbotState(
        userQuery="how can i contact netsol",
        chatHistory=[],
        fileContext="", queryIntent="", extractedEntities=[],
        generatedSql="", sqlResult=[], retrievedContext=[], errorLog="", retryCount=0, finalResponse="", leadData={}
    )
    res1 = await chatbotApp.ainvoke(state1)
    response1 = res1.get("finalResponse", "")
    print(f"User Query: {state1['userQuery']}")
    print(f"Bot Response:\n{response1}\n")

    assert "representatives" in response1.lower() or "forward a query" in response1.lower(), "FAILED: Contact info prompt missing representative phrase!"
    print("[PASS] TEST 1 PASSED!\n")

    # TEST 2: Trigger Lead Form via 'yes'
    print("--- TEST 2: Triggering Lead Flow via 'yes' ---")
    history = [
        {"role": "user", "content": "how do i get in touch with netsol"},
        {"role": "assistant", "content": response1}
    ]
    state2 = ChatbotState(
        userQuery="yes",
        chatHistory=history,
        fileContext="", queryIntent="", extractedEntities=[],
        generatedSql="", sqlResult=[], retrievedContext=[], errorLog="", retryCount=0, finalResponse="", leadData={}
    )
    res2 = await chatbotApp.ainvoke(state2)
    response2 = res2.get("finalResponse", "")
    print(f"User Query: {state2['userQuery']}")
    print(f"Bot Response:\n{response2}\n")

    assert "Step 1 of 8" in response2, "FAILED: Step 1 (Name) not initiated!"
    print("[PASS] TEST 2 PASSED!\n")

    # TEST 3: Slot Filling Pipeline (Name -> Company -> Business Type -> Service -> Country -> Phone -> Email -> Comments)
    print("--- TEST 3: Multi-turn Slot Filling Workflow ---")
    turns = [
        ("Kabeer", "Step 2 of 8"),                        # Name
        ("Global FinTech Solutions", "Step 3 of 8"),       # Company
        ("1", "Step 4 of 8"),                            # Business Type (1 = Asset Finance & Leasing)
        ("skip", "Step 5 of 8"),                         # Service required (Skip)
        ("Germany", "Step 6 of 8"),                      # Country
        ("+49 151 23456789", "Step 7 of 8"),             # Phone
        ("invalid_email", "INVALID EMAIL"),              # Invalid Email validation check
        ("kabeer@fintech.de", "Step 8 of 8"),             # Valid Email
        ("We would like a customized demo for Asset Finance software.", "forwarded to our team") # Comments & Finish
    ]

    current_history = list(history)
    current_history.append({"role": "user", "content": "yes"})
    current_history.append({"role": "assistant", "content": response2})

    for user_inp, expected_keyword in turns:
        print(f"User Input: '{user_inp}'")
        state_turn = ChatbotState(
            userQuery=user_inp,
            chatHistory=current_history,
            fileContext="", queryIntent="", extractedEntities=[],
            generatedSql="", sqlResult=[], retrievedContext=[], errorLog="", retryCount=0, finalResponse="", leadData={}
        )
        res_turn = await chatbotApp.ainvoke(state_turn)
        resp_turn = res_turn.get("finalResponse", "")
        print(f"Bot Response:\n{resp_turn}\n----------------------------------")

        assert expected_keyword.lower() in resp_turn.lower(), f"FAILED: Expected '{expected_keyword}' in response!"
        
        current_history.append({"role": "user", "content": user_inp})
        current_history.append({"role": "assistant", "content": resp_turn})

    print("[PASS] TEST 3 PASSED!\n")

    # TEST 4: Contact Inquiry followed by 'yes' initiation
    print("--- TEST 4: Contact Inquiry followed by 'yes' initiation ---")
    state4 = ChatbotState(
        userQuery="i would like to get in touch with a real person",
        chatHistory=[],
        fileContext="", queryIntent="", extractedEntities=[],
        generatedSql="", sqlResult=[], retrievedContext=[], errorLog="", retryCount=0, finalResponse="", leadData={}
    )
    res4 = await chatbotApp.ainvoke(state4)
    response4 = res4.get("finalResponse", "")
    print(f"User Query: {state4['userQuery']}")
    print(f"Bot Response:\n{response4}\n")

    assert "representatives" in response4.lower() or "contact" in response4.lower(), "FAILED: Contact info prompt missing!"
    print("[PASS] TEST 4 PASSED!\n")

    # TEST 5: Cancellation ('cancel')
    print("--- TEST 5: Cancellation ('cancel') ---")
    history5 = [
        {"role": "user", "content": "yes"},
        {"role": "assistant", "content": response2}  # response2 contains Step 1 of 8
    ]
    state5 = ChatbotState(
        userQuery="cancel",
        chatHistory=history5,
        fileContext="", queryIntent="", extractedEntities=[],
        generatedSql="", sqlResult=[], retrievedContext=[], errorLog="", retryCount=0, finalResponse="", leadData={}
    )
    res5 = await chatbotApp.ainvoke(state5)
    response5 = res5.get("finalResponse", "")
    print(f"User Query: {state5['userQuery']}")
    print(f"Bot Response:\n{response5}\n")

    assert "cancelled" in response5.lower(), "FAILED: Cancellation failed!"
    print("[PASS] TEST 5 PASSED!\n")

    # TEST 6: HTML Email Template Generation
    print("--- TEST 6: Email HTML & Text Template Builder ---")
    test_lead = {
        "name": "Kabeer",
        "company": "Global FinTech Solutions",
        "business_type": "Asset Finance & Leasing",
        "service_required": "Not Specified (Skipped)",
        "country": "Germany",
        "phone": "+49 151 23456789",
        "email": "kabeer@fintech.de",
        "comments": "We would like a customized demo for Asset Finance software.",
        "timestamp": "2026-07-23 11:28:00"
    }
    html_out = build_lead_email_html(test_lead)
    text_out = build_lead_email_text(test_lead)
    assert "Global FinTech Solutions" in html_out and "kabeer@fintech.de" in text_out
    print("[PASS] TEST 6 PASSED!\n")

    print("==================================================")
    print("ALL TESTS COMPLETED SUCCESSFULLY!")
    print("==================================================")

if __name__ == "__main__":
    asyncio.run(run_tests())
