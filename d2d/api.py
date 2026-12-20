"""Local demonstration API. Only the bundled synthetic tables are exposed."""

from fastapi import FastAPI, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .engine import DEMO, ROOT, Checker

app = FastAPI(title="D2D synthetic demo", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
checker = Checker.demo()


class RequestBody(BaseModel):
    text: str = Field(max_length=5000)
    max_edits: int = Field(default=3, ge=0, le=3)


@app.middleware("http")
async def local_only(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    return response


@app.get("/api/example")
def example():
    return {"text": (DEMO / "note.txt").read_text(encoding="utf-8").strip()}


@app.post("/api/check")
def check(body: RequestBody):
    return {
        "dataset": "bundled synthetic demo",
        **checker.check(body.text, max_edits=body.max_edits),
    }


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
