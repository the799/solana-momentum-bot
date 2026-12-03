"""FastAPI dashboard endpoints for the trading bot."""
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.responses import JSONResponse
import json
import logging

from database.models import TokenInfo, Trade
from database import sqlite_db
from config.settings import settings

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Solana Momentum Bot Dashboard",
    description="Real-time trading bot monitoring and control",
    version="0.1.0",
)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Solana Momentum Bot API",
        "version": "0.1.0",
        "status": "running",
        "mode": "paper_trading" if settings.PAPER_TRADING else "live_trading",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "solana-momentum-bot",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/api/status")
async def get_status():
    """Get detailed bot status."""
    balance = sqlite_db.get_balance()
    positions = sqlite_db.get_open_positions()
    stats = sqlite_db.get_stats()
    trades = sqlite_db.get_trades(20)

    return {
        "mode": "paper_trading" if settings.PAPER_TRADING else "live_trading",
        "enabled": settings.LIVE_TRADING_ENABLED and not settings.PAPER_TRADING,
        "balance": balance.to_dict(),
        "positions": [p.to_dict() for p in positions],
        "stats": stats.to_dict(),
        "recent_trades": [t.to_dict() for t in trades],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/balance")
async def get_balance():
    """Get account balance."""
    balance = sqlite_db.get_balance()
    return balance.to_dict()


@app.get("/api/positions")
async def get_positions():
    """Get open positions."""
    positions = sqlite_db.get_open_positions()
    return [p.to_dict() for p in positions]


@app.get("/api/trades")
async def get_trades(limit: int = 50):
    """Get trade history."""
    trades = sqlite_db.get_trades(limit)
    return [t.to_dict() for t in trades]


@app.get("/api/stats")
async def get_stats():
    """Get trading statistics."""
    stats = sqlite_db.get_stats()
    return stats.to_dict()


@app.get("/api/tokens")
async def get_tokens():
    """Get current token data."""
    tokens = sqlite_db.get_all_tokens()
    return [t.to_dict() for t in tokens]


@app.get("/api/scanner")
async def get_scanner_results():
    """Get current scanner results (mock data for demo)."""
    from data.market_scanner import MockDataGenerator

    generator = MockDataGenerator()
    tokens = [generator.generate_token(f"TOKEN{i}") for i in range(5)]

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tokens": [t.to_dict() for t in tokens],
    }


@app.get("/api/signals")
async def get_signals(limit: int = 50):
    """Get recent trading signals."""
    signals = sqlite_db.get_recent_signals(limit)
    return [s.to_dict() for s in signals]


@app.get("/api/settings")
async def get_settings():
    """Get current configuration."""
    return {
        "PAPER_TRADING": settings.PAPER_TRADING,
        "LIVE_TRADING_ENABLED": settings.LIVE_TRADING_ENABLED,
        "RISK_PER_TRADE": settings.RISK_PER_TRADE,
        "STOP_LOSS_PCT": settings.STOP_LOSS_PCT,
        "TAKE_PROFIT_PCT": settings.TAKE_PROFIT_PCT,
        "TRAILING_STOP_PCT": settings.TRAILING_STOP_PCT,
        "MAX_OPEN_POSITIONS": settings.MAX_OPEN_POSITIONS,
        "MAX_DAILY_TRADES": settings.MAX_DAILY_TRADES,
        "MAX_DAILY_LOSS_PCT": settings.MAX_DAILY_LOSS_PCT,
        "EMA_FAST_PERIOD": settings.EMA_FAST_PERIOD,
        "EMA_SLOW_PERIOD": settings.EMA_SLOW_PERIOD,
        "RSI_PERIOD": settings.RSI_PERIOD,
        "TOKEN_AGE_MIN_HOURS": settings.TOKEN_AGE_MIN_HOURS,
    }


class DashboardWebSocket:
    """WebSocket manager for real-time updates."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict[str, Any]):
        data = json.dumps(message, default=str)
        for connection in self.active_connections[:]:
            try:
                await connection.send_text(data)
            except:
                self.disconnect(connection)


ws_manager = DashboardWebSocket()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


# Background task for periodic updates
async def periodic_update():
    """Periodically broadcast updates."""
    while True:
        await asyncio.sleep(5)
        balance = sqlite_db.get_balance()
        positions = sqlite_db.get_open_positions()

        await ws_manager.broadcast({
            "type": "update",
            "balance": balance.to_dict(),
            "positions": len(positions),
            "timestamp": datetime.now(timezone.utc).isoformat()
        })


import asyncio