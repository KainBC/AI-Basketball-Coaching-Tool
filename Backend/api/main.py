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
    # Starlette's ServerErrorMiddleware handles Exception OUTSIDE CORSMiddleware,
    # so an unhandled 500 would otherwise carry no CORS headers and surface in the
    # browser as a misleading "No 'Access-Control-Allow-Origin'" error, hiding the
    # real failure. Echo the request Origin here (matching the permissive CORS
    # policy) so the genuine 500 reaches the client instead of a fake CORS error.
    headers: dict[str, str] = {}
    origin = request.headers.get("origin")
    if origin:
        headers = {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "code": "INTERNAL_ERROR"},
        headers=headers,
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
