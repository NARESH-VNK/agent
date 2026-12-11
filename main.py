"""Application entry point."""

import uvicorn
from fastapi import FastAPI

from src.config import HOST, PORT
from src.routers import router

app = FastAPI(title="Agent API", version="0.1.0")
app.include_router(router)


if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT, reload=True)
