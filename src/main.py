import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.presentation.api.router import api_router
from src.presentation.websockets.audio_stream import router as websockets_router
from src.presentation.dependencies import get_container
from src.infrastructure.logger import get_logger

logger = get_logger("Main")

# Initialize FastAPI App
app = FastAPI(
    title="Enterprise AI Meeting Copilot API",
    description="Backend service providing speech-to-text, real-time RAG suggestions, and CRM tool orchestration.",
    version="1.0.0"
)

# Configure CORS for Local Frontend Client (Tauri/Electron development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, restrict to tauri://localhost or specific domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(api_router)
app.include_router(websockets_router)

@app.on_event("startup")
async def startup_event():
    logger.info("Starting Enterprise AI Meeting Copilot service...")
    try:
        # Pre-initialize dependencies (loads configuration, checks DBs, boots models)
        container = get_container()
        logger.info(f"Loaded {len(container.personas)} personas successfully.")
        logger.info("All dependencies successfully instantiated. Ready to accept traffic.")
    except Exception as e:
        logger.error(f"Critical error during startup lifecycle: {e}", exc_info=True)

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down Enterprise AI Meeting Copilot service...")

@app.get("/")
def read_root():
    container = get_container()
    return {
        "app_name": "Enterprise AI Meeting Copilot",
        "status": "healthy",
        "active_personas": list(container.personas.keys()),
        "kong_gateway_target": container.config_loader.get_kong_config()["gateway_url"]
    }
