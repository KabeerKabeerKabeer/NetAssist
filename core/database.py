import sqlite3
import json
import os
from core.config import settings

def getWriteConnection():
    # Used only by backend ingestion and background scraper
    return sqlite3.connect(settings.dbPath)

def getReadOnlyConnection():
    # Security Zone 3: Used by the LangGraph AST Executor
    absolutePath = os.path.abspath(settings.dbPath)
    uriString = f"file:{absolutePath}?mode=ro"
    return sqlite3.connect(uriString, uri=True)

def setupDatabase():
    dbConnection = getWriteConnection()
    dbCursor = dbConnection.cursor()

    # 1. Core Profile Table
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS EmployeeProfiles (
            employeeId TEXT PRIMARY KEY,
            employeeName TEXT,
            gender TEXT,
            currentDepartment TEXT,
            currentDesignation TEXT,
            initialDepartment TEXT,
            initialDesignation TEXT,
            currentSalary INTEGER,
            joiningDate TEXT
        )
    """)

    # 2. Normalized Skills Mapping Table
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS EmployeeSkills (
            mappingId INTEGER PRIMARY KEY AUTOINCREMENT,
            employeeId TEXT,
            skillName TEXT,
            FOREIGN KEY(employeeId) REFERENCES EmployeeProfiles(employeeId)
        )
    """)

    # 3. Normalized Designation History Table
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS DesignationHistory (
            historyId INTEGER PRIMARY KEY AUTOINCREMENT,
            employeeId TEXT,
            pastDesignation TEXT,
            effectiveDate TEXT,
            FOREIGN KEY(employeeId) REFERENCES EmployeeProfiles(employeeId)
        )
    """)

    # 4. Scraper Delta-Sync Table
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS ScraperHashes (
            pageUrl TEXT PRIMARY KEY,
            contentHash TEXT
        )
    """)

    # 5. LLM Response Cache
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS QueryCache (
            queryHash TEXT PRIMARY KEY,
            userQuery TEXT,
            generatedSql TEXT,
            finalResponse TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 6. LLM Token Usage Logs
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS LLMUsageLog (
            usageId INTEGER PRIMARY KEY AUTOINCREMENT,
            modelName TEXT,
            promptTokens INTEGER,
            responseTokens INTEGER,
            estimatedCost REAL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 7. Users Table for Authentication & RBAC
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS Users (
            userId INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            passwordHash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
            createdAt DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 8. User Sessions Table for Token & Session Caching Persistence
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS UserSessions (
            sessionToken TEXT PRIMARY KEY,
            userId INTEGER NOT NULL,
            username TEXT NOT NULL,
            role TEXT NOT NULL,
            expiresAt DATETIME NOT NULL,
            createdAt DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(userId) REFERENCES Users(userId)
        )
    """)

    # 9. Search Topic & Column Access Analytics Table
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS SearchTopicAnalytics (
            logId INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            role TEXT,
            userQuery TEXT,
            queryIntent TEXT,
            columnsAccessed TEXT,
            vectorTopicsAccessed TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 10. Per-Account Saved Chat Histories Table
    dbCursor.execute("""
        CREATE TABLE IF NOT EXISTS UserChatHistories (
            chatId TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            title TEXT NOT NULL,
            historyJson TEXT NOT NULL,
            updatedAt DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Seed Default Administrator & Employee Users
    from core.auth import seed_default_users
    seed_default_users(dbCursor)

    dbConnection.commit()
    dbConnection.close()

def ingestEmployeeData(jsonFilePath):
    with open(jsonFilePath, 'r') as fileObj:
        jsonData = json.load(fileObj)

    dbConnection = getWriteConnection()
    dbCursor = dbConnection.cursor()

    for empRecord in jsonData:
        empName = empRecord.get('employee_name')
        empId = empRecord.get('employee_id')

        # Drop garbage rows immediately
        if not empName or "Sheet" in str(empId):
            continue

        # Insert Core Data
        dbCursor.execute("""
            INSERT OR IGNORE INTO EmployeeProfiles 
            (employeeId, employeeName, gender, currentDepartment, currentDesignation, initialDepartment, initialDesignation, currentSalary, joiningDate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            empId, 
            empName, 
            empRecord.get('gender'), 
            empRecord.get('current_department'), 
            empRecord.get('current_designation'), 
            empRecord.get('initial_department'),
            empRecord.get('initial_designation'),
            empRecord.get('salary_amount', 0), 
            empRecord.get('joining_date')
        ))

        # Insert Skills / Tools (Flattening the array)
        techList = empRecord.get('tools_or_technologies', [])
        for techItem in techList:
            dbCursor.execute("""
                INSERT INTO EmployeeSkills (employeeId, skillName)
                VALUES (?, ?)
            """, (empId, techItem))
            
        # Insert History (Flattening the array)
        historyList = empRecord.get('designation_history', [])
        for historyItem in historyList:
            dbCursor.execute("""
                INSERT INTO DesignationHistory (employeeId, pastDesignation, effectiveDate)
                VALUES (?, ?, ?)
            """, (empId, historyItem.get('designation'), historyItem.get('effective_date')))

    dbConnection.commit()
    dbConnection.close()
    print("Employee JSON data successfully ingested into normalized SQLite tables.")

# --- Scraper Helper Functions ---

def fetchStoredHash(pageUrl):
    dbConnection = getReadOnlyConnection()
    dbCursor = dbConnection.cursor()
    dbCursor.execute("SELECT contentHash FROM ScraperHashes WHERE pageUrl = ?", (pageUrl,))
    resultRow = dbCursor.fetchone()
    dbConnection.close()
    
    if resultRow:
        return resultRow[0]
    return None

def updateStoredHash(pageUrl, newHash):
    dbConnection = getWriteConnection()
    dbCursor = dbConnection.cursor()
    dbCursor.execute("""
        INSERT OR REPLACE INTO ScraperHashes (pageUrl, contentHash)
        VALUES (?, ?)
    """, (pageUrl, newHash))
    dbConnection.commit()
    dbConnection.close()

def logLLMUsage(modelName: str, promptTokens: int, responseTokens: int, estimatedCost: float):
    """
    Inserts a record of LLM token usage and estimated cost into the LLMUsageLog table.
    Swallows exceptions to ensure main application logic is never blocked or crashed.
    """
    try:
        dbConnection = getWriteConnection()
        dbCursor = dbConnection.cursor()
        dbCursor.execute("""
            INSERT INTO LLMUsageLog (modelName, promptTokens, responseTokens, estimatedCost)
            VALUES (?, ?, ?, ?)
        """, (modelName, promptTokens, responseTokens, estimatedCost))
        dbConnection.commit()
        dbConnection.close()
    except Exception as err:
        print(f"[LLM Usage Logger Error] Failed to log usage details: {err}")

# --- Search Topic & Column Analytics Helpers ---

def logSearchAnalytics(username: str, role: str, userQuery: str, queryIntent: str, columnsAccessed: list = None, vectorTopicsAccessed: list = None):
    """
    Logs user search queries, intent, accessed vector topics/URLs, and accessed SQL columns.
    Swallows exceptions to ensure main chat execution is never interrupted.
    """
    try:
        dbConnection = getWriteConnection()
        dbCursor = dbConnection.cursor()
        
        cols_json = json.dumps(columnsAccessed or [])
        vector_json = json.dumps(vectorTopicsAccessed or [])
        
        dbCursor.execute("""
            INSERT INTO SearchTopicAnalytics (username, role, userQuery, queryIntent, columnsAccessed, vectorTopicsAccessed)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (username or "anonymous", role or "guest", userQuery, queryIntent, cols_json, vector_json))
        
        dbConnection.commit()
        dbConnection.close()
    except Exception as err:
        print(f"[Analytics Logger Error] Failed to log search topic analytics: {err}")

def getSearchAnalyticsSummary() -> dict:
    """
    Aggregates analytics for the Admin Dashboard:
    - Total queries processed
    - Queries grouped by intent
    - Queries grouped by role
    - Top Vector Topics accessed (by frequency)
    - Top Employee DB Columns accessed (by frequency)
    - Recent search logs (last 50)
    """
    try:
        dbConnection = getReadOnlyConnection()
        dbCursor = dbConnection.cursor()

        # 1. Total Queries
        dbCursor.execute("SELECT COUNT(*) FROM SearchTopicAnalytics")
        totalQueries = dbCursor.fetchone()[0]

        # 2. Intent Distribution
        dbCursor.execute("SELECT queryIntent, COUNT(*) FROM SearchTopicAnalytics GROUP BY queryIntent ORDER BY COUNT(*) DESC")
        intentDistribution = {row[0]: row[1] for row in dbCursor.fetchall()}

        # 3. Role Breakdown
        dbCursor.execute("SELECT role, COUNT(*) FROM SearchTopicAnalytics GROUP BY role ORDER BY COUNT(*) DESC")
        roleBreakdown = {row[0]: row[1] for row in dbCursor.fetchall()}

        # 4. Fetch all vector topics and columns JSON for frequency counting
        dbCursor.execute("SELECT columnsAccessed, vectorTopicsAccessed FROM SearchTopicAnalytics")
        rows = dbCursor.fetchall()

        vectorTopicCounts = {}
        columnCounts = {}

        for col_str, vec_str in rows:
            if col_str:
                try:
                    cols = json.loads(col_str)
                    for c in cols:
                        columnCounts[c] = columnCounts.get(c, 0) + 1
                except Exception:
                    pass
            if vec_str:
                try:
                    vecs = json.loads(vec_str)
                    for v in vecs:
                        vectorTopicCounts[v] = vectorTopicCounts.get(v, 0) + 1
                except Exception:
                    pass

        # Sort top topics and columns by count
        topVectorTopics = [
            {"topic": topic, "count": count}
            for topic, count in sorted(vectorTopicCounts.items(), key=lambda x: x[1], reverse=True)[:10]
        ]
        topColumns = [
            {"column": col, "count": count}
            for col, count in sorted(columnCounts.items(), key=lambda x: x[1], reverse=True)[:10]
        ]

        # 5. Recent Activity Logs (last 30 entries)
        dbCursor.execute("""
            SELECT logId, username, role, userQuery, queryIntent, timestamp 
            FROM SearchTopicAnalytics 
            ORDER BY logId DESC LIMIT 30
        """)
        recentLogs = [
            {
                "id": r[0],
                "username": r[1],
                "role": r[2],
                "query": r[3],
                "intent": r[4],
                "timestamp": r[5]
            }
            for r in dbCursor.fetchall()
        ]

        dbConnection.close()

        return {
            "totalQueries": totalQueries,
            "intentDistribution": intentDistribution,
            "roleBreakdown": roleBreakdown,
            "topVectorTopics": topVectorTopics,
            "topColumns": topColumns,
            "recentLogs": recentLogs
        }
    except Exception as err:
        print(f"[Analytics Summary Error] {err}")
        return {
            "totalQueries": 0,
            "intentDistribution": {},
            "roleBreakdown": {},
            "topVectorTopics": [],
            "topColumns": [],
            "recentLogs": []
        }

# --- Per-Account User Chat Persistence Helpers ---

def saveUserChatHistory(username: str, chatId: str, title: str, historyJson: str):
    """Saves or updates a chat session for a specific user account."""
    try:
        dbConn = getWriteConnection()
        dbCursor = dbConn.cursor()
        dbCursor.execute("""
            INSERT OR REPLACE INTO UserChatHistories (chatId, username, title, historyJson, updatedAt)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (chatId, username, title, historyJson))
        dbConn.commit()
        dbConn.close()
        return True
    except Exception as err:
        print(f"[Save User Chat Error] {err}")
        return False

def getUserChatHistories(username: str) -> list:
    """Retrieves all saved chat sessions for a specific user account ordered by latest update."""
    try:
        dbConn = getReadOnlyConnection()
        dbCursor = dbConn.cursor()
        dbCursor.execute("""
            SELECT chatId, title, historyJson, updatedAt 
            FROM UserChatHistories 
            WHERE username = ? 
            ORDER BY updatedAt DESC
        """, (username,))
        rows = dbCursor.fetchall()
        dbConn.close()

        chats = []
        for r in rows:
            try:
                parsed_history = json.loads(r[2])
            except Exception:
                parsed_history = []
            chats.append({
                "id": r[0],
                "title": r[1],
                "history": parsed_history,
                "updatedAt": r[3]
            })
        return chats
    except Exception as err:
        print(f"[Get User Chats Error] {err}")
        return []

def deleteUserChatHistory(chatId: str, username: str) -> bool:
    """Deletes a specific saved chat session for a user account."""
    try:
        dbConn = getWriteConnection()
        dbCursor = dbConn.cursor()
        dbCursor.execute("""
            DELETE FROM UserChatHistories WHERE chatId = ? AND username = ?
        """, (chatId, username))
        dbConn.commit()
        dbConn.close()
        return True
    except Exception as err:
        print(f"[Delete User Chat Error] {err}")
        return False
