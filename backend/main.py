"""
Spatial Weaver: FastAPI Server with WebSocket Bridge
====================================================
Async API server for the Spatial Design Intelligence system.

Endpoints:
- POST /api/orchestrate - Single-turn design orchestration
- POST /api/agent - Full autonomous design agent loop
- WS /ws/bridge - Real-time WebSocket for AR instructions
- GET /api/health - Health check

Features:
- CORS enabled for WebXR frontend
- WebSocket for real-time instruction push
- Static file serving for frontend
- Pydantic request/response validation
"""

import os
import json
import asyncio
from typing import Any
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Import orchestrator
from backend.gemini_orchestrator import (
    orchestrate_design, 
    run_design_agent,
    SPATIAL_TOOLS,
    handle_get_spatial_anchors
)

# Load environment (check both .env and .env.local)
load_dotenv()
load_dotenv(".env.local")


# =============================================================================
# PYDANTIC MODELS
# =============================================================================

class OrchestrationRequest(BaseModel):
    """Request model for design orchestration."""
    user_prompt: str = Field(
        ..., 
        description="The user's semantic design intent",
        examples=["Place a premium display stand near the entrance"]
    )
    world_state: dict | None = Field(
        default=None,
        description="Previous world state for continuity"
    )
    screenshot_base64: str | None = Field(
        default=None,
        description="Base64-encoded AR scene screenshot"
    )


class AgentRequest(BaseModel):
    """Request model for full agent loop."""
    user_prompt: str = Field(
        ...,
        description="Initial design intent for autonomous execution"
    )
    max_iterations: int = Field(
        default=10,
        ge=1,
        le=20,
        description="Maximum autonomous iterations"
    )
    stream_to_websocket: bool = Field(
        default=True,
        description="If True, stream instructions to connected WebSocket clients"
    )


class ToolCall(BaseModel):
    """Tool call structure."""
    name: str
    args: dict[str, Any]


class ToolResult(BaseModel):
    """Tool execution result."""
    tool: str
    result: dict[str, Any]


class OrchestrationResponse(BaseModel):
    """Response model for orchestration."""
    success: bool
    tool_calls: list[ToolCall] = []
    tool_results: list[ToolResult] = []
    text_response: str = ""
    world_state: dict = {}
    thinking_used: bool = False
    error: str | None = None


class AgentResponse(BaseModel):
    """Response model for agent loop."""
    success: bool
    final_state: dict | None = None
    iterations: list[dict] = []
    all_tool_calls: list[dict] = []
    final_critique: dict | None = None
    final_response: str | None = None
    total_iterations: int = 0
    error: str | None = None
    note: str | None = None


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    gemini_configured: bool
    websocket_clients: int


# =============================================================================
# WEBSOCKET CONNECTION MANAGER
# =============================================================================

class ConnectionManager:
    """
    Manages WebSocket connections for real-time AR instruction streaming.
    
    This enables the "push" architecture where the backend can send
    placement instructions to all connected AR clients immediately,
    without requiring the frontend to poll for updates.
    """
    
    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self.client_states: dict[WebSocket, dict] = {}  # Track per-client state
    
    async def connect(self, websocket: WebSocket):
        """Accept a new WebSocket connection."""
        await websocket.accept()
        self.active_connections.append(websocket)
        self.client_states[websocket] = {
            "connected_at": datetime.now().isoformat(),
            "anchor_data": None,
            "last_instruction": None
        }
        print(f"🔌 WebSocket client connected. Total: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket):
        """Remove a disconnected WebSocket."""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        if websocket in self.client_states:
            del self.client_states[websocket]
        print(f"🔌 WebSocket client disconnected. Total: {len(self.active_connections)}")
    
    async def send_instruction(self, websocket: WebSocket, instruction: dict):
        """Send instruction to a specific client."""
        try:
            await websocket.send_json(instruction)
            if websocket in self.client_states:
                self.client_states[websocket]["last_instruction"] = instruction
        except Exception as e:
            print(f"Error sending to client: {e}")
    
    async def broadcast_instruction(self, instruction: dict):
        """
        Broadcast an instruction to ALL connected clients.
        
        Instruction format:
        {
            "action": "place_object" | "remove_object" | "log" | "design_complete",
            "timestamp": "ISO timestamp",
            "data": { ... tool-specific data ... }
        }
        """
        instruction["timestamp"] = datetime.now().isoformat()
        
        # Send to all connected clients concurrently
        if self.active_connections:
            await asyncio.gather(
                *[self.send_instruction(ws, instruction) for ws in self.active_connections],
                return_exceptions=True
            )
            print(f"📡 Broadcast to {len(self.active_connections)} clients: {instruction['action']}")
    
    async def broadcast_log(self, message: str, level: str = "info"):
        """Send a log message to all clients for the System Log UI."""
        await self.broadcast_instruction({
            "action": "log",
            "data": {"message": message, "level": level}
        })
    
    def update_anchor_data(self, websocket: WebSocket, anchor_data: dict):
        """Store anchor data received from a client."""
        if websocket in self.client_states:
            self.client_states[websocket]["anchor_data"] = anchor_data
    
    def get_latest_anchor_data(self) -> dict | None:
        """Get the most recent anchor data from any connected client."""
        for ws in reversed(self.active_connections):
            data = self.client_states.get(ws, {}).get("anchor_data")
            if data:
                return data
        return None


# Global connection manager
manager = ConnectionManager()


# =============================================================================
# FASTAPI APP
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("⚠️  WARNING: GEMINI_API_KEY not found in environment")
    else:
        print("✅ Gemini API key configured")
    print("🚀 Spatial Weaver Orchestrator starting...")
    print("🌐 WebSocket bridge available at ws://localhost:8000/ws/bridge")
    yield
    print("👋 Spatial Weaver Orchestrator shutting down...")


app = FastAPI(
    title="Spatial Weaver: Pop-Up Architect",
    description=(
        "Gemini 3 Orchestrator for Spatial Design Intelligence. "
        "Translates semantic design intent into precise AR placements. "
        "Real-time WebSocket bridge for AR instruction streaming."
    ),
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware for WebXR frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# WEBSOCKET ENDPOINT
# =============================================================================

@app.websocket("/ws/bridge")
async def websocket_bridge(websocket: WebSocket):
    """
    WebSocket endpoint for real-time AR bridge communication.
    
    Messages FROM client (frontend → backend):
    - {"type": "anchor_data", "data": {...}} - Spatial anchor updates
    - {"type": "ready", "data": {...}} - Client ready confirmation
    - {"type": "placement_confirmed", "data": {...}} - Object placed successfully
    
    Messages TO client (backend → frontend):
    - {"action": "place_object", "data": {...}} - Place a virtual object
    - {"action": "log", "data": {...}} - System log message
    - {"action": "design_complete", "data": {...}} - Design finished
    """
    await manager.connect(websocket)
    
    # Send welcome message
    await manager.send_instruction(websocket, {
        "action": "connected",
        "timestamp": datetime.now().isoformat(),
        "data": {
            "message": "Connected to Spatial Weaver Orchestrator",
            "version": "2.0.0"
        }
    })
    
    try:
        while True:
            # Receive messages from frontend
            data = await websocket.receive_json()
            
            msg_type = data.get("type", "unknown")
            
            if msg_type == "anchor_data":
                # Frontend is sending spatial anchor updates
                manager.update_anchor_data(websocket, data.get("data", {}))
                await manager.send_instruction(websocket, {
                    "action": "anchor_received",
                    "timestamp": datetime.now().isoformat(),
                    "data": {"status": "ok"}
                })
                
            elif msg_type == "ready":
                # Frontend signals it's ready for instructions
                await manager.broadcast_log("AR Client ready for design instructions")
                
            elif msg_type == "placement_confirmed":
                # Frontend confirms an object was placed
                print(f"✓ Placement confirmed: {data.get('data', {})}")
                
            elif msg_type == "request_anchors":
                # Frontend requesting current anchor data (for sync)
                anchors = handle_get_spatial_anchors({"anchor_type": "all"})
                await manager.send_instruction(websocket, {
                    "action": "anchor_data",
                    "timestamp": datetime.now().isoformat(),
                    "data": anchors
                })
                
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        manager.disconnect(websocket)


# =============================================================================
# REST ENDPOINTS
# =============================================================================

@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    """Health check with WebSocket client count."""
    api_key = os.getenv("GEMINI_API_KEY")
    return HealthResponse(
        status="healthy",
        service="spatial-weaver-orchestrator",
        gemini_configured=bool(api_key),
        websocket_clients=len(manager.active_connections)
    )


@app.post("/api/orchestrate", response_model=OrchestrationResponse)
async def orchestrate(request: OrchestrationRequest):
    """Single-turn design orchestration."""
    try:
        result = orchestrate_design(
            user_prompt=request.user_prompt,
            world_state=request.world_state,
            screenshot_base64=request.screenshot_base64
        )
        
        if not result.get("success", False):
            raise HTTPException(
                status_code=500,
                detail=result.get("error", "Unknown orchestration error")
            )
        
        # Broadcast any place_virtual_object calls to WebSocket clients
        for tool_result in result.get("tool_results", []):
            if tool_result["tool"] == "place_virtual_object":
                await manager.broadcast_instruction({
                    "action": "place_object",
                    "data": tool_result["result"]["placement"]
                })
        
        return OrchestrationResponse(
            success=True,
            tool_calls=[ToolCall(**tc) for tc in result.get("tool_calls", [])],
            tool_results=[ToolResult(**tr) for tr in result.get("tool_results", [])],
            text_response=result.get("text_response", ""),
            world_state=result.get("world_state", {}),
            thinking_used=result.get("thinking_used", False)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/agent", response_model=AgentResponse)
async def run_agent(request: AgentRequest):
    """
    Full autonomous design agent with real-time WebSocket streaming.
    
    When stream_to_websocket is True, each placement instruction is
    immediately broadcast to all connected AR clients.
    """
    try:
        # Notify clients that agent is starting
        if request.stream_to_websocket:
            await manager.broadcast_log(f"🎯 Starting design: {request.user_prompt}")
        
        # Run the agent
        result = run_design_agent(
            user_prompt=request.user_prompt,
            max_iterations=request.max_iterations,
            verbose=True
        )
        
        if not result.get("success", False):
            if request.stream_to_websocket:
                await manager.broadcast_log(f"❌ Agent error: {result.get('error')}", "error")
            raise HTTPException(
                status_code=500,
                detail=result.get("error", "Agent execution failed")
            )
        
        # Stream all placement results to WebSocket clients
        if request.stream_to_websocket:
            for tool_call in result.get("all_tool_calls", []):
                if tool_call["name"] == "place_virtual_object":
                    placement = tool_call["result"].get("placement", {})
                    await manager.broadcast_instruction({
                        "action": "place_object",
                        "data": placement
                    })
                    # Small delay between placements for visual effect
                    await asyncio.sleep(0.5)
            
            # Signal design complete
            await manager.broadcast_instruction({
                "action": "design_complete",
                "data": {
                    "total_objects": len(result.get("final_state", {}).get("placed_objects", [])),
                    "iterations": result.get("total_iterations", 0),
                    "final_response": result.get("final_response", "")
                }
            })
        
        return AgentResponse(
            success=True,
            final_state=result.get("final_state"),
            iterations=result.get("iterations", []),
            all_tool_calls=result.get("all_tool_calls", []),
            final_critique=result.get("final_critique"),
            final_response=result.get("final_response"),
            total_iterations=result.get("total_iterations", 0),
            note=result.get("note")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        if request.stream_to_websocket:
            await manager.broadcast_log(f"❌ Error: {str(e)}", "error")
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# DEBUG & UTILITY ENDPOINTS
# =============================================================================

@app.get("/api/tools")
async def list_tools():
    """List available spatial tools."""
    return {"tools": SPATIAL_TOOLS, "count": len(SPATIAL_TOOLS)}


@app.get("/api/mock-anchors")
async def get_mock_anchors():
    """Get mock spatial anchor data."""
    return handle_get_spatial_anchors({"anchor_type": "all"})


@app.get("/api/ws-clients")
async def get_ws_clients():
    """Get information about connected WebSocket clients."""
    return {
        "count": len(manager.active_connections),
        "clients": [
            {
                "connected_at": state.get("connected_at"),
                "has_anchor_data": state.get("anchor_data") is not None
            }
            for state in manager.client_states.values()
        ]
    }


@app.post("/api/broadcast-test")
async def broadcast_test(message: str = "Test broadcast"):
    """Test endpoint to broadcast a message to all clients."""
    await manager.broadcast_log(message, "info")
    return {"sent_to": len(manager.active_connections), "message": message}


# =============================================================================
# STATIC FILE SERVING (Frontend)
# =============================================================================

# Serve frontend static files
app.mount("/js", StaticFiles(directory="frontend/js"), name="js")
app.mount("/textures", StaticFiles(directory="frontend/textures"), name="textures")
app.mount("/assets", StaticFiles(directory="backend/assets"), name="assets")


@app.get("/")
async def serve_frontend():
    """Serve the main WebXR frontend."""
    return FileResponse("frontend/index.html")


# =============================================================================
# RUN SERVER
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
