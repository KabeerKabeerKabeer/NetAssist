import json
from fastapi import APIRouter, HTTPException, File, Form, UploadFile, Header, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

from agent.graph import chatbotApp
from agent.state import ChatbotState
from agent.nodes import routeQueryNode
from utils.fileExtractor import extractTextFromFile
from core.database import (
    getWriteConnection,
    getReadOnlyConnection,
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

chatRouter = APIRouter()

# =====================================================================
# Pydantic Schemas for Auth & Chat
# =====================================================================

class LoginRequest(BaseModel):
    username: str
    password: str

class RegisterRequest(BaseModel):
    username: str
    password: str
    role: Optional[str] = "user"  # 'admin' or 'user'

class AuthResponse(BaseModel):
    success: bool
    sessionToken: Optional[str] = None
    username: str
    role: str
    message: str

class SaveChatRequest(BaseModel):
    chatId: str
    title: str
    history: List[Dict[str, Any]]

class ChatRequest(BaseModel):
    userQuery: str
    chatHistory: Optional[List[Dict[str, str]]] = None

class ChatResponse(BaseModel):
    response: str
    intent: str
    retryCount: int

# =====================================================================
# Auth Helper Dependency
# =====================================================================

async def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    x_session_token: Optional[str] = Header(None)
) -> Dict[str, Any]:
    """
    Extracts and validates session token from Authorization header or X-Session-Token.
    Returns user dict or guest fallback.
    """
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split("Bearer ")[1].strip()
    elif x_session_token:
        token = x_session_token.strip()

    if token:
        session = validate_session(token)
        if session:
            return session

    # Default fallback for unauthenticated calls
    return {"userId": 0, "username": "guest", "role": "user"}

async def require_admin_user(
    authorization: Optional[str] = Header(None),
    x_session_token: Optional[str] = Header(None)
) -> Dict[str, Any]:
    """
    Strict dependency ensuring active session belongs to an Administrator.
    """
    user = await get_current_user_optional(authorization, x_session_token)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Access Forbidden: Administrator privileges required.")
    return user

# =====================================================================
# Authentication Endpoints
# =====================================================================

@chatRouter.post("/auth/login", response_model=AuthResponse)
async def loginUser(payload: LoginRequest):
    username = payload.username.strip()
    password = payload.password.strip()

    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password are required.")

    db_conn = getReadOnlyConnection()
    cursor = db_conn.cursor()
    cursor.execute("SELECT userId, username, passwordHash, role FROM Users WHERE username = ?", (username,))
    user_row = cursor.fetchone()
    db_conn.close()

    if not user_row or not verify_password(password, user_row[2]):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    user_id, uname, stored_hash, role = user_row
    token = create_session(user_id, uname, role)

    return AuthResponse(
        success=True,
        sessionToken=token,
        username=uname,
        role=role,
        message=f"Welcome back, {uname}!"
    )

@chatRouter.post("/auth/register", response_model=AuthResponse)
async def registerUser(payload: RegisterRequest):
    username = payload.username.strip()
    password = payload.password.strip()
    requested_role = (payload.role or "user").strip().lower()

    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password are required.")

    if len(username) < 3 or len(password) < 4:
        raise HTTPException(status_code=400, detail="Username (min 3 chars) and password (min 4 chars) are too short.")

    if requested_role not in ["admin", "user"]:
        requested_role = "user"

    db_conn = getWriteConnection()
    cursor = db_conn.cursor()

    cursor.execute("SELECT userId FROM Users WHERE username = ?", (username,))
    if cursor.fetchone():
        db_conn.close()
        raise HTTPException(status_code=400, detail=f"Username '{username}' is already taken.")

    pass_hash = hash_password(password)
    cursor.execute("""
        INSERT INTO Users (username, passwordHash, role)
        VALUES (?, ?, ?)
    """, (username, pass_hash, requested_role))
    db_conn.commit()

    user_id = cursor.lastrowid
    token = create_session(user_id, username, requested_role, db_connection=db_conn)
    db_conn.close()

    return AuthResponse(
        success=True,
        sessionToken=token,
        username=username,
        role=requested_role,
        message=f"Account '{username}' successfully registered!"
    )

@chatRouter.post("/auth/logout")
async def logoutUser(
    authorization: Optional[str] = Header(None),
    x_session_token: Optional[str] = Header(None)
):
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split("Bearer ")[1].strip()
    elif x_session_token:
        token = x_session_token.strip()

    if token:
        revoke_session(token)

    return {"success": True, "message": "Successfully logged out."}

@chatRouter.get("/auth/me")
async def getCurrentUser(currentUser: Dict[str, Any] = Depends(get_current_user_optional)):
    return {
        "authenticated": currentUser.get("username") != "guest",
        "username": currentUser.get("username"),
        "role": currentUser.get("role")
    }

# =====================================================================
# Per-Account User Chat Persistence Endpoints
# =====================================================================

@chatRouter.get("/user/chats")
async def getUserChats(currentUser: Dict[str, Any] = Depends(get_current_user_optional)):
    """Retrieves all saved chat sessions belonging to the authenticated user account."""
    username = currentUser.get("username")
    if not username or username == "guest":
        return {"success": True, "chats": []}

    chats = getUserChatHistories(username)
    return {"success": True, "chats": chats}

@chatRouter.post("/user/chats")
async def saveUserChat(payload: SaveChatRequest, currentUser: Dict[str, Any] = Depends(get_current_user_optional)):
    """Saves or updates a chat session for the authenticated user account."""
    username = currentUser.get("username")
    if not username or username == "guest":
        return {"success": False, "message": "Guest accounts cannot save backend chat history."}

    history_json = json.dumps(payload.history)
    success = saveUserChatHistory(username, payload.chatId, payload.title, history_json)
    return {"success": success}

@chatRouter.delete("/user/chats/{chatId}")
async def deleteUserChat(chatId: str, currentUser: Dict[str, Any] = Depends(get_current_user_optional)):
    """Deletes a saved chat session belonging to the authenticated user account."""
    username = currentUser.get("username")
    if not username or username == "guest":
        raise HTTPException(status_code=401, detail="Authentication required.")

    success = deleteUserChatHistory(chatId, username)
    return {"success": success}

# =====================================================================
# Admin Dashboard Analytics Endpoint
# =====================================================================

@chatRouter.get("/admin/dashboard")
async def getAdminDashboardAnalytics(adminUser: Dict[str, Any] = Depends(require_admin_user)):
    """
    Returns search topics analytics, top accessed SQL columns, top vector topics,
    query intent breakdown, and recent activity logs for Administrators.
    """
    summary = getSearchAnalyticsSummary()
    return {
        "success": True,
        "adminUsername": adminUser.get("username"),
        "data": summary
    }

# =====================================================================
# Core Chat Operations with RBAC & Search Topic Analytics
# =====================================================================

@chatRouter.post("/chat", response_model=ChatResponse)
async def processChat(
    requestPayload: ChatRequest,
    currentUser: Dict[str, Any] = Depends(get_current_user_optional)
):
    if not requestPayload.userQuery.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
        
    username = currentUser.get("username", "guest")
    role = currentUser.get("role", "user")

    # Initial state
    initialState = ChatbotState(
        userQuery=requestPayload.userQuery,
        chatHistory=requestPayload.chatHistory or [],
        fileContext="",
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

    # 1. Determine Query Intent first for RBAC verification
    routeResult = await routeQueryNode(initialState)
    determinedIntent = routeResult.get("queryIntent", "VECTOR")
    initialState["queryIntent"] = determinedIntent
    initialState["userQuery"] = routeResult.get("userQuery", requestPayload.userQuery)

    # 2. RBAC Enforcement Gate: Restrict standard 'user' role from accessing Employee Database (SQL / HYBRID)
    if role != "admin" and determinedIntent in ["SQL", "HYBRID"]:
        restrictedMsg = (
            "🔒 **Access Restricted**: Your account role (**Employee / Standard User**) is authorized "
            "to access Netsol Vector RAG and Contact Routing only. Accessing Employee Database records "
            "(salaries, designations, profile data) requires **Administrator** privileges."
        )
        # Log unauthorized attempt for Admin inspection
        logSearchAnalytics(username, role, requestPayload.userQuery, determinedIntent, [], [])
        
        return ChatResponse(
            response=restrictedMsg,
            intent=determinedIntent,
            retryCount=0
        )

    # 3. Execute LangGraph Workflow for Authorized Queries
    try:
        finalState = await chatbotApp.ainvoke(initialState)

        cols = finalState.get("columnsAccessed", [])
        vecs = finalState.get("vectorTopicsAccessed", [])
        finalIntent = finalState.get("queryIntent", determinedIntent)

        # Log search topic and column analytics efficiently
        logSearchAnalytics(username, role, requestPayload.userQuery, finalIntent, cols, vecs)

        return ChatResponse(
            response=finalState.get("finalResponse", "I am unable to answer that at the moment."),
            intent=finalIntent,
            retryCount=finalState.get("retryCount", 0)
        )
    except Exception as executionError:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(executionError)}")

@chatRouter.post("/chat/file", response_model=ChatResponse)
async def processChatWithFile(
    file: UploadFile = File(...),
    userQuery: str = Form(...),
    chatHistory: Optional[str] = Form(None),
    currentUser: Dict[str, Any] = Depends(get_current_user_optional)
):
    if not userQuery.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    username = currentUser.get("username", "guest")
    role = currentUser.get("role", "user")

    # Parse chat history from Form parameter JSON string
    parsedHistory = []
    if chatHistory:
        try:
            parsedHistory = json.loads(chatHistory)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid chatHistory JSON format: {str(e)}")

    # Read file content and extract text
    try:
        content = await file.read()
        fileText = extractTextFromFile(file, content)
    except Exception as fileErr:
        if isinstance(fileErr, HTTPException):
            raise fileErr
        raise HTTPException(status_code=400, detail=f"Failed to process uploaded file: {str(fileErr)}")

    initialState = ChatbotState(
        userQuery=userQuery,
        chatHistory=parsedHistory,
        fileContext=fileText,
        queryIntent="FILE",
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
        finalState = await chatbotApp.ainvoke(initialState)

        cols = finalState.get("columnsAccessed", [])
        vecs = finalState.get("vectorTopicsAccessed", [])

        logSearchAnalytics(username, role, userQuery, "FILE", cols, vecs)

        return ChatResponse(
            response=finalState.get("finalResponse", "I am unable to answer that at the moment."),
            intent=finalState.get("queryIntent", "FILE"),
            retryCount=finalState.get("retryCount", 0)
        )
    except Exception as executionError:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(executionError)}")