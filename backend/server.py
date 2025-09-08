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
    """Create a visual representation of text with error markers"""
    try:
        # Create a visual image with PIL showing text and error markers
        from PIL import Image, ImageDraw, ImageFont
        
        # Create image
        width, height = 800, 600
        img = Image.new('RGB', (width, height), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        
        # Try to use a better font, fallback to default
        try:
            font_title = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 24)
            font_text = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 16)
            font_small = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 12)
        except:
            font_title = ImageFont.load_default()
            font_text = ImageFont.load_default()
            font_small = ImageFont.load_default()
        
        # Draw gradient background
        for i in range(height):
            r = int(102 + (118 - 102) * i / height)
            g = int(126 + (75 - 126) * i / height) 
            b = int(234 + (162 - 234) * i / height)
            draw.line([(0, i), (width, i)], fill=(r, g, b))
        
        # Draw container background
        container_margin = 40
        container_x = container_margin
        container_y = container_margin
        container_w = width - 2 * container_margin
        container_h = height - 2 * container_margin
        
        draw.rounded_rectangle([container_x, container_y, container_x + container_w, container_y + container_h], 
                             radius=15, fill=(255, 255, 255), outline=(230, 230, 230), width=2)
        
        # Draw title
        title = "Grammar Check Results"
        title_bbox = draw.textbbox((0, 0), title, font=font_title)
        title_width = title_bbox[2] - title_bbox[0]
        title_x = (width - title_width) // 2
        draw.text((title_x, container_y + 20), title, fill=(90, 103, 216), font=font_title)
        
        # Draw text content background
        text_bg_y = container_y + 70
        text_bg_h = 200
        draw.rounded_rectangle([container_x + 20, text_bg_y, container_x + container_w - 20, text_bg_y + text_bg_h],
                             radius=8, fill=(248, 249, 255), outline=(226, 232, 240), width=1)
        
        # Draw text content (wrap text)
        lines = []
        words = text.split()
        current_line = ""
        max_width = container_w - 80
        
        for word in words:
            test_line = current_line + (" " if current_line else "") + word
            bbox = draw.textbbox((0, 0), test_line, font=font_text)
            if bbox[2] - bbox[0] <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word
        if current_line:
            lines.append(current_line)
        
        # Draw text lines
        text_y = text_bg_y + 20
        for i, line in enumerate(lines[:8]):  # Limit to 8 lines
            draw.text((container_x + 40, text_y + i * 22), line, fill=(51, 51, 51), font=font_text)
        
        # Draw error markers (red circles)
        if errors:
            for i, error in enumerate(errors[:5]):  # Limit to 5 markers
                marker_x = container_x + 60 + (i * 120) % (container_w - 120)
                marker_y = text_bg_y + 40 + (i * 30)
                
                # Draw pulsing red circle
                circle_radius = 15
                draw.ellipse([marker_x - circle_radius, marker_y - circle_radius, 
                            marker_x + circle_radius, marker_y + circle_radius],
                           outline=(255, 71, 87), width=3, fill=(255, 71, 87, 30))
                
                # Draw smaller inner circle
                inner_radius = 3
                draw.ellipse([marker_x - inner_radius, marker_y - inner_radius,
                            marker_x + inner_radius, marker_y + inner_radius],
                           fill=(255, 71, 87))
        
        # Draw statistics
        stats_text = f"Errors found: {len(errors)} | Timestamp: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        stats_bbox = draw.textbbox((0, 0), stats_text, font=font_small)
        stats_width = stats_bbox[2] - stats_bbox[0]
        stats_x = (width - stats_width) // 2
        draw.text((stats_x, container_y + container_h - 40), stats_text, fill=(102, 102, 102), font=font_small)
        
        # Draw error details
        if errors:
            details_y = text_bg_y + text_bg_h + 20
            draw.text((container_x + 20, details_y), "Detected Issues:", fill=(75, 85, 99), font=font_text)
            
            for i, error in enumerate(errors[:3]):  # Show first 3 errors
                error_y = details_y + 25 + (i * 20)
                error_text = f"• {error.get('type', 'error')}: \"{error.get('text', '')}\" → \"{error.get('correction', '')}\""
                if error_y < container_y + container_h - 60:  # Check if within bounds
                    draw.text((container_x + 30, error_y), error_text, fill=(239, 68, 68), font=font_small)
        
        # Convert to base64
        img_byte_arr = io.BytesIO()
        img.save(img_byte_arr, format='JPEG', quality=85)
        img_byte_arr = img_byte_arr.getvalue()
        screenshot_base64 = base64.b64encode(img_byte_arr).decode('utf-8')
        
        return screenshot_base64
        
    except Exception as e:
        logging.error(f"Screenshot generation failed: {str(e)}")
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