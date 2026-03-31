"""
ChainFlow — Entry point.
Run: python main.py  OR  uvicorn main:app --reload
"""
import sys
import uvicorn
from backend.app import app
from config import settings

if __name__ == "__main__":
    print(f"""
╔══════════════════════════════════════════════════════════╗
║         CHAINFLOW — Supply Chain Smart Contracts         ║
║         AI-Assisted · Bitcoin · Lightning Network        ║
╠══════════════════════════════════════════════════════════╣
║  Dashboard : http://localhost:{settings.PORT}                   ║
║  API Docs  : http://localhost:{settings.PORT}/docs               ║
║  Network   : {settings.BITCOIN_NETWORK:<12}  Demo Mode: {str(settings.DEMO_MODE):<5}      ║
╚══════════════════════════════════════════════════════════╝
""")
    uvicorn.run(
        "backend.app:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info",
    )
