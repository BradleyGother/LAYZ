"""Start the isolated LAZY 6.0 development server."""
import uvicorn
uvicorn.run("app:app",host="127.0.0.1",port=8766,log_level="info")
