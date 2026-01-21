# Spatial Weaver: Pop-Up Architect

> 🏆 **Gemini 3 Hackathon Project** - A Spatial Design Intelligence system that bridges semantic intent with geometric precision.

## Overview

Spatial Weaver is an AI-powered architectural assistant that uses **Gemini 3's advanced reasoning** to design pop-up retail spaces in AR. It translates natural language descriptions like "premium" or "cozy" into precise 3D object placements.

### The "Action Era" Architecture

```
Sense → Plan → Execute → Verify → Correct
```

- **Sense**: WebXR frontend detects spatial anchors (floor, walls)
- **Plan**: Gemini 3 reasons with high thinking level
- **Execute**: Tool calls place virtual objects relative to anchors
- **Verify**: Critique AR placements for conflicts
- **Correct**: Self-healing loop for design issues

## Quick Start

```bash
# 1. Clone and setup
cd spatial-weaver
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2. Configure API key
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY

# 3. Run server
python -m uvicorn backend.main:app --reload --port 8000

# 4. Test endpoints
curl http://localhost:8000/api/health
curl http://localhost:8000/api/tools
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Service health check |
| `/api/tools` | GET | List available spatial tools |
| `/api/mock-anchors` | GET | Preview mock WebXR data |
| `/api/orchestrate` | POST | Single-turn design orchestration |
| `/api/agent` | POST | Autonomous multi-step design loop |

## Spatial Toolset

The Gemini 3 agent can call these tools:

1. **`get_spatial_anchors`** - Query floor/wall positions from WebXR
2. **`place_virtual_object`** - Place 3D models relative to anchors
3. **`generate_material_prompt`** - Create Imagen-ready texture prompts
4. **`critique_ar_placement`** - Analyze AR scene for issues

## Project Structure

```
spatial-weaver/
├── backend/
│   ├── main.py                # FastAPI server
│   ├── gemini_orchestrator.py # Gemini 3 brain + tools
│   └── assets/                # glTF models
├── frontend/
│   ├── index.html             # WebXR entry (A-Frame)
│   └── js/ar_bridge.js        # AR Bridge logic
├── requirements.txt
└── .env.example
```

## Tech Stack

- **Backend**: Python, FastAPI, google-genai SDK
- **AI**: Gemini 3 Flash/Pro with Thinking Levels
- **Frontend**: WebXR, A-Frame (coming soon)

## License

MIT
