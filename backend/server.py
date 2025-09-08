from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import io
import base64
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone
import json
import asyncio
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
from emergentintegrations.llm.chat import LlmChat, UserMessage


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class GrammarCheckRequest(BaseModel):
    text: str
    session_id: str

class GrammarCheckResponse(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    text: str
    has_errors: bool
    errors: List[Dict[str, Any]]
    screenshot_base64: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class GrammarSession(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    is_active: bool = False
    text_content: str = ""
    error_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_updated: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SessionStatusResponse(BaseModel):
    session_id: str
    is_active: bool
    error_count: int
    checks_performed: int


# LLM Chat setup
llm_key = os.environ.get('EMERGENT_LLM_KEY')

async def check_grammar_with_llm(text: str) -> Dict[str, Any]:
    """Check grammar using LLM and return structured results"""
    try:
        chat = LlmChat(
            api_key=llm_key,
            session_id=f"grammar-check-{uuid.uuid4()}",
            system_message="""You are a grammar checking expert. Analyze the given text for grammar mistakes, spelling errors, and style issues.

Respond with a JSON object containing:
{
    "has_errors": boolean,
    "errors": [
        {
            "type": "grammar|spelling|style",
            "text": "incorrect text",
            "correction": "corrected text",
            "explanation": "brief explanation",
            "position": "approximate position in text"
        }
    ],
    "overall_score": number (1-10, 10 being perfect)
}

Only respond with valid JSON, no other text."""
        ).with_model("openai", "gpt-4o-mini")

        user_message = UserMessage(text=f"Check this text for grammar mistakes: {text}")
        response = await chat.send_message(user_message)
        
        # Parse the response
        try:
            result = json.loads(response)
            return result
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            return {
                "has_errors": False,
                "errors": [],
                "overall_score": 8
            }
    except Exception as e:
        logging.error(f"LLM grammar check failed: {str(e)}")
        return {
            "has_errors": False,
            "errors": [],
            "overall_score": 8
        }

async def take_screenshot_with_errors(text: str, errors: List[Dict[str, Any]]) -> str:
    """Take a screenshot of text and mark errors with red circles"""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
            )
            page = await browser.new_page()
            
            # Set viewport size
            await page.set_viewport_size({"width": 1200, "height": 800})
            
            # Create HTML content with the text
            html_content = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <style>
                    body {{
                        font-family: 'Arial', sans-serif;
                        font-size: 18px;
                        line-height: 1.6;
                        padding: 40px;
                        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                        color: #333;
                        margin: 0;
                    }}
                    .container {{
                        background: white;
                        padding: 30px;
                        border-radius: 15px;
                        box-shadow: 0 20px 40px rgba(0,0,0,0.1);
                        max-width: 800px;
                        margin: 0 auto;
                        position: relative;
                    }}
                    .header {{
                        text-align: center;
                        margin-bottom: 30px;
                        color: #5a67d8;
                        font-size: 28px;
                        font-weight: bold;
                    }}
                    .text-content {{
                        font-size: 16px;
                        line-height: 1.8;
                        background: #f8f9ff;
                        padding: 25px;
                        border-radius: 12px;
                        border: 2px solid #e2e8f0;
                        position: relative;
                    }}
                    .error-marker {{
                        position: absolute;
                        width: 30px;
                        height: 30px;
                        border: 3px solid #ff4757;
                        border-radius: 50%;
                        background: rgba(255, 71, 87, 0.1);
                        pointer-events: none;
                        animation: pulse 2s infinite;
                    }}
                    @keyframes pulse {{
                        0% {{ transform: scale(1); opacity: 1; }}
                        50% {{ transform: scale(1.1); opacity: 0.7; }}
                        100% {{ transform: scale(1); opacity: 1; }}
                    }}
                    .stats {{
                        margin-top: 20px;
                        text-align: center;
                        color: #666;
                        font-size: 14px;
                    }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">Grammar Check Results</div>
                    <div class="text-content" id="textContent">
                        {text.replace(chr(10), '<br>')}
                    </div>
                    <div class="stats">
                        Errors found: {len(errors)} | Timestamp: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
                    </div>
                </div>
            </body>
            </html>
            """
            
            await page.set_content(html_content)
            await page.wait_for_load_state('networkidle')
            
            # Add red circle markers for errors
            if errors:
                for i, error in enumerate(errors):
                    await page.evaluate(f"""
                        (function() {{
                            const marker = document.createElement('div');
                            marker.className = 'error-marker';
                            marker.style.left = '{50 + (i * 60) % 600}px';
                            marker.style.top = '{100 + (i * 40)}px';
                            document.querySelector('.text-content').appendChild(marker);
                        }})();
                    """)
            
            # Take screenshot
            screenshot_bytes = await page.screenshot(
                full_page=False,
                quality=20,
                type='jpeg'
            )
            
            await browser.close()
            
            # Convert to base64
            screenshot_base64 = base64.b64encode(screenshot_bytes).decode('utf-8')
            return screenshot_base64
            
    except Exception as e:
        logging.error(f"Screenshot failed: {str(e)}")
        return ""

# API Routes
@api_router.post("/grammar/start-session")
async def start_grammar_session():
    """Start a new grammar checking session"""
    session = GrammarSession()
    session_dict = session.dict()
    session_dict['is_active'] = True
    
    # Convert datetime objects to ISO strings for MongoDB
    session_dict['created_at'] = session_dict['created_at'].isoformat()
    session_dict['last_updated'] = session_dict['last_updated'].isoformat()
    
    await db.grammar_sessions.insert_one(session_dict)
    return {"session_id": session.id, "status": "started", "message": "Grammar checking session started"}

@api_router.post("/grammar/stop-session/{session_id}")
async def stop_grammar_session(session_id: str):
    """Stop a grammar checking session"""
    result = await db.grammar_sessions.update_one(
        {"id": session_id},
        {"$set": {"is_active": False, "last_updated": datetime.now(timezone.utc).isoformat()}}
    )
    
    if result.modified_count:
        return {"session_id": session_id, "status": "stopped", "message": "Grammar checking session stopped"}
    else:
        raise HTTPException(status_code=404, detail="Session not found")

@api_router.post("/grammar/check", response_model=GrammarCheckResponse)
async def check_grammar(request: GrammarCheckRequest, background_tasks: BackgroundTasks):
    """Check grammar for the provided text"""
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty")
    
    try:
        # Check if session exists and is active
        session = await db.grammar_sessions.find_one({"id": request.session_id, "is_active": True})
        if not session:
            raise HTTPException(status_code=404, detail="Active session not found")
        
        # Perform grammar check
        grammar_result = await check_grammar_with_llm(request.text)
        
        # Create response object
        response = GrammarCheckResponse(
            session_id=request.session_id,
            text=request.text,
            has_errors=grammar_result.get('has_errors', False),
            errors=grammar_result.get('errors', [])
        )
        
        # Take screenshot if errors found
        if response.has_errors:
            screenshot_b64 = await take_screenshot_with_errors(request.text, response.errors)
            response.screenshot_base64 = screenshot_b64
        
        # Store result in database
        result_dict = response.dict()
        result_dict['timestamp'] = result_dict['timestamp'].isoformat()
        await db.grammar_checks.insert_one(result_dict)
        
        # Update session stats
        await db.grammar_sessions.update_one(
            {"id": request.session_id},
            {
                "$set": {"last_updated": datetime.now(timezone.utc).isoformat()},
                "$inc": {"error_count": len(response.errors)}
            }
        )
        
        return response
        
    except Exception as e:
        logging.error(f"Grammar check failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Grammar check failed: {str(e)}")

@api_router.get("/grammar/session/{session_id}/status", response_model=SessionStatusResponse)
async def get_session_status(session_id: str):
    """Get status of a grammar checking session"""
    session = await db.grammar_sessions.find_one({"id": session_id})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Count checks performed
    checks_count = await db.grammar_checks.count_documents({"session_id": session_id})
    
    return SessionStatusResponse(
        session_id=session_id,
        is_active=session.get('is_active', False),
        error_count=session.get('error_count', 0),
        checks_performed=checks_count
    )

@api_router.get("/grammar/session/{session_id}/history")
async def get_grammar_history(session_id: str, limit: int = 10):
    """Get grammar check history for a session"""
    history = await db.grammar_checks.find(
        {"session_id": session_id}
    ).sort([("timestamp", -1)]).limit(limit).to_list(limit)
    
    return {"session_id": session_id, "history": history}

@api_router.get("/")
async def root():
    return {"message": "Grammar Guard API is running", "version": "1.0.0"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()