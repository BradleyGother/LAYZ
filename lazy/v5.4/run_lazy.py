"""Run LAZY with a controllable Uvicorn server for graceful UI shutdown."""
import uvicorn
import app as lazy_app

server = uvicorn.Server(
    uvicorn.Config(
        lazy_app.app,
        host="127.0.0.1",
        port=8765,
        log_level="info",
        timeout_graceful_shutdown=3,
    )
)
lazy_app.register_server(server)
server.run()
