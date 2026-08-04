import streamlit as st
import streamlit.components.v1 as components
import os
import json
import asyncio
import base64
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import core structures & database setup
from agent.graph import chatbotApp
from agent.state import ChatbotState
from agent.nodes import routeQueryNode
from utils.fileExtractor import extractTextFromFile
from core.database import (
    setupDatabase,
    getReadOnlyConnection,
    getWriteConnection,
    logSearchAnalytics,
    getSearchAnalyticsSummary,
    saveUserChatHistory,
    getUserChatHistories,
    deleteUserChatHistory
)
from core.auth import (
    hash_password,
    verify_password,
    create_session,
    validate_session,
    revoke_session
)

# Initialize database schema and seed accounts if needed
try:
    setupDatabase()
except Exception as db_err:
    print(f"[Streamlit DB Setup Warning] {db_err}")

class StreamlitFileMock:
    def __init__(self, filename):
        self.filename = filename

# Page configuration
st.set_page_config(
    page_title="NetAssist",
    page_icon="static/favicon.png",
    layout="wide"  # Keep it wide for custom layout embedding
)

# Custom CSS to hide Streamlit headers, footers, margins and force true full-screen borderless layout
st.markdown("""
<style>
    /* Hide top header, sidebar background and footer */
    header {visibility: hidden; height: 0px !important;}
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* Aggressive reset on all Streamlit page layout containers */
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    .main,
    .block-container {
        padding: 0px !important;
        margin: 0px !important;
        width: 100% !important;
        height: 100% !important;
        max-width: 100% !important;
        overflow: hidden !important;
    }
    
    /* Remove gap spacings between Streamlit elements */
    [data-testid="stVerticalBlock"],
    [data-testid="stVerticalBlock"] > div {
        padding: 0px !important;
        margin: 0px !important;
        gap: 0px !important;
    }
    
    /* Ensure component containers take full width and height */
    .element-container, .stCustomComponent {
        width: 100% !important;
        height: 100% !important;
        margin: 0px !important;
        padding: 0px !important;
    }
    
    /* Force component iframe to take up the full viewport */
    iframe {
        border: none !important;
        width: 100% !important;
        height: 100vh !important;
        display: block !important;
        margin: 0px !important;
        padding: 0px !important;
        overflow: hidden !important;
    }
</style>
""", unsafe_allow_html=True)

# Declare component pointing to the static directory
parent_dir = os.path.dirname(os.path.abspath(__file__))
build_dir = os.path.join(parent_dir, "static")
netassist_component = components.declare_component("netassist_component", path=build_dir)

# Initialize session state for tracking responses
if "lastResponse" not in st.session_state:
    st.session_state.lastResponse = ""
if "lastIntent" not in st.session_state:
    st.session_state.lastIntent = ""
if "lastTimestamp" not in st.session_state:
    st.session_state.lastTimestamp = 0
if "processedTimestamp" not in st.session_state:
    st.session_state.processedTimestamp = 0
if "chatHistory" not in st.session_state:
    st.session_state.chatHistory = []
if "authResponse" not in st.session_state:
    st.session_state.authResponse = {}

# Call component and pass the current state
component_value = netassist_component(
    lastResponse=st.session_state.lastResponse,
    lastIntent=st.session_state.lastIntent,
    lastTimestamp=st.session_state.lastTimestamp,
    authResponse=st.session_state.authResponse,
    key="netassist_ui"
)

# Check if new message payload was sent from the iframe
if component_value and component_value.get("timestamp", 0) > st.session_state.processedTimestamp:
    timestamp = component_value["timestamp"]
    action = component_value.get("action", "chat")

    # Extract user identity from session token or payload fallback
    user_token = component_value.get("userToken", "")
    username = component_value.get("username", "guest")
    role = component_value.get("role", "user")

    if user_token:
        valid_sess = validate_session(user_token)
        if valid_sess:
            username = valid_sess.get("username", username)
            role = valid_sess.get("role", role)

    # -----------------------------------------------------------------
    # STREAMLIT ACTION ROUTER (For Auth, Dashboard & Chat Persistence)
    # -----------------------------------------------------------------
    if action == "login":
        uname = component_value.get("username", "").strip()
        passw = component_value.get("password", "").strip()
        db_conn = getReadOnlyConnection()
        cursor = db_conn.cursor()
        cursor.execute("SELECT userId, username, passwordHash, role FROM Users WHERE username = ?", (uname,))
        user_row = cursor.fetchone()
        db_conn.close()

        if user_row and verify_password(passw, user_row[2]):
            user_id, u_name, stored_hash, u_role = user_row
            token = create_session(user_id, u_name, u_role)
            st.session_state.authResponse = {
                "action": "login",
                "success": True,
                "sessionToken": token,
                "username": u_name,
                "role": u_role,
                "timestamp": timestamp
            }
        else:
            st.session_state.authResponse = {
                "action": "login",
                "success": False,
                "message": "Invalid username or password.",
                "timestamp": timestamp
            }
        st.session_state.processedTimestamp = timestamp
        st.rerun()

    elif action == "register":
        uname = component_value.get("username", "").strip()
        passw = component_value.get("password", "").strip()
        req_role = (component_value.get("role") or "user").strip().lower()
        if req_role not in ["admin", "user"]:
            req_role = "user"

        db_conn = getWriteConnection()
        cursor = db_conn.cursor()
        cursor.execute("SELECT userId FROM Users WHERE username = ?", (uname,))
        if cursor.fetchone():
            db_conn.close()
            st.session_state.authResponse = {
                "action": "register",
                "success": False,
                "message": f"Username '{uname}' is already taken.",
                "timestamp": timestamp
            }
        else:
            pass_hash = hash_password(passw)
            cursor.execute("INSERT INTO Users (username, passwordHash, role) VALUES (?, ?, ?)", (uname, pass_hash, req_role))
            db_conn.commit()
            user_id = cursor.lastrowid
            token = create_session(user_id, uname, req_role, db_connection=db_conn)
            db_conn.close()
            st.session_state.authResponse = {
                "action": "register",
                "success": True,
                "sessionToken": token,
                "username": uname,
                "role": req_role,
                "timestamp": timestamp
            }
        st.session_state.processedTimestamp = timestamp
        st.rerun()

    elif action == "admin_dashboard":
        if role != "admin":
            st.session_state.authResponse = {
                "action": "admin_dashboard",
                "success": False,
                "message": "Administrator privileges required.",
                "timestamp": timestamp
            }
        else:
            summary = getSearchAnalyticsSummary()
            st.session_state.authResponse = {
                "action": "admin_dashboard",
                "success": True,
                "data": summary,
                "timestamp": timestamp
            }
        st.session_state.processedTimestamp = timestamp
        st.rerun()

    elif action == "get_user_chats":
        chats = getUserChatHistories(username) if username != "guest" else []
        st.session_state.authResponse = {
            "action": "get_user_chats",
            "success": True,
            "chats": chats,
            "timestamp": timestamp
        }
        st.session_state.processedTimestamp = timestamp
        st.rerun()

    elif action == "save_user_chat":
        chat_id = component_value.get("chatId")
        title = component_value.get("title")
        hist_json = json.dumps(component_value.get("history", []))
        if username != "guest" and chat_id and title:
            saveUserChatHistory(username, chat_id, title, hist_json)
        st.session_state.processedTimestamp = timestamp
        st.rerun()

    elif action == "delete_user_chat":
        chat_id = component_value.get("chatId")
        if username != "guest" and chat_id:
            deleteUserChatHistory(chat_id, username)
        st.session_state.processedTimestamp = timestamp
        st.rerun()

    # -----------------------------------------------------------------
    # CORE CHAT DISPATCHER
    # -----------------------------------------------------------------
    query = component_value.get("query", "")
    if query:
        # Process attached file text if present
        file_text = ""
        if "fileBase64" in component_value:
            try:
                file_bytes = base64.b64decode(component_value["fileBase64"])
                file_mock = StreamlitFileMock(component_value["fileName"])
                file_text = extractTextFromFile(file_mock, file_bytes)
            except Exception as file_err:
                st.session_state.lastResponse = f"Failed to parse uploaded file: {str(file_err)}"
                st.session_state.lastIntent = "ERROR"
                st.session_state.lastTimestamp = timestamp
                st.session_state.processedTimestamp = timestamp
                st.rerun()

        # Structure state payload
        initialState = ChatbotState(
            userQuery=query,
            chatHistory=st.session_state.chatHistory,
            fileContext=file_text,
            queryIntent="",
            extractedEntities=[],
            generatedSql="",
            sqlResult=[],
            retrievedContext=[],
            errorLog="",
            retryCount=0,
            columnsAccessed=[],
            vectorTopicsAccessed=[],
            finalResponse=""
        )
        
        try:
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

            # 1. Determine Query Intent first for RBAC verification
            routeResult = loop.run_until_complete(routeQueryNode(initialState))
            determinedIntent = routeResult.get("queryIntent", "VECTOR")

            # 2. RBAC Gate: Restrict standard 'user' role from accessing Employee Database (SQL / HYBRID)
            if role != "admin" and determinedIntent in ["SQL", "HYBRID"]:
                response = (
                    "🔒 **Access Restricted**: Your account role (**Employee / Standard User**) is authorized "
                    "to access Netsol Vector RAG and Contact Routing only. Accessing Employee Database records "
                    "(salaries, designations, profile data) requires **Administrator** privileges."
                )
                intent = determinedIntent
                logSearchAnalytics(username, role, query, intent, [], [])
            else:
                # 3. Execute LangGraph Workflow for Authorized Queries
                initialState["queryIntent"] = determinedIntent
                finalState = loop.run_until_complete(chatbotApp.ainvoke(initialState))
                response = finalState.get("finalResponse", "I am unable to answer that at the moment.")
                intent = finalState.get("queryIntent", determinedIntent)
                
                cols = finalState.get("columnsAccessed", [])
                vecs = finalState.get("vectorTopicsAccessed", [])
                logSearchAnalytics(username, role, query, intent, cols, vecs)

        except Exception as e:
            response = f"Error processing query: {str(e)}"
            intent = "ERROR"
            
        # Update state
        st.session_state.lastResponse = response
        st.session_state.lastIntent = intent
        st.session_state.lastTimestamp = timestamp
        st.session_state.processedTimestamp = timestamp
        
        # Update history list
        st.session_state.chatHistory.append({"role": "user", "content": query})
        st.session_state.chatHistory.append({"role": "assistant", "content": response})
        
        # Rerun to push the new response arguments to the iframe!
        st.rerun()
