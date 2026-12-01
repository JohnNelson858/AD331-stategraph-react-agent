"""Web API for authenticated, checkpointed agent conversations."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from src.checkpoint import open_checkpointer
from src.graph import build_graph
from src.demo_model import RehearsalModel, RepeatingMetricsModel
from src.model import create_model
from src.service import AgentService, WorkflowConflict
from src.state import initial_state
from src.tools import TOOLS
from src.web_security import SESSION_MAX_AGE, WebSecurity


STATIC_DIR = Path(__file__).resolve().parent / "static"
COOKIE_NAME = "agent_session"


class ApiInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginInput(ApiInput):
    access_code: str = Field(min_length=1, max_length=512)


class PromptInput(ApiInput):
    prompt: str = Field(min_length=1, max_length=4000)
    fault_injection: bool = Field(default=False, strict=True)


class ApprovalInput(ApiInput):
    ticket_id: str = Field(min_length=1, max_length=128)
    decision: Literal["APPROVED", "REJECTED"]


def create_app(model=None, database_path=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application):
        application.state.security = WebSecurity()

        mode = "test" if model is not None else os.getenv("APP_MODE", "live").strip().lower()
        if mode not in {"test", "live", "demo"}:
            raise ValueError("APP_MODE must be live or demo.")
        application.state.mode = mode

        async with open_checkpointer(database_path) as saver:
            selected_model = model
            if model is None:
                selected_model = RehearsalModel() if mode == "demo" else create_model()

            application.state.service = AgentService(
                build_graph(selected_model, saver),
                probe_graph=build_graph(RepeatingMetricsModel(), saver),
            )

            yield

    application = FastAPI(
        title="StateGraph Operations Assistant",
        lifespan=lifespan,
    )

    def require_thread(request: Request) -> str:
        token = request.cookies.get(COOKIE_NAME, "")
        thread_id = application.state.security.read_session(token)

        if thread_id is None:
            raise HTTPException(
                status_code=401,
                detail="Enter your access code to continue.",
            )

        return thread_id

    def set_session(response: Response, thread_id: str):
        secure = os.getenv("COOKIE_SECURE", "false").lower() == "true"

        response.set_cookie(
            key=COOKIE_NAME,
            value=application.state.security.issue_session(thread_id),
            max_age=SESSION_MAX_AGE,
            httponly=True,
            secure=secure,
            samesite="strict",
            path="/",
        )

    async def state_payload(thread_id: str):
        snapshot = await application.state.service.snapshot(thread_id)
        values = {**initial_state(), **snapshot.values}

        values["messages"] = [
            message.model_dump(mode="json")
            for message in values["messages"]
        ]

        return {
            "thread_id": thread_id,
            "next_nodes": list(snapshot.next),
            "state": values,
            "busy": application.state.service.is_busy(thread_id),
            "execution_mode": application.state.mode,
        }

    @application.middleware("http")
    async def response_headers(request, call_next):
        # Browser writes must come from this host; do not enable wildcard CORS.
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            if urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse(status_code=403, content={"detail": "Cross-origin requests are not allowed."})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        return response

    @application.exception_handler(WorkflowConflict)
    async def workflow_conflict(request, exc):
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc)},
        )

    @application.exception_handler(ValueError)
    async def invalid_operation(request, exc):
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc)},
        )

    @application.get("/api/health")
    async def health():
        return {
            "status": "ok",
            "graph_engine": "LangGraph",
            "checkpointer": "SQLite",
            "max_iterations": 6,
            "execution_mode": application.state.mode,
        }

    @application.post("/api/login")
    async def login(
        payload: LoginInput,
        request: Request,
        response: Response,
    ):
        security = application.state.security

        if not security.valid_access_code(payload.access_code):
            raise HTTPException(
                status_code=401,
                detail="Access code was not accepted.",
            )

        existing = security.read_session(
            request.cookies.get(COOKIE_NAME, "")
        )

        thread_id = (
            existing
            if existing is not None
            else application.state.service.new_thread_id()
        )

        set_session(response, thread_id)

        return {"authenticated": True, "thread_id": thread_id}

    @application.post("/api/logout")
    async def logout(response: Response):
        response.delete_cookie(
            COOKIE_NAME,
            path="/",
            httponly=True,
            samesite="strict",
        )
        return {"authenticated": False}

    @application.post("/api/conversations/new")
    async def new_conversation(request: Request, response: Response):
        require_thread(request)

        thread_id = application.state.service.new_thread_id()
        set_session(response, thread_id)

        return {"thread_id": thread_id}

    @application.get("/api/state")
    async def get_state(request: Request):
        return await state_payload(require_thread(request))

    @application.get("/api/tools")
    async def get_tools(request: Request):
        require_thread(request)

        return {
            "tools": [
                {
                    "name": item.name,
                    "description": item.description,
                    "is_sensitive": item.metadata["is_sensitive"],
                    "schema": item.args_schema.model_json_schema(),
                }
                for item in TOOLS
            ]
        }

    @application.get("/api/graph")
    async def get_graph(request: Request):
        require_thread(request)

        diagram = application.state.service.graph.get_graph()

        return {
            "nodes": list(diagram.nodes),
            "mermaid": diagram.draw_mermaid(),
        }

    @application.post("/api/run")
    async def run_workflow(payload: PromptInput, request: Request):
        thread_id = require_thread(request)

        await application.state.service.run_turn(
            thread_id,
            payload.prompt,
            fault_injection=payload.fault_injection,
        )

        return await state_payload(thread_id)

    @application.post("/api/approval")
    async def decide_approval(payload: ApprovalInput, request: Request):
        thread_id = require_thread(request)

        await application.state.service.resume(
            thread_id,
            payload.ticket_id,
            payload.decision,
        )

        return await state_payload(thread_id)

    @application.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html")

    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static",
    )

    return application


app = create_app()
