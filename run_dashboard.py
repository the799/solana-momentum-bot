#!/usr/bin/env python3
"""Run the Solana Momentum Bot Dashboard HTTP server."""

import asyncio
import sys
import os
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import uvicorn

# Import dashboard API components
from dashboard.api import app as dashboard_app, ws_manager

# Import main bot for status checking
from main import settings

app = FastAPI(title="Solana Momentum Bot Dashboard API")

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Copy dashboard API routes directly
for route in dashboard_app.routes:
    if hasattr(route, "path") and hasattr(route, "methods"):
        # Simple route registration - copy each route
        app.routes.append(route)

# Serve dashboard HTML
@app.get("/")
async def get_dashboard():
    """Serve the dashboard HTML file."""
    dashboard_path = Path(__file__).parent / "dashboard.html"
    if dashboard_path.exists():
        return FileResponse(str(dashboard_path))
    return {"message": "Dashboard HTML not found. Run 'python create_dashboard.py' first."}

@app.get("/health")
async def health():
    """Health check."""
    return {"status": "healthy", "service": "dashboard"}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"\n{'='*60}")
    print("Solana Momentum Bot Dashboard")
    print(f"{'='*60}")
    print(f"Dashboard URL: http://localhost:{port}")
    print(f"Bot API: http://localhost:{port}/api/status")
    print(f"Trade history: http://localhost:{port}/api/trades")
    print(f"Real-time WS: ws://localhost:{port}/ws")
    print(f"{'='*60}\n")

    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")