/**
 * Spatial Weaver: AR Bridge
 * ==========================
 * Handles WebSocket communication, AI instruction execution, and AR scene management.
 * 
 * Architecture:
 * - WebSocket: Real-time bidirectional communication with orchestrator
 * - Instruction Handler: Executes AI commands (place_object, remove_object, etc.)
 * - Anchor Manager: Tracks spatial anchors for placement calculations
 * - UI Controller: Updates system log, counters, and status indicators
 */

// =============================================================================
// CONFIGURATION
// =============================================================================

const CONFIG = {
    WS_URL: `ws://${window.location.host}/ws/bridge`,
    API_URL: `${window.location.origin}/api`,
    RECONNECT_DELAY: 3000,
    MAX_RECONNECT_ATTEMPTS: 10
};

// =============================================================================
// STATE MANAGEMENT
// =============================================================================

const state = {
    ws: null,
    connected: false,
    reconnectAttempts: 0,
    worldState: {
        placedObjects: [],
        designHistory: [],
        currentStyle: null
    },
    logCount: 0
};

// DOM References
const elements = {
    loadingOverlay: document.getElementById('loading-overlay'),
    wsStatusDot: document.getElementById('ws-status-dot'),
    wsStatusText: document.getElementById('ws-status-text'),
    objectCount: document.getElementById('object-count'),
    logContent: document.getElementById('log-content'),
    logCountEl: document.getElementById('log-count'),
    designPrompt: document.getElementById('design-prompt'),
    orchestrateBtn: document.getElementById('orchestrate-btn'),
    virtualSceneRoot: document.getElementById('virtual-scene-root')
};

// =============================================================================
// LOGGING SYSTEM
// =============================================================================

function log(message, level = 'info') {
    const time = new Date().toLocaleTimeString('en-US', {
        hour12: false,
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
    });

    const entry = document.createElement('div');
    entry.className = `log-entry ${level}`;
    entry.innerHTML = `
        <span class="log-time">${time}</span>
        <span class="log-msg">${message}</span>
    `;

    elements.logContent.appendChild(entry);
    elements.logContent.scrollTop = elements.logContent.scrollHeight;

    state.logCount++;
    elements.logCountEl.textContent = state.logCount;

    // Also log to console for debugging
    console.log(`[${level.toUpperCase()}] ${message}`);
}

// =============================================================================
// WEBSOCKET CONNECTION
// =============================================================================

function connectWebSocket() {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        return;
    }

    log('Connecting to Orchestrator...', 'info');

    try {
        state.ws = new WebSocket(CONFIG.WS_URL);

        state.ws.onopen = handleWsOpen;
        state.ws.onmessage = handleWsMessage;
        state.ws.onclose = handleWsClose;
        state.ws.onerror = handleWsError;

    } catch (error) {
        log(`Connection failed: ${error.message}`, 'error');
        scheduleReconnect();
    }
}

function handleWsOpen() {
    state.connected = true;
    state.reconnectAttempts = 0;

    elements.wsStatusDot.classList.add('connected');
    elements.wsStatusText.textContent = 'Connected';
    elements.loadingOverlay.classList.add('hidden');

    log('✅ Connected to Spatial Weaver Orchestrator', 'success');

    // Send ready signal
    sendWsMessage({ type: 'ready', data: { timestamp: Date.now() } });
}

function handleWsMessage(event) {
    try {
        const instruction = JSON.parse(event.data);
        processInstruction(instruction);
    } catch (error) {
        log(`Failed to parse message: ${error.message}`, 'error');
    }
}

function handleWsClose(event) {
    state.connected = false;
    elements.wsStatusDot.classList.remove('connected');
    elements.wsStatusText.textContent = 'Disconnected';

    if (event.wasClean) {
        log(`Connection closed cleanly`, 'info');
    } else {
        log(`Connection lost unexpectedly`, 'warning');
        scheduleReconnect();
    }
}

function handleWsError(error) {
    log(`WebSocket error`, 'error');
    console.error('WebSocket error:', error);
}

function scheduleReconnect() {
    if (state.reconnectAttempts >= CONFIG.MAX_RECONNECT_ATTEMPTS) {
        log(`Max reconnection attempts reached`, 'error');
        return;
    }

    state.reconnectAttempts++;
    log(`Reconnecting in ${CONFIG.RECONNECT_DELAY / 1000}s... (${state.reconnectAttempts}/${CONFIG.MAX_RECONNECT_ATTEMPTS})`, 'info');

    setTimeout(connectWebSocket, CONFIG.RECONNECT_DELAY);
}

function sendWsMessage(message) {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.send(JSON.stringify(message));
    }
}

// =============================================================================
// INSTRUCTION PROCESSOR
// =============================================================================

function processInstruction(instruction) {
    const { action, data, timestamp } = instruction;

    switch (action) {
        case 'connected':
            log(`${data.message} (v${data.version})`, 'success');
            break;

        case 'place_object':
            log(`🎯 Placing: ${data.model || 'object'}`, 'action');
            executePlacement(data);
            break;

        case 'remove_object':
            log(`🗑️ Removing: ${data.object_id}`, 'action');
            removeObject(data.object_id);
            break;

        case 'log':
            log(data.message, data.level || 'info');
            break;

        case 'design_complete':
            log(`✨ Design complete! ${data.total_objects} objects placed.`, 'success');
            if (data.final_response) {
                log(`AI: ${data.final_response.substring(0, 100)}...`, 'info');
            }
            break;

        case 'anchor_received':
            // Confirmation that anchor data was received
            break;

        case 'anchor_data':
            // Received anchor data from server (for sync)
            log(`Received spatial anchors`, 'info');
            break;

        default:
            log(`Unknown action: ${action}`, 'warning');
    }
}

// =============================================================================
// AR PLACEMENT EXECUTION
// =============================================================================

/**
 * Execute a place_virtual_object instruction from the AI.
 * 
 * This translates the AI's semantic instructions into actual A-Frame entities.
 * The AI provides:
 * - anchor_id: Reference point (floor_01, wall_north, etc.)
 * - model: Type of object (display_stand, spotlight, etc.)
 * - world_position: [x, y, z] offset from anchor center
 * - texture_prompt: Description for texture
 * - texture_data: AI-generated texture image (base64) from Nano Banana Pro
 */
function executePlacement(placementData) {
    const {
        object_id,
        anchor_id,
        model,
        world_position,
        texture_prompt,
        texture_data,      // NEW: AI-generated texture (base64)
        texture_status,    // NEW: Status of texture generation
        texture_valid
    } = placementData;

    // Find the anchor entity in the scene
    const anchorEl = document.getElementById(anchor_id);
    if (!anchorEl) {
        log(`⚠️ Anchor "${anchor_id}" not found in scene`, 'warning');
        // Fall back to placing at world origin
    }

    // Create the virtual object entity
    const objectEl = document.createElement('a-entity');
    objectEl.id = object_id || `object_${Date.now()}`;

    // Set position from the placement data
    const [x, y, z] = world_position || [0, 0, 0];
    objectEl.setAttribute('position', `${x} ${y} ${z}`);

    // Log texture status
    if (texture_data) {
        log(`🎨 Applying AI-generated texture (${texture_status})`, 'info');
    } else if (texture_status && texture_status !== 'skipped') {
        log(`⚠️ Texture: ${texture_status}`, 'warning');
    }

    // Create visual representation based on model type WITH texture
    createModelVisual(objectEl, model, texture_prompt, texture_data);

    // Add to scene
    elements.virtualSceneRoot.appendChild(objectEl);

    // Track in state
    state.worldState.placedObjects.push({
        id: objectEl.id,
        model: model,
        position: [x, y, z],
        anchor: anchor_id,
        hasTexture: !!texture_data
    });

    // Update counter
    elements.objectCount.textContent = state.worldState.placedObjects.length;

    // Log success
    const textureNote = texture_data ? ' with AI texture' : '';
    log(`✓ Placed ${model}${textureNote} at [${x.toFixed(2)}, ${y.toFixed(2)}, ${z.toFixed(2)}]`, 'success');

    // Send confirmation to backend
    sendWsMessage({
        type: 'placement_confirmed',
        data: { object_id: objectEl.id, model, position: [x, y, z], hasTexture: !!texture_data }
    });
}

/**
 * Create visual representation for different model types.
 * 
 * NEW: Now supports AI-generated textures from Nano Banana Pro!
 * If texture_data is provided (base64 image), it will be applied as a material.
 * Otherwise, falls back to solid colors extracted from the texture prompt.
 * 
 * @param {HTMLElement} entity - The A-Frame entity to add visuals to
 * @param {string} modelType - Type of model (display_stand, spotlight, etc.)
 * @param {string} texturePrompt - Text description of the texture
 * @param {string|null} textureData - Base64 encoded texture image from Nano Banana
 */
function createModelVisual(entity, modelType, texturePrompt, textureData = null) {
    // Generate material string based on whether we have a real texture
    let materialAttr;
    let materialAttrMetallic;

    if (textureData && textureData.startsWith('data:image')) {
        // We have an AI-generated texture! Create a dynamic asset for it.
        const textureId = `texture_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;

        // Add texture to A-Frame assets
        const assets = document.querySelector('a-assets');
        if (assets) {
            const img = document.createElement('img');
            img.id = textureId;
            img.src = textureData;
            img.crossOrigin = 'anonymous';
            assets.appendChild(img);

            console.log(`🎨 Created texture asset: ${textureId}`);
        }

        // Material with texture (repeat for tiling, adjust for different surfaces)
        materialAttr = `src: #${textureId}; repeat: 2 2; roughness: 0.6; metalness: 0.1`;
        materialAttrMetallic = `src: #${textureId}; repeat: 1 1; roughness: 0.3; metalness: 0.7`;
    } else {
        // Fallback to solid color from prompt
        const color = getColorFromPrompt(texturePrompt);
        materialAttr = `color: ${color}; roughness: 0.6`;
        materialAttrMetallic = `color: ${color}; roughness: 0.3; metalness: 0.7`;
    }

    switch (modelType) {
        case 'display_stand':
            // Pedestal/display stand - a cylinder with a top platform
            entity.innerHTML = `
                <a-cylinder 
                    height="0.8" 
                    radius="0.25" 
                    material="${materialAttr}"
                    shadow="cast: true">
                </a-cylinder>
                <a-cylinder 
                    position="0 0.45 0"
                    height="0.1" 
                    radius="0.35" 
                    material="${materialAttrMetallic}"
                    shadow="cast: true">
                </a-cylinder>
            `;
            break;

        case 'spotlight':
            // Spotlight fixture - doesn't use texture
            entity.innerHTML = `
                <a-cone 
                    height="0.3" 
                    radius-bottom="0.15" 
                    radius-top="0.05"
                    rotation="180 0 0"
                    color="#333333">
                </a-cone>
                <a-light 
                    type="spot" 
                    color="#fff5e0"
                    intensity="2" 
                    angle="45" 
                    penumbra="0.5"
                    target="#floor_01">
                </a-light>
            `;
            break;

        case 'wall_shelf':
            // Wall-mounted display shelf
            entity.innerHTML = `
                <a-box 
                    width="1.2" 
                    height="0.05" 
                    depth="0.3" 
                    material="${materialAttr}"
                    shadow="cast: true">
                </a-box>
                <a-box 
                    position="-0.55 0.03 -0.1"
                    width="0.1" 
                    height="0.02" 
                    depth="0.1" 
                    color="#888888">
                </a-box>
                <a-box 
                    position="0.55 0.03 -0.1"
                    width="0.1" 
                    height="0.02" 
                    depth="0.1" 
                    color="#888888">
                </a-box>
            `;
            break;

        case 'floor_lamp':
            // Standing floor lamp - uses color for pole, not texture
            entity.innerHTML = `
                <a-cylinder 
                    height="1.5" 
                    radius="0.03" 
                    color="#333333">
                </a-cylinder>
                <a-sphere 
                    position="0 0.8 0"
                    radius="0.2" 
                    color="#fffaf0"
                    opacity="0.9">
                </a-sphere>
                <a-light 
                    type="point" 
                    position="0 0.8 0"
                    color="#fff5e0"
                    intensity="1" 
                    distance="5">
                </a-light>
            `;
            break;

        case 'product_table':
            // Central product display table
            entity.innerHTML = `
                <a-box 
                    width="1.5" 
                    height="0.8" 
                    depth="0.8" 
                    material="${materialAttr}"
                    shadow="cast: true">
                </a-box>
                <a-box 
                    position="0 0.41 0"
                    width="1.6" 
                    height="0.02" 
                    depth="0.9" 
                    material="${materialAttrMetallic}">
                </a-box>
            `;
            break;

        default:
            // Generic placeholder box with texture
            entity.innerHTML = `
                <a-box 
                    width="0.5" 
                    height="0.5" 
                    depth="0.5" 
                    material="${materialAttr}"
                    shadow="cast: true">
                </a-box>
            `;
    }

    // Add animation for visual feedback
    entity.setAttribute('animation', {
        property: 'scale',
        from: '0 0 0',
        to: '1 1 1',
        dur: 500,
        easing: 'easeOutElastic'
    });
}

/**
 * Extract color from texture prompt for visual representation.
 */
function getColorFromPrompt(prompt) {
    if (!prompt) return '#6366f1'; // Default purple

    const promptLower = prompt.toLowerCase();

    // Color mapping from common texture descriptions
    const colorMap = {
        'gold': '#d4af37',
        'brushed gold': '#c9a227',
        'warm gold': '#e6c200',
        'silver': '#c0c0c0',
        'chrome': '#dcdcdc',
        'black': '#1a1a1a',
        'matte black': '#2d2d2d',
        'white': '#f5f5f5',
        'wood': '#8b5a2b',
        'oak': '#c19a6b',
        'walnut': '#5d432c',
        'marble': '#f0ebe3',
        'rose gold': '#b76e79',
        'copper': '#b87333',
        'bronze': '#cd7f32',
        'platinum': '#e5e4e2',
        'premium': '#6366f1',
        'luxury': '#8b5cf6'
    };

    for (const [keyword, color] of Object.entries(colorMap)) {
        if (promptLower.includes(keyword)) {
            return color;
        }
    }

    return '#6366f1'; // Default to primary purple
}

/**
 * Remove an object from the scene.
 */
function removeObject(objectId) {
    const el = document.getElementById(objectId);
    if (el) {
        el.parentNode.removeChild(el);
        state.worldState.placedObjects = state.worldState.placedObjects.filter(
            obj => obj.id !== objectId
        );
        elements.objectCount.textContent = state.worldState.placedObjects.length;
        log(`Removed ${objectId}`, 'info');
    }
}

// =============================================================================
// USER INTERACTION
// =============================================================================

/**
 * Send design prompt to the orchestrator via REST API.
 * The orchestrator will stream placement instructions via WebSocket.
 */
async function sendDesignPrompt() {
    const prompt = elements.designPrompt.value.trim();
    if (!prompt) {
        log('Please enter a design prompt', 'warning');
        return;
    }

    // Disable button during processing
    elements.orchestrateBtn.disabled = true;
    elements.orchestrateBtn.textContent = '⏳ Designing...';

    log(`📝 User: "${prompt}"`, 'action');

    try {
        const response = await fetch(`${CONFIG.API_URL}/agent`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                user_prompt: prompt,
                max_iterations: 10,
                stream_to_websocket: true
            })
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Orchestration failed');
        }

        const result = await response.json();

        log(`✅ Agent completed in ${result.total_iterations} iterations`, 'success');

        // Update world state
        if (result.final_state) {
            state.worldState = result.final_state;
        }

    } catch (error) {
        log(`❌ Error: ${error.message}`, 'error');
    } finally {
        // Re-enable button
        elements.orchestrateBtn.disabled = false;
        elements.orchestrateBtn.textContent = '✨ Design';
        elements.designPrompt.value = '';
    }
}

// Allow Enter key to submit
elements.designPrompt.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        sendDesignPrompt();
    }
});

// =============================================================================
// ANCHOR DATA COLLECTION
// =============================================================================

/**
 * Collect spatial anchor data from the A-Frame scene.
 * This would be enhanced with real AR.js plane detection in production.
 */
function collectAnchorData() {
    const anchors = {
        floor: [],
        wall: [],
        object: []
    };

    // Get floor anchors
    const floorEl = document.getElementById('floor_01');
    if (floorEl) {
        const pos = floorEl.getAttribute('position');
        anchors.floor.push({
            id: 'floor_01',
            type: 'floor',
            center: [pos.x, pos.y, pos.z],
            dimensions: [10, 0, 10],
            normal: [0, 1, 0]
        });
    }

    // Get wall anchors
    const wallEl = document.getElementById('wall_north');
    if (wallEl) {
        const pos = wallEl.getAttribute('position');
        anchors.wall.push({
            id: 'wall_north',
            type: 'wall',
            center: [pos.x, pos.y, pos.z],
            dimensions: [10, 3, 0],
            normal: [0, 0, 1]
        });
    }

    return anchors;
}

/**
 * Send current anchor data to backend.
 */
function syncAnchors() {
    const anchors = collectAnchorData();
    sendWsMessage({
        type: 'anchor_data',
        data: anchors
    });
}

// =============================================================================
// INITIALIZATION
// =============================================================================

function init() {
    log('Spatial Weaver AR Bridge initializing...', 'info');

    // Connect to WebSocket
    connectWebSocket();

    // Sync anchors periodically (every 10 seconds)
    setInterval(syncAnchors, 10000);

    // Initial anchor sync after scene loads
    setTimeout(syncAnchors, 2000);
}

// Start when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}

// Expose for global access (debugging)
window.SpatialWeaver = {
    state,
    log,
    sendDesignPrompt,
    connectWebSocket,
    collectAnchorData
};
