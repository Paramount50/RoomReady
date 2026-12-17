"""RoomReady's minimal FastAPI application."""

from fastapi import FastAPI

app = FastAPI(title="RoomReady", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Simple process health check; database connectivity is verified at setup time."""
    return {"status": "ok"}
