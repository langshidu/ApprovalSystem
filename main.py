import asyncio
from contextlib import asynccontextmanager, suppress
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from backend import accounts, flow, stages
from backend.store import initialize, ROOT
from backend.reminders import worker
from custom import workflow


@asynccontextmanager
async def lifespan(app):
    initialize()
    reminders = asyncio.create_task(worker())
    try:
        yield
    finally:
        reminders.cancel()
        with suppress(asyncio.CancelledError):
            await reminders


app = FastAPI(title="企业审批系统", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(accounts.router)
app.include_router(flow.router)
app.include_router(stages.router)
app.include_router(workflow.router)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method != "GET":
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "来源不匹配"}, 403)
        if int(request.headers.get("content-length", "0")) > 11 * 1024 * 1024:
            return JSONResponse({"detail": "上传文件过大"}, 413)
        if request.headers.get(
            "content-length", "0"
        ) != "0" and not request.headers.get("content-type", "").startswith(
            ("application/json", "multipart/form-data")
        ):
            return JSONResponse({"detail": "请求格式错误"}, 415)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


async def invalid(request, exc):
    return JSONResponse({"detail": "请检查表单字段是否完整，类型是否正确"}, 422)


for exc in [KeyError, ValueError, TypeError, AttributeError, OverflowError]:
    app.add_exception_handler(exc, invalid)


@app.get("/custom.js")
def custom_ui():
    return FileResponse(ROOT / "custom/ui.js", media_type="text/javascript")


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
