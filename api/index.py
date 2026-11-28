import os
import sys
import shutil
from pathlib import Path

# Add project root to sys.path so 'backend.app' can be imported cleanly
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# On Vercel and AWS Lambda, the filesystem is read-only except /tmp
# Configure SQLite to run from /tmp if in serverless environment
IS_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))

if IS_SERVERLESS:
    tmp_db = Path("/tmp/vayunet_local.db")
    src_db = ROOT_DIR / "vayunet_local.db"
    
    # If /tmp/vayunet_local.db does not exist, copy initial database if present
    if not tmp_db.exists() and src_db.exists():
        try:
            shutil.copy2(src_db, tmp_db)
        except Exception as e:
            print(f"[Warning] Could not copy SQLite database to /tmp: {e}")
            
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:////tmp/vayunet_local.db"
    os.environ["SYNC_DATABASE_URL"] = "sqlite:////tmp/vayunet_local.db"

from backend.app.main import app
from backend.app.api.v1.router import api_router

# Ensure routes are accessible with or without /api prefix
# In Vercel rewrites, request paths might arrive as /api/v1/... or /v1/...
try:
    # Mount api_router at /v1 as well for proxy compatibility
    app.include_router(api_router, prefix="/v1")
except Exception:
    pass

# Export app for Vercel Serverless Function
handler = app
