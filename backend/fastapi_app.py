from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402, F401
from app.core.logger import logger  # noqa: E402


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting TalentIQ Backend Server...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
