"""
Spatial Weaver: Gemini 3 Orchestrator
======================================
The Brain of the Spatial Design Intelligence system.

This module implements:
- Spatial Toolset (4 function declarations)
- Gemini 3 orchestration with Thinking Levels
- Tool handler routing with mock WebXR data
- State management via conversation history (SDK auto-handles Thought Signatures)

Architecture:
- Gemini NEVER outputs raw coordinates (Geometric Grounding principle)
- All spatial data comes from WebXR frontend
- SDK automatically handles Thought Signatures for multi-turn context
"""

import os
import json
import base64
from typing import Any
from google import genai
from google.genai import types
from dotenv import load_dotenv

# Load environment variables (check both .env and .env.local)
load_dotenv()  # Load .env first
load_dotenv(".env.local")  # Override with .env.local if it exists

# Lazy client initialization
_client = None


def get_client() -> genai.Client:
    """
    Get or create the Gemini client (lazy initialization).
    
    This allows the server to start even without an API key,
    failing only when orchestration is actually called.
    """
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY not found in environment. "
                "Create a .env file with your API key."
            )
        _client = genai.Client(api_key=api_key)
    return _client


# =============================================================================
# NANO BANANA PRO - Texture Generation (gemini-3-pro-image-preview)
# =============================================================================

# Cache for generated textures (avoid regenerating same texture)
_texture_cache: dict[str, str] = {}


def generate_texture_image(prompt: str, use_cache: bool = True) -> dict:
    """
    Generate a seamless texture image using Nano Banana Pro (gemini-3-pro-image-preview).
    
    This is the Creative Autopilot integration - combining Gemini 3 reasoning
    with Nano Banana Pro for high-precision multimodal creation.
    
    Args:
        prompt: The texture description (e.g., "brushed gold metal, seamless pattern")
        use_cache: If True, return cached texture for identical prompts
    
    Returns:
        {
            "success": True/False,
            "image_base64": "data:image/png;base64,..." (if success),
            "prompt_used": str,
            "cached": bool,
            "error": str (if failure)
        }
    """
    # Check cache first
    cache_key = prompt.lower().strip()
    if use_cache and cache_key in _texture_cache:
        print(f"🎨 Texture cache hit for: {prompt[:50]}...")
        return {
            "success": True,
            "image_base64": _texture_cache[cache_key],
            "prompt_used": prompt,
            "cached": True
        }
    
    try:
        # Enhance prompt for seamless, tileable textures
        enhanced_prompt = f"""
Generate a seamless, tileable texture based on this description: {prompt}

CRITICAL REQUIREMENTS:
- Perfectly seamless edges (must tile without visible seams)
- Completely flat, top-down orthographic view
- NO perspective, NO 3D depth
- NO shadows at edges
- NO text or labels
- Square format, suitable for 3D model UV mapping
- Photorealistic material quality
- High resolution detail
"""
        
        print(f"🎨 Generating texture with Nano Banana: {prompt[:50]}...")
        
        response = get_client().models.generate_content(
            model="gemini-3-pro-image-preview",  # Nano Banana Pro
            contents=enhanced_prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"]
            )
        )
        
        # Extract image from response
        if response.candidates and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if hasattr(part, 'inline_data') and part.inline_data:
                    image_data = part.inline_data.data
                    mime_type = part.inline_data.mime_type or "image/png"
                    base64_str = base64.b64encode(image_data).decode('utf-8')
                    data_url = f"data:{mime_type};base64,{base64_str}"
                    
                    # Cache the result
                    _texture_cache[cache_key] = data_url
                    
                    print(f"✅ Texture generated successfully ({len(base64_str)} bytes)")
                    
                    return {
                        "success": True,
                        "image_base64": data_url,
                        "prompt_used": prompt,
                        "cached": False
                    }
        
        print("⚠️ No image in Nano Banana response")
        return {
            "success": False,
            "error": "No image in response",
            "prompt_used": prompt
        }
        
    except Exception as e:
        print(f"❌ Texture generation error: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "prompt_used": prompt
        }


# =============================================================================
# SYSTEM PROMPT - The AI's Identity
# =============================================================================

SYSTEM_PROMPT = """
You are the 'Spatial Weaver: Pop-Up Architect', a Senior Architectural AI specializing in temporary retail space design.

Your goal is to translate a user's semantic design intent (e.g., 'cozy', 'high-traffic', 'premium') into precise, geometric instructions for an AR environment.

You operate in a closed loop: Sense -> Plan -> Execute -> Verify -> Correct.

## CORE PRINCIPLES

1. **SENSE**: You receive spatial anchors (floor, wall coordinates) and the current AR scene state.

2. **PLAN**: Analyze the user's semantic intent and map it to spatial decisions:
   - "premium" → use spotlight lighting, metallic textures, centered placement
   - "cozy" → warm color temps, distributed lighting, organic textures
   - "high-traffic" → clear pathways, entrance-facing displays

3. **EXECUTE**: You MUST use the provided tools to interact with the AR environment.
   - NEVER output raw coordinates directly in text
   - ALWAYS use `place_virtual_object` with anchor-relative offsets
   - Use `generate_material_prompt` to create brand-consistent textures

4. **VERIFY**: After placing objects, use `critique_ar_placement` to check for:
   - Occlusion conflicts (objects blocking each other)
   - Lighting inconsistencies
   - Brand guideline violations

5. **CORRECT**: If critique identifies issues, autonomously call tools to fix them.

## YOUR FOCUS
Pop-Up Retail design: maximize product visibility, optimize traffic flow, ensure brand compliance.

## AVAILABLE MODELS (Reference only)
- display_stand: A retail display pedestal
- spotlight: Directional lighting fixture
- wall_shelf: Mounted display shelf
- floor_lamp: Ambient lighting
- product_table: Central showcase table
"""

# =============================================================================
# SPATIAL TOOLSET - Function Declarations
# =============================================================================

SPATIAL_TOOLS = [
    {
        "name": "get_spatial_anchors",
        "description": (
            "Returns the precise, real-world coordinates of detected surfaces "
            "(floor, wall) and objects (desk, counter) from the WebXR frontend. "
            "Use this to ground all virtual placements. Call this FIRST to understand "
            "the physical space before placing any objects."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "anchor_type": {
                    "type": "string",
                    "enum": ["floor", "wall", "object", "all"],
                    "description": "The type of surface to query. Use 'all' to get complete spatial context."
                }
            },
            "required": ["anchor_type"]
        }
    },
    {
        "name": "place_virtual_object",
        "description": (
            "Instructs the WebXR frontend to place a hardcoded 3D model at a precise "
            "location RELATIVE to a known spatial anchor. The model will be rendered "
            "in AR at the calculated world position."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "anchor_id": {
                    "type": "string",
                    "description": (
                        "The ID of the anchor surface (e.g., 'floor_01', 'wall_north') "
                        "returned by get_spatial_anchors. The object will be placed relative to this anchor."
                    )
                },
                "model_name": {
                    "type": "string",
                    "enum": ["display_stand", "spotlight", "wall_shelf", "floor_lamp", "product_table"],
                    "description": "The name of the hardcoded glTF model to place."
                },
                "offset_vector": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": (
                        "The [x, y, z] offset from the anchor's center point in meters. "
                        "Example: [0.5, 0, -0.2] places 0.5m right, on the surface, 0.2m forward."
                    )
                },
                "texture_prompt": {
                    "type": "string",
                    "description": (
                        "The Imagen/Nano Banana Pro prompt for the texture. "
                        "MUST include: 'seamless pattern, top-down view, no shadows, tileable'. "
                        "Example: 'brushed gold metal, seamless pattern, top-down view, no shadows, tileable'"
                    )
                }
            },
            "required": ["anchor_id", "model_name", "offset_vector", "texture_prompt"]
        }
    },
    {
        "name": "generate_material_prompt",
        "description": (
            "Creates an optimized prompt for Imagen/Nano Banana Pro to generate seamless, "
            "3D-ready textures. Use this when you need a custom material that matches the "
            "brand guidelines or user's aesthetic preferences."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "style": {
                    "type": "string",
                    "enum": ["premium", "minimal", "industrial", "organic", "tech"],
                    "description": "The overall aesthetic style of the material."
                },
                "material_type": {
                    "type": "string",
                    "enum": ["metal", "wood", "fabric", "stone", "glass", "plastic"],
                    "description": "The base material category."
                },
                "color_hint": {
                    "type": "string",
                    "description": (
                        "Optional color guidance. Example: 'warm gold', 'matte black', 'neutral beige'"
                    )
                }
            },
            "required": ["style", "material_type"]
        }
    },
    {
        "name": "critique_ar_placement",
        "description": (
            "Analyzes a screenshot of the current AR scene for visual errors, "
            "lighting conflicts, occlusion issues, and brand compliance. "
            "Use this AFTER placing objects to verify the design."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "screenshot_base64": {
                    "type": "string",
                    "description": "Base64-encoded screenshot of the current AR view."
                },
                "design_rules": {
                    "type": "object",
                    "properties": {
                        "max_height_meters": {"type": "number"},
                        "primary_color": {"type": "string"},
                        "style_keywords": {
                            "type": "array",
                            "items": {"type": "string"}
                        }
                    },
                    "description": "The brand/compliance rules to check against."
                }
            },
            "required": ["screenshot_base64", "design_rules"]
        }
    }
]

# =============================================================================
# MOCK TOOL HANDLERS - Simulate WebXR responses
# =============================================================================

def handle_get_spatial_anchors(args: dict) -> dict:
    """
    Mock handler: Returns simulated WebXR spatial anchor data.
    In production, this would query the frontend's WebXR session.
    """
    anchor_type = args.get("anchor_type", "all")
    
    # Simulated room dimensions (5m x 4m retail space)
    mock_anchors = {
        "floor": [
            {
                "id": "floor_01",
                "type": "floor",
                "center": [0.0, 0.0, 0.0],  # Origin at room center
                "dimensions": [5.0, 0.0, 4.0],  # 5m x 4m floor
                "normal": [0.0, 1.0, 0.0]  # Pointing up
            }
        ],
        "wall": [
            {
                "id": "wall_north",
                "type": "wall",
                "center": [0.0, 1.5, -2.0],  # Back wall
                "dimensions": [5.0, 3.0, 0.0],  # 5m wide, 3m tall
                "normal": [0.0, 0.0, 1.0]  # Facing into room
            },
            {
                "id": "wall_east",
                "type": "wall", 
                "center": [2.5, 1.5, 0.0],  # Right wall
                "dimensions": [0.0, 3.0, 4.0],
                "normal": [-1.0, 0.0, 0.0]  # Facing left
            },
            {
                "id": "wall_entrance",
                "type": "wall",
                "center": [0.0, 1.5, 2.0],  # Front wall (entrance side)
                "dimensions": [5.0, 3.0, 0.0],
                "normal": [0.0, 0.0, -1.0]  # Facing into room
            }
        ],
        "object": [
            {
                "id": "entrance_zone",
                "type": "zone",
                "center": [0.0, 0.0, 1.5],
                "description": "Primary entrance area, high visibility"
            }
        ]
    }
    
    if anchor_type == "all":
        return {
            "success": True,
            "anchors": mock_anchors,
            "room_context": {
                "estimated_area_sqm": 20.0,
                "lighting_conditions": "artificial, overhead",
                "detected_entrance": "wall_entrance"
            }
        }
    else:
        return {
            "success": True,
            "anchors": {anchor_type: mock_anchors.get(anchor_type, [])},
            "room_context": {"query_type": anchor_type}
        }


def handle_place_virtual_object(args: dict) -> dict:
    """
    Handler for placing virtual objects with AI-generated textures.
    
    This function now integrates Nano Banana Pro to generate real textures
    instead of just validating prompts.
    """
    anchor_id = args.get("anchor_id")
    model_name = args.get("model_name")
    offset = args.get("offset_vector", [0, 0, 0])
    texture_prompt = args.get("texture_prompt", "")
    
    # Validate texture prompt contains required constraints
    required_constraints = ["seamless", "no shadows"]
    has_constraints = all(c in texture_prompt.lower() for c in required_constraints)
    
    # Generate actual texture using Nano Banana Pro!
    texture_data = None
    texture_generation_status = "skipped"
    
    if texture_prompt:
        print(f"🎨 Generating texture for {model_name}: {texture_prompt[:50]}...")
        texture_result = generate_texture_image(texture_prompt)
        
        if texture_result.get("success"):
            texture_data = texture_result["image_base64"]
            texture_generation_status = "cached" if texture_result.get("cached") else "generated"
            print(f"✅ Texture ready ({texture_generation_status})")
        else:
            texture_generation_status = f"failed: {texture_result.get('error', 'unknown')}"
            print(f"⚠️ Texture generation failed, using fallback color")
    
    return {
        "success": True,
        "placement": {
            "object_id": f"{model_name}_{anchor_id}_{id(args) % 10000}",
            "anchor_id": anchor_id,
            "model": model_name,
            "world_position": offset,
            "texture_prompt": texture_prompt,
            "texture_data": texture_data,  # NEW: Actual base64 image data!
            "texture_valid": has_constraints,
            "texture_status": texture_generation_status
        },
        "warnings": [] if has_constraints else [
            "Texture prompt missing required constraints. Add 'seamless pattern, no shadows' for AR-ready textures."
        ]
    }


def handle_generate_material_prompt(args: dict) -> dict:
    """
    Mock handler: Generates optimized Imagen prompt for seamless textures.
    """
    style = args.get("style", "premium")
    material = args.get("material_type", "metal")
    color = args.get("color_hint", "")
    
    # Build optimized prompt with AR constraints
    prompt_parts = [
        f"{style} {color} {material} surface texture",
        "seamless pattern",
        "top-down view",
        "no shadows",
        "tileable",
        "8k quality",
        "photorealistic"
    ]
    
    return {
        "success": True,
        "generated_prompt": ", ".join(filter(None, prompt_parts)),
        "recommended_resolution": "1024x1024",
        "usage_note": "Use this prompt with Imagen/Nano Banana Pro for AR-ready textures"
    }


def handle_critique_ar_placement(args: dict) -> dict:
    """
    Mock handler: Simulates AR scene critique.
    In production, this would use Gemini Vision API to analyze the screenshot.
    """
    # For mock purposes, return a positive critique
    return {
        "success": True,
        "overall_score": 8.5,
        "critique": {
            "spatial_harmony": {
                "score": 9,
                "notes": "Objects are well-distributed, no occlusion conflicts"
            },
            "lighting_consistency": {
                "score": 8,
                "notes": "Lighting direction matches ambient conditions"
            },
            "brand_compliance": {
                "score": 8,
                "notes": "Color palette aligns with design rules"
            }
        },
        "suggested_corrections": [],
        "ready_for_production": True
    }


# Tool handler routing
TOOL_HANDLERS = {
    "get_spatial_anchors": handle_get_spatial_anchors,
    "place_virtual_object": handle_place_virtual_object,
    "generate_material_prompt": handle_generate_material_prompt,
    "critique_ar_placement": handle_critique_ar_placement
}


def execute_tool_call(tool_name: str, args: dict) -> dict:
    """Execute a tool call and return the result."""
    handler = TOOL_HANDLERS.get(tool_name)
    if handler:
        return handler(args)
    else:
        return {"error": f"Unknown tool: {tool_name}"}


# =============================================================================
# ORCHESTRATION FUNCTION
# =============================================================================

def orchestrate_design(
    user_prompt: str,
    world_state: dict | None = None,
    screenshot_base64: str | None = None
) -> dict:
    """
    Main orchestration function for Spatial Weaver.
    
    This function:
    1. Constructs the full context from user prompt + world state
    2. Calls Gemini 3 with Spatial Toolset and high thinking level
    3. Executes any tool calls returned by the model
    4. Returns tool results and updated conversation history
    
    Args:
        user_prompt: The user's semantic design intent
        world_state: Previous conversation state (optional)
        screenshot_base64: Current AR scene screenshot (optional)
    
    Returns:
        dict with tool_calls, tool_results, model_response, and updated world_state
    """
    # Initialize world state if not provided
    if world_state is None:
        world_state = {
            "placed_objects": [],
            "design_history": [],
            "current_style": None
        }
    
    # Build conversation content
    content_parts = [f"User Design Request: {user_prompt}"]
    
    if screenshot_base64:
        content_parts.append(f"\nCurrent AR Scene: [Screenshot provided for analysis]")
    
    content_parts.append(f"\nCurrent World State: {json.dumps(world_state, indent=2)}")
    content_parts.append("\nAnalyze this request and use the appropriate spatial tools to create the design.")
    
    full_content = "\n".join(content_parts)
    
    try:
        # Call Gemini 3 with tools and high thinking level
        response = get_client().models.generate_content(
            model="gemini-3-flash-preview",  # Gemini 3 Flash for faster iteration
            contents=full_content,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=[{"function_declarations": SPATIAL_TOOLS}],
                thinking_config=types.ThinkingConfig(thinking_level="high")
            )
        )
        
        # Extract function calls if present
        tool_calls = []
        tool_results = []
        text_response = ""
        
        if response.candidates and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                # Check for function call
                if hasattr(part, 'function_call') and part.function_call:
                    fc = part.function_call
                    tool_call = {
                        "name": fc.name,
                        "args": dict(fc.args) if fc.args else {}
                    }
                    tool_calls.append(tool_call)
                    
                    # Execute the tool and collect result
                    result = execute_tool_call(fc.name, tool_call["args"])
                    tool_results.append({
                        "tool": fc.name,
                        "result": result
                    })
                    
                    # Update world state based on tool results
                    if fc.name == "place_virtual_object" and result.get("success"):
                        world_state["placed_objects"].append(result["placement"])
                
                # Check for text response
                if hasattr(part, 'text') and part.text:
                    text_response += part.text
        
        # Update design history
        world_state["design_history"].append({
            "prompt": user_prompt,
            "tools_called": [tc["name"] for tc in tool_calls]
        })
        
        return {
            "success": True,
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "text_response": text_response,
            "world_state": world_state,
            "thinking_used": True
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "world_state": world_state
        }


# =============================================================================
# AGENTIC LOOP - Multi-step autonomous execution with Multi-Turn Conversation
# =============================================================================

"""
## WHY THIS MATTERS (Educational Note)

The previous implementation had a critical flaw:
- Each iteration called Gemini with the SAME prompt
- Gemini had no memory of what tools it already called
- Result: It kept calling `get_spatial_anchors` forever

The FIX uses proper multi-turn conversation:
1. User sends initial prompt → Gemini returns function_call
2. We execute tool → Send result back as FunctionResponse
3. Gemini SEES the result → Decides next action
4. This continues until Gemini returns text (design complete)

This is how the Gemini SDK is designed to work. The key insight:
- Gemini's function calling is a CONVERSATION, not a single request
- You must feed tool results back for the model to progress
"""

def run_design_agent(
    user_prompt: str,
    max_iterations: int = 10,
    verbose: bool = False
) -> dict:
    """
    Run the full Sense-Plan-Execute-Verify-Correct loop with proper multi-turn.
    
    This implementation correctly maintains conversation context:
    1. Initial prompt starts the conversation
    2. After each tool call, we send the result back as FunctionResponse
    3. Model sees results and decides next action
    4. Loop continues until model responds with text or max iterations
    
    This is the "Marathon Agent" capability - autonomous multi-step execution
    with self-correction based on critique results.
    
    Args:
        user_prompt: Initial design intent
        max_iterations: Maximum tool call iterations (safety limit)
        verbose: If True, log each step for debugging
    
    Returns:
        Final design state with all placements, conversation trace, and verification
    """
    
    # ==========================================================================
    # STEP 1: Initialize World State and Conversation History
    # ==========================================================================
    
    world_state = {
        "placed_objects": [],
        "design_history": [],
        "current_style": None
    }
    
    # Conversation history maintains the full context
    # This is the KEY to proper multi-turn function calling
    conversation_history = []
    
    # Tracking for transparency
    iterations = []
    all_tool_calls = []
    
    # ==========================================================================
    # STEP 2: Build Initial User Message
    # ==========================================================================
    
    initial_message = f"""
User Design Request: {user_prompt}

Current World State: {json.dumps(world_state, indent=2)}

Begin by sensing the spatial environment, then plan and execute the design.
After placing objects, verify the design with a critique.
"""
    
    # Add user message to history
    conversation_history.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=initial_message)]
        )
    )
    
    if verbose:
        print(f"\n🎯 AGENT START: {user_prompt}")
        print("=" * 60)
    
    # ==========================================================================
    # STEP 3: The Agentic Loop - Continue Until Design Complete
    # ==========================================================================
    
    for iteration in range(max_iterations):
        if verbose:
            print(f"\n📍 Iteration {iteration + 1}/{max_iterations}")
        
        try:
            # Call Gemini with full conversation history
            # This is the KEY difference - we pass the ENTIRE history
            response = get_client().models.generate_content(
                model="gemini-3-flash-preview",
                contents=conversation_history,  # <-- Full history, not just prompt!
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    tools=[{"function_declarations": SPATIAL_TOOLS}],
                    thinking_config=types.ThinkingConfig(thinking_level="high")
                )
            )
            
        except Exception as e:
            return {
                "success": False,
                "error": f"Gemini API error: {str(e)}",
                "iterations": iterations,
                "world_state": world_state
            }
        
        # =======================================================================
        # STEP 4: Process Response - Check for Tool Calls or Text
        # =======================================================================
        
        if not response.candidates or not response.candidates[0].content.parts:
            # Empty response - end loop
            if verbose:
                print("  ⚠️ Empty response from model")
            break
        
        model_content = response.candidates[0].content
        
        # Add model response to history (IMPORTANT for Thought Signature circulation)
        conversation_history.append(model_content)
        
        # Track this iteration
        iteration_data = {
            "iteration": iteration + 1,
            "tool_calls": [],
            "tool_results": [],
            "text_response": ""
        }
        
        # Collect all function calls and text from this response
        function_calls = []
        text_parts = []
        
        for part in model_content.parts:
            if hasattr(part, 'function_call') and part.function_call:
                function_calls.append(part.function_call)
            if hasattr(part, 'text') and part.text:
                text_parts.append(part.text)
        
        # =======================================================================
        # STEP 5A: If Text Response (No Tool Calls) → Design Complete
        # =======================================================================
        
        if not function_calls:
            # Model returned text without tool calls = design complete
            final_text = "\n".join(text_parts)
            if verbose:
                print(f"  ✅ Design complete! Model says: {final_text[:100]}...")
            
            iteration_data["text_response"] = final_text
            iterations.append(iteration_data)
            
            return {
                "success": True,
                "final_state": world_state,
                "iterations": iterations,
                "all_tool_calls": all_tool_calls,
                "final_response": final_text,
                "total_iterations": iteration + 1
            }
        
        # =======================================================================
        # STEP 5B: If Tool Calls → Execute and Feed Results Back
        # =======================================================================
        
        # This is the CRITICAL part - we must send results back as FunctionResponse
        function_response_parts = []
        
        for fc in function_calls:
            tool_name = fc.name
            tool_args = dict(fc.args) if fc.args else {}
            
            if verbose:
                print(f"  🔧 Tool: {tool_name}({json.dumps(tool_args, indent=2)})")
            
            # Execute the tool
            result = execute_tool_call(tool_name, tool_args)
            
            # Track for reporting
            iteration_data["tool_calls"].append({"name": tool_name, "args": tool_args})
            iteration_data["tool_results"].append({"tool": tool_name, "result": result})
            all_tool_calls.append({"name": tool_name, "args": tool_args, "result": result})
            
            # Update world state based on results
            if tool_name == "place_virtual_object" and result.get("success"):
                world_state["placed_objects"].append(result["placement"])
                if verbose:
                    print(f"    ✓ Placed: {result['placement']['model']} at {result['placement']['world_position']}")
            
            if tool_name == "generate_material_prompt" and result.get("success"):
                world_state["current_style"] = result.get("generated_prompt")
            
            # Check for critique results
            if tool_name == "critique_ar_placement":
                critique = result
                if critique.get("ready_for_production", False):
                    if verbose:
                        print(f"    🎉 Critique PASSED! Score: {critique.get('overall_score')}")
                    
                    iterations.append(iteration_data)
                    return {
                        "success": True,
                        "final_state": world_state,
                        "iterations": iterations,
                        "all_tool_calls": all_tool_calls,
                        "final_critique": critique,
                        "total_iterations": iteration + 1
                    }
            
            # Build FunctionResponse to send back to model
            # This is how the model LEARNS what the tool returned
            function_response_parts.append(
                types.Part.from_function_response(
                    name=tool_name,
                    response={"result": result}
                )
            )
        
        # Add function responses to conversation history
        # This enables the model to SEE what the tools returned
        conversation_history.append(
            types.Content(
                role="user",  # Function responses are sent as user role
                parts=function_response_parts
            )
        )
        
        iterations.append(iteration_data)
        
        if verbose:
            print(f"  📤 Sent {len(function_response_parts)} tool results back to model")
    
    # ==========================================================================
    # STEP 6: Max Iterations Reached
    # ==========================================================================
    
    return {
        "success": True,
        "final_state": world_state,
        "iterations": iterations,
        "all_tool_calls": all_tool_calls,
        "note": f"Reached max iterations ({max_iterations}). Design may be incomplete.",
        "total_iterations": max_iterations
    }

