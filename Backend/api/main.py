from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from Backend.api.routers import team, games, clips, comments

app = FastAPI(title="Basketball Drawer API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to frontend domain in prod via env var
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(team.router)
app.include_router(games.router)
app.include_router(clips.router)
app.include_router(comments.router)


@app.exception_handler(Exception)
async def generic_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "code": "INTERNAL_ERROR"},
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
