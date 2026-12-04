"""FastAPI application: local API, SSE event stream, and static workbench."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import mimetypes
import os
import threading
import uuid
import webbrowser
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import httpx
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, picker
from .actions import (
    ActionError,
    ActionRuntime,
    ActionStore,
    list_tool_infos,
)
from .agent import AgentError, AgentRuntime, AgentStore
from .artifacts import ArtifactError, ArtifactStore
from .audit import AuditLog
from .config import SESSION_COOKIE, Settings
from .credentials import (
    CredentialBackend,
    CredentialError,
    CredentialNotFoundError,
    CredentialStore,
    CredentialUnavailableError,
    CredentialValidationError,
    KeyringBackend,
)
from .delegation import (
    DelegationError,
    DelegationRuntime,
    DelegationStore,
)
from .events import EventLog, EventLogError
from .gitea import (
    GiteaError,
    GiteaRepoDetail,
    GiteaRepoList,
    GiteaService,
    GiteaStatus,
)
from .gitea_workspace import (
    GitBranchCreateInput,
    GitBranchCreateResult,
    GitCommitInput,
    GitCommitResult,
    GitPullRequestInput,
    GitPullRequestResult,
    GitPushInput,
    GitPushResult,
    GitRunner,
    GitWorkspaceCloneInput,
    GitWorkspaceCloneResult,
    GitWorkspaceDiff,
    GitWorkspaceList,
    GitWorkspaceOperation,
    GitWorkspaceService,
    GitWorkspaceStatus,
    GitWriteContext,
)
from .ledger import UsageLedgerService
from .llm import ModelAdapter, ModelAdapterError, ModelEgressDeniedError, ModelGateway
from .memory import (
    MemoryIndex,
    MemoryIndexError,
    MemoryUnavailableError,
    build_resume_summary,
)
from .models import (
    ActionApproval,
    ActionCancel,
    ActionCreate,
    ActionView,
    AgentCancel,
    AgentGrantRevoke,
    AgentLoopCreate,
    AgentLoopView,
    Artifact,
    ArtifactIn,
    Checkpoint,
    CheckpointCreate,
    Credential,
    CredentialSave,
    DelegationCreate,
    DelegationView,
    DirectoryPickResult,
    EgressCheck,
    EgressDecisionView,
    Event,
    EventIn,
    MemorySearchResult,
    MemoryStatus,
    MemoryTimeline,
    ModelChatRequest,
    ModelProbeRequest,
    ModelProbeResult,
    PolicyDraft,
    PolicyIssueView,
    PolicyPreviewResult,
    PolicyProjectView,
    PolicySaveResult,
    PolicySummary,
    PolicyUpdateRequest,
    Project,
    ProjectCreate,
    ResumeRequest,
    ResumeSummary,
    Run,
    RunCreate,
    RunStatusUpdate,
    ToolInfo,
    UsageLedger,
    Workspace,
    WorkspaceCreate,
    WorkspaceDirectoryListing,
    WorkspaceFileContent,
    WorkspaceFileRequest,
    WorkspaceProbe,
)
from .policy import CloudEgressGate, DataClass, PolicyDocument
from .policy_edit import PolicyEditError, PolicyEditor
from .projects import ProjectRegistry, ProjectRegistryError
from .recovery import (
    RecoveryError,
    checkpoint_from_event,
    read_checkpoints,
    recover_interrupted_runs,
)
from .store import RunStore
from .workspaces import (
    SshTransport,
    WorkspaceError,
    WorkspaceProbeService,
    WorkspaceRegistry,
    WorkspaceService,
)

# Windows resolves some extensions through the registry and may report
# text/plain for .js. ES modules are rejected unless the MIME type is a
# JavaScript type, so pin the types the workbench actually serves.
for _suffix, _media_type in (
    (".js", "text/javascript"),
    (".mjs", "text/javascript"),
    (".css", "text/css"),
    (".json", "application/json"),
    (".svg", "image/svg+xml"),
):
    mimetypes.add_type(_media_type, _suffix)


def _credential_http_error(exc: CredentialError) -> HTTPException:
    """Map credential failures to safe HTTP responses without secret text."""
    if isinstance(exc, CredentialValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, CredentialNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, CredentialUnavailableError):
        return HTTPException(status_code=503, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


def _project_http_error(exc: ProjectRegistryError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.message)


def _workspace_http_error(exc: WorkspaceError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.message)


def _action_http_error(exc: ActionError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.message)


def _agent_http_error(exc: AgentError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.message)


def _gitea_http_error(exc: GiteaError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.message)


def _policy_summary(document: PolicyDocument) -> PolicySummary:
    return PolicySummary(
        path=str(document.path),
        exists=document.exists,
        fingerprint=document.fingerprint,
        projects=[
            PolicyProjectView(
                project=policy.project,
                mode=policy.mode,
                allowed_models=list(policy.allowed_models),
                allowed_data=list(policy.allowed_data),
                authorized_by=policy.authorized_by,
                authorized_at=policy.authorized_at,
                notes=policy.notes,
            )
            for policy in sorted(
                document.policies.values(), key=lambda item: item.project
            )
        ],
        issues=[
            PolicyIssueView(project=issue.project, message=issue.message)
            for issue in document.issues
        ],
    )


def create_app(
    settings: Settings,
    *,
    credential_backend: CredentialBackend | None = None,
    model_transport: httpx.BaseTransport | None = None,
    gitea_transport: httpx.BaseTransport | None = None,
    git_runner: GitRunner | None = None,
    wsl_path: str | None = None,
    ssh_transport: SshTransport | None = None,
) -> FastAPI:
    """Build the app with explicit stores so tests can use a temporary home."""
    settings.ensure_dirs()
    store = RunStore(settings.db_path)
    event_log = EventLog(settings.runs_dir)
    artifacts = ArtifactStore(settings.artifacts_dir)
    credentials = CredentialStore(
        settings.db_path,
        settings.audit_path,
        credential_backend or KeyringBackend(),
    )
    egress_gate = CloudEgressGate(settings.policies_path, settings.audit_path)
    policy_editor = PolicyEditor(settings.policies_path, settings.audit_path)
    gitea_service = GiteaService(credentials, transport=gitea_transport)
    model_gateway = ModelGateway(
        store,
        event_log,
        credentials,
        egress_gate,
        ModelAdapter(transport=model_transport),
    )
    project_registry = ProjectRegistry(settings.projects_path)
    workspace_registry = WorkspaceRegistry(settings.workspaces_path, project_registry)
    audit_log = AuditLog(settings.audit_path)
    workspace_service = WorkspaceService(
        workspace_registry,
        WorkspaceProbeService(wsl_path=wsl_path, transport=ssh_transport),
        audit_log,
    )
    git_workspaces = GitWorkspaceService(
        project_registry,
        credentials,
        gitea_service,
        runner=git_runner,
    )
    action_store = ActionStore(settings.db_path)
    action_runtime = ActionRuntime(
        store,
        action_store,
        event_log,
        project_registry,
        artifacts,
        settings.policies_path,
        workspaces=workspace_registry,
        audit=audit_log,
        wsl_path=wsl_path,
        ssh_transport=ssh_transport,
        workspace_service=workspace_service,
    )
    agent_store = AgentStore(settings.db_path)
    agent_runtime = AgentRuntime(
        store,
        agent_store,
        event_log,
        project_registry,
        action_runtime,
        model_gateway,
        audit=audit_log,
    )
    delegation_store = DelegationStore(settings.db_path)
    delegation_runtime = DelegationRuntime(
        store,
        agent_runtime,
        delegation_store,
        event_log,
        audit=audit_log,
    )
    usage_ledger = UsageLedgerService(store, event_log)
    memory = MemoryIndex(settings.memory_db_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # A previous backend may have died while a run or action said "running".
        # Mark both interrupted, but never replay the external action or inspect
        # its process from here; the user must verify external state explicitly.
        app.state.recovered_run_ids = recover_interrupted_runs(store, event_log)
        app.state.recovered_action_ids = action_runtime.recover()
        app.state.recovered_agent_ids = agent_runtime.recover()
        app.state.recovered_delegation_ids = delegation_runtime.recover()
        agent_runtime.start_watchdog()
        delegation_runtime.start_watchdog()
        try:
            await asyncio.to_thread(memory.sync, store, event_log)
        except (MemoryIndexError, EventLogError) as exc:
            # The index is derived; keep the workbench usable and surface the
            # failure through /api/memory/status instead of hiding it.
            logging.getLogger(__name__).warning("memory index sync failed: %s", exc)
        if settings.open_browser:
            url = f"{settings.base_url}/bootstrap?token={quote(settings.token)}"
            threading.Timer(0.6, lambda: webbrowser.open(url)).start()
        try:
            yield
        finally:
            picker.shutdown_picker()
            delegation_runtime.shutdown()
            agent_runtime.shutdown()
            action_runtime.shutdown()

    app = FastAPI(title="Harness", version=__version__, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))
    app.state.settings = settings
    app.state.store = store
    app.state.event_log = event_log
    app.state.artifacts = artifacts
    app.state.credentials = credentials
    app.state.egress_gate = egress_gate
    app.state.gitea = gitea_service
    app.state.model_gateway = model_gateway
    app.state.projects = project_registry
    app.state.workspaces = workspace_service
    app.state.git_workspaces = git_workspaces
    app.state.action_store = action_store
    app.state.action_runtime = action_runtime
    app.state.agent_store = agent_store
    app.state.agent_runtime = agent_runtime
    app.state.delegation_store = delegation_store
    app.state.delegation_runtime = delegation_runtime
    app.state.usage_ledger = usage_ledger
    app.state.memory = memory
    app.state.recovered_run_ids = []
    app.state.recovered_action_ids = []
    app.state.recovered_agent_ids = []
    app.state.recovered_delegation_ids = []

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # FastAPI includes the submitted value under "input" by default. A
        # credential request must never echo the key back, even on a 422.
        errors = [
            {key: value for key, value in error.items() if key not in {"input", "ctx"}}
            for error in exc.errors()
        ]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.middleware("http")
    async def origin_guard(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # State-changing browser requests must come from the workbench origin.
        # Non-browser clients (curl, tests) may omit Origin entirely.
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin is not None and origin not in settings.allowed_origins:
                return JSONResponse({"detail": "origin not allowed"}, status_code=403)
        return await call_next(request)

    def require_session(request: Request) -> None:
        supplied = request.cookies.get(SESSION_COOKIE, "")
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
        if not supplied or not hmac.compare_digest(supplied, settings.token):
            raise HTTPException(status_code=401, detail="unauthorized")

    @app.get("/api/health")
    def health() -> dict[str, str | int]:
        return {
            "status": "ok",
            "version": __version__,
            "pid": os.getpid(),
            "port": settings.port,
            "started_at": settings.started_at,
        }

    @app.post(
        "/api/system/pick-directory",
        response_model=DirectoryPickResult,
        dependencies=[Depends(require_session)],
    )
    async def pick_local_directory() -> DirectoryPickResult:
        try:
            result = await asyncio.to_thread(picker.pick_directory)
        except picker.PickerError as exc:
            raise HTTPException(
                status_code=exc.http_status,
                detail=exc.message,
            ) from exc
        return DirectoryPickResult(
            path=result.path or "",
            cancelled=result.cancelled,
        )

    @app.get("/bootstrap")
    def bootstrap(token: str = "") -> Response:
        if not hmac.compare_digest(token, settings.token):
            raise HTTPException(status_code=401, detail="invalid token")
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(
            SESSION_COOKIE,
            settings.token,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.post("/api/shutdown", dependencies=[Depends(require_session)])
    def shutdown(background_tasks: BackgroundTasks, request: Request) -> dict[str, str]:
        # The response must reach the caller before uvicorn stops accepting
        # requests. A background task sets the server flag after the response
        # is sent; the lifespan hook then terminates child actions and removes
        # the runtime manifest.
        stop = getattr(request.app.state, "stop_server", None)
        if not callable(stop):
            raise HTTPException(status_code=503, detail="shutdown unavailable")
        background_tasks.add_task(stop)
        return {"status": "stopping"}

    @app.get("/api/runs", dependencies=[Depends(require_session)])
    def list_runs(limit: int = 100) -> list[Run]:
        return store.list_runs(limit=min(max(limit, 1), 500))

    @app.post(
        "/api/runs",
        response_model=Run,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def create_run(data: RunCreate) -> Run:
        if data.workspace_id:
            try:
                _, project_name = workspace_service.resolve_run_project(
                    data.workspace_id,
                    data.project,
                )
            except WorkspaceError as exc:
                raise _workspace_http_error(exc) from exc
            data = data.model_copy(update={"project": project_name})
        run = store.create_run(data)
        event_log.append(run.id, EventIn(type="run.created", payload=run.model_dump()))
        return run

    @app.get("/api/runs/{run_id}", dependencies=[Depends(require_session)])
    def get_run(run_id: str) -> Run:
        run = store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        return run

    @app.patch("/api/runs/{run_id}", dependencies=[Depends(require_session)])
    def update_run(run_id: str, data: RunStatusUpdate) -> Run:
        before = store.get_run(run_id)
        if before is None:
            raise HTTPException(status_code=404, detail="run not found")
        if before.status == data.status:
            return before
        if (
            before.status in {"interrupted", "unknown"}
            and data.status == "running"
        ):
            raise HTTPException(
                status_code=409,
                detail="verify external state and use the checkpoint resume endpoint",
            )
        updated = store.update_status(run_id, data.status)
        if updated is None:
            raise HTTPException(status_code=404, detail="run not found")
        event_log.append(
            run_id,
            EventIn(
                type="run.status_changed",
                payload={"from": before.status, "to": data.status},
            ),
        )
        return updated

    @app.get("/api/runs/{run_id}/events", dependencies=[Depends(require_session)])
    def list_events(run_id: str, after: int = 0) -> list[Event]:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return event_log.read(run_id, after=max(after, 0))

    @app.post(
        "/api/runs/{run_id}/events",
        response_model=Event,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def append_event(run_id: str, data: EventIn) -> Event:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return event_log.append(run_id, data)

    def require_checkpoints(run_id: str) -> list[Checkpoint]:
        try:
            return read_checkpoints(event_log, run_id)
        except RecoveryError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get(
        "/api/runs/{run_id}/checkpoints",
        dependencies=[Depends(require_session)],
    )
    def list_checkpoints(run_id: str) -> list[Checkpoint]:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return require_checkpoints(run_id)

    @app.post(
        "/api/runs/{run_id}/checkpoints",
        response_model=Checkpoint,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def create_checkpoint(run_id: str, data: CheckpointCreate) -> Checkpoint:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        checkpoint_id = uuid.uuid4().hex
        event = event_log.append(
            run_id,
            EventIn(
                type="run.checkpoint",
                payload={
                    "checkpoint_id": checkpoint_id,
                    "label": data.label,
                    "note": data.note,
                    "external_state": data.external_state,
                },
            ),
        )
        try:
            return checkpoint_from_event(event)
        except RecoveryError as exc:  # pragma: no cover - we just wrote it
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post(
        "/api/runs/{run_id}/resume",
        response_model=Run,
        dependencies=[Depends(require_session)],
    )
    def resume_run(run_id: str, data: ResumeRequest) -> Run:
        before = store.get_run(run_id)
        if before is None:
            raise HTTPException(status_code=404, detail="run not found")
        if before.status not in {"interrupted", "unknown"}:
            raise HTTPException(
                status_code=409,
                detail="only interrupted or unknown runs can be resumed",
            )
        checkpoints = require_checkpoints(run_id)
        if not checkpoints:
            raise HTTPException(
                status_code=409,
                detail="record a checkpoint before resuming",
            )
        latest = checkpoints[-1]
        if data.checkpoint_id != latest.id:
            raise HTTPException(
                status_code=409,
                detail="resume requires the latest checkpoint",
            )
        event_log.append(
            run_id,
            EventIn(
                type="run.resumed",
                payload={
                    "checkpoint_id": latest.id,
                    "checkpoint_seq": latest.seq,
                    "external_state": data.external_state,
                    "note": data.note,
                    "from": before.status,
                    "to": "running",
                },
            ),
        )
        updated = store.update_status(run_id, "running")
        if updated is None:  # pragma: no cover - checked above
            raise HTTPException(status_code=404, detail="run not found")
        return updated

    @app.get("/api/runs/{run_id}/stream", dependencies=[Depends(require_session)])
    async def stream_events(run_id: str, request: Request, after: int = 0) -> StreamingResponse:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")

        async def generate() -> AsyncIterator[str]:
            cursor = max(after, 0)
            while True:
                if await request.is_disconnected():
                    break
                try:
                    batch = await asyncio.to_thread(event_log.read, run_id, cursor)
                except EventLogError as exc:
                    payload = json.dumps({"detail": str(exc)}, ensure_ascii=False)
                    yield f"event: error\ndata: {payload}\n\n"
                    break
                for event in batch:
                    cursor = event.seq
                    payload = json.dumps(event.model_dump(), ensure_ascii=False)
                    yield f"id: {event.seq}\ndata: {payload}\n\n"
                await asyncio.sleep(0.5)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post(
        "/api/runs/{run_id}/artifacts",
        response_model=Artifact,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def upload_artifact(run_id: str, data: ArtifactIn) -> Artifact:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        try:
            artifact = artifacts.put_base64(
                data.content_base64,
                name=data.name,
                media_type=data.media_type,
            )
        except ArtifactError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        event_log.append(
            run_id,
            EventIn(type="artifact.added", payload=artifact.model_dump()),
        )
        return artifact

    @app.get("/api/artifacts/{sha256}", dependencies=[Depends(require_session)])
    def download_artifact(sha256: str) -> FileResponse:
        try:
            meta = artifacts.get_meta(sha256)
            data_path = artifacts.data_path(sha256)
        except ArtifactError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if meta is None or data_path is None:
            raise HTTPException(status_code=404, detail="artifact not found")
        return FileResponse(data_path, media_type=meta.media_type, filename=meta.name)

    def _memory_http_error(exc: Exception) -> HTTPException:
        if isinstance(exc, MemoryUnavailableError):
            return HTTPException(status_code=503, detail=str(exc))
        return HTTPException(status_code=500, detail=str(exc))

    @app.get("/api/memory/status", dependencies=[Depends(require_session)])
    def memory_status() -> MemoryStatus:
        return memory.status()

    @app.get("/api/memory/search", dependencies=[Depends(require_session)])
    def memory_search(
        q: str = Query(min_length=1, max_length=200),
        project: str | None = Query(default=None, max_length=500),
        run_id: str | None = Query(default=None, max_length=32),
        kind: Literal["run", "event", "artifact"] | None = None,
        limit: int = Query(default=20, ge=1, le=100),
    ) -> MemorySearchResult:
        try:
            sync_status = memory.sync(store, event_log)
            hits = memory.search(
                q,
                project=project,
                run_id=run_id,
                kind=kind,
                limit=limit,
            )
        except (MemoryIndexError, EventLogError) as exc:
            raise _memory_http_error(exc) from exc
        return MemorySearchResult(
            query=q.strip(),
            total=len(hits),
            hits=hits,
            indexed_at=sync_status.last_sync_at,
        )

    @app.get("/api/memory/timeline", dependencies=[Depends(require_session)])
    def memory_timeline(
        project: str | None = Query(default=None, max_length=500),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> MemoryTimeline:
        try:
            memory.sync(store, event_log)
            return memory.timeline(project=project, limit=limit)
        except (MemoryIndexError, EventLogError) as exc:
            raise _memory_http_error(exc) from exc

    @app.post("/api/memory/rebuild", dependencies=[Depends(require_session)])
    def memory_rebuild() -> MemoryStatus:
        try:
            return memory.rebuild(store, event_log)
        except (MemoryIndexError, EventLogError) as exc:
            raise _memory_http_error(exc) from exc

    @app.get(
        "/api/runs/{run_id}/resume-summary",
        dependencies=[Depends(require_session)],
    )
    def get_resume_summary(run_id: str) -> ResumeSummary:
        run = store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        try:
            events = event_log.read(run_id)
            checkpoints = [
                checkpoint_from_event(event)
                for event in events
                if event.type == "run.checkpoint"
            ]
        except (EventLogError, RecoveryError) as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return build_resume_summary(run, events, checkpoints)

    @app.get("/api/credentials", dependencies=[Depends(require_session)])
    def list_credentials() -> list[Credential]:
        return [credentials.to_model(record) for record in credentials.list()]

    @app.put(
        "/api/credentials/{provider}/{profile}",
        response_model=Credential,
        dependencies=[Depends(require_session)],
    )
    def save_credential(provider: str, profile: str, data: CredentialSave) -> Credential:
        try:
            record = credentials.save(provider, profile, data.key, data.display_name)
        except CredentialError as exc:
            raise _credential_http_error(exc) from exc
        return credentials.to_model(record)

    @app.delete(
        "/api/credentials/{provider}/{profile}",
        status_code=204,
        dependencies=[Depends(require_session)],
    )
    def delete_credential(provider: str, profile: str) -> Response:
        try:
            credentials.delete(provider, profile)
        except CredentialError as exc:
            raise _credential_http_error(exc) from exc
        return Response(status_code=204)

    @app.get(
        "/api/gitea/status",
        response_model=GiteaStatus,
        dependencies=[Depends(require_session)],
    )
    def gitea_status() -> GiteaStatus:
        return gitea_service.status()

    @app.get(
        "/api/gitea/repos",
        response_model=GiteaRepoList,
        dependencies=[Depends(require_session)],
    )
    def gitea_repos() -> GiteaRepoList:
        try:
            return gitea_service.list_repos()
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.get(
        "/api/gitea/repos/{owner}/{repo}",
        response_model=GiteaRepoDetail,
        dependencies=[Depends(require_session)],
    )
    def gitea_repo(owner: str, repo: str) -> GiteaRepoDetail:
        try:
            return gitea_service.get_repo(owner, repo)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.get(
        "/api/gitea/workspaces",
        response_model=GitWorkspaceList,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspaces() -> GitWorkspaceList:
        try:
            return git_workspaces.list_workspaces()
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/repos/{owner}/{repo}/clone",
        response_model=GitWorkspaceCloneResult,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def gitea_clone(
        owner: str,
        repo: str,
        data: GitWorkspaceCloneInput,
    ) -> GitWorkspaceCloneResult:
        try:
            return git_workspaces.clone(owner, repo, data)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.get(
        "/api/gitea/workspaces/{project_id}",
        response_model=GitWorkspaceStatus,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace(project_id: str) -> GitWorkspaceStatus:
        try:
            return git_workspaces.get_status(project_id)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.get(
        "/api/gitea/workspaces/{project_id}/diff",
        response_model=GitWorkspaceDiff,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_diff(project_id: str) -> GitWorkspaceDiff:
        try:
            return git_workspaces.get_diff(project_id)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/workspaces/{project_id}/fetch",
        response_model=GitWorkspaceOperation,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_fetch(project_id: str) -> GitWorkspaceOperation:
        try:
            return git_workspaces.fetch(project_id)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/workspaces/{project_id}/pull",
        response_model=GitWorkspaceOperation,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_pull(project_id: str) -> GitWorkspaceOperation:
        try:
            return git_workspaces.pull(project_id)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.get(
        "/api/gitea/workspaces/{project_id}/write-context",
        response_model=GitWriteContext,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_write_context(project_id: str) -> GitWriteContext:
        try:
            return git_workspaces.write_context(project_id)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/workspaces/{project_id}/branches",
        response_model=GitBranchCreateResult,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_branch(
        project_id: str,
        data: GitBranchCreateInput,
    ) -> GitBranchCreateResult:
        try:
            return git_workspaces.create_branch(project_id, data)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/workspaces/{project_id}/commit",
        response_model=GitCommitResult,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_commit(
        project_id: str,
        data: GitCommitInput,
    ) -> GitCommitResult:
        try:
            return git_workspaces.commit(project_id, data)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/workspaces/{project_id}/push",
        response_model=GitPushResult,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_push(
        project_id: str,
        data: GitPushInput,
    ) -> GitPushResult:
        try:
            return git_workspaces.push(project_id, data)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.post(
        "/api/gitea/workspaces/{project_id}/pull-requests",
        response_model=GitPullRequestResult,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def gitea_workspace_pull_request(
        project_id: str,
        data: GitPullRequestInput,
    ) -> GitPullRequestResult:
        try:
            return git_workspaces.create_pull_request(project_id, data)
        except GiteaError as exc:
            raise _gitea_http_error(exc) from exc

    @app.get("/api/policies", dependencies=[Depends(require_session)])
    def list_policies() -> PolicySummary:
        return _policy_summary(egress_gate.summary())

    @app.post(
        "/api/policies/preview",
        response_model=PolicyPreviewResult,
        dependencies=[Depends(require_session)],
    )
    def preview_policy(data: PolicyDraft) -> PolicyPreviewResult:
        preview = policy_editor.preview(data)
        return PolicyPreviewResult(
            valid=preview.valid,
            toml=preview.toml,
            diff=preview.diff,
            issues=list(preview.issues),
            fingerprint=preview.fingerprint,
        )

    @app.post(
        "/api/policies",
        response_model=PolicySaveResult,
        dependencies=[Depends(require_session)],
    )
    def save_policy(data: PolicyUpdateRequest) -> PolicySaveResult:
        try:
            document, backup, diff = policy_editor.save(data)
        except PolicyEditError as exc:
            raise HTTPException(
                status_code=exc.http_status,
                detail=exc.message,
            ) from exc
        return PolicySaveResult(
            summary=_policy_summary(document),
            backup=backup,
            diff=diff,
        )

    @app.post("/api/egress/check", dependencies=[Depends(require_session)])
    def check_egress(data: EgressCheck) -> Response:
        decision = egress_gate.check(data.project, data.model, data.data_classes)
        body = EgressDecisionView.model_validate(decision).model_dump(mode="json")
        return JSONResponse(body, status_code=200 if decision.allowed else 403)

    @app.post(
        "/api/models/probe",
        response_model=ModelProbeResult,
        dependencies=[Depends(require_session)],
    )
    def probe_models(data: ModelProbeRequest) -> ModelProbeResult:
        try:
            return model_gateway.probe(data.provider, data.profile)
        except CredentialError as exc:
            raise _credential_http_error(exc) from exc
        except ModelAdapterError as exc:
            raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc

    @app.post("/api/runs/{run_id}/model/chat", dependencies=[Depends(require_session)])
    def model_chat(run_id: str, data: ModelChatRequest) -> Response:
        try:
            result = model_gateway.chat(run_id, data)
        except ModelEgressDeniedError as exc:
            body = EgressDecisionView.model_validate(exc.decision).model_dump(mode="json")
            return JSONResponse(body, status_code=403)
        except CredentialError as exc:
            raise _credential_http_error(exc) from exc
        except ModelAdapterError as exc:
            raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc
        return JSONResponse(result.model_dump(mode="json"), status_code=200)

    @app.get("/api/tools", response_model=list[ToolInfo], dependencies=[Depends(require_session)])
    def list_tools() -> list[ToolInfo]:
        return list_tool_infos()

    @app.get("/api/projects", response_model=list[Project], dependencies=[Depends(require_session)])
    def list_projects() -> list[Project]:
        try:
            return project_registry.list()
        except ProjectRegistryError as exc:
            raise _project_http_error(exc) from exc

    @app.post(
        "/api/projects",
        response_model=Project,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def create_project(data: ProjectCreate) -> Project:
        try:
            return project_registry.create(data)
        except ProjectRegistryError as exc:
            raise _project_http_error(exc) from exc

    @app.get(
        "/api/workspaces",
        response_model=list[Workspace],
        dependencies=[Depends(require_session)],
    )
    def list_workspaces(project_id: str = "") -> list[Workspace]:
        try:
            return workspace_registry.list(project_id or None)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.post(
        "/api/workspaces",
        response_model=Workspace,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def create_workspace(data: WorkspaceCreate) -> Workspace:
        try:
            return workspace_service.create(data)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.get(
        "/api/workspaces/{workspace_id}",
        response_model=Workspace,
        dependencies=[Depends(require_session)],
    )
    def get_workspace(workspace_id: str) -> Workspace:
        try:
            return workspace_registry.require(workspace_id)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.delete(
        "/api/workspaces/{workspace_id}",
        response_model=Workspace,
        dependencies=[Depends(require_session)],
    )
    def delete_workspace(workspace_id: str) -> Workspace:
        try:
            return workspace_service.delete(workspace_id)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.post(
        "/api/workspaces/{workspace_id}/probe",
        response_model=WorkspaceProbe,
        dependencies=[Depends(require_session)],
    )
    def probe_workspace(workspace_id: str) -> WorkspaceProbe:
        try:
            return workspace_service.probe(workspace_id)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.post(
        "/api/workspaces/{workspace_id}/files/list",
        response_model=WorkspaceDirectoryListing,
        dependencies=[Depends(require_session)],
    )
    def list_workspace_files(
        workspace_id: str,
        data: WorkspaceFileRequest,
    ) -> WorkspaceDirectoryListing:
        try:
            return workspace_service.list_files(workspace_id, data)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.post(
        "/api/workspaces/{workspace_id}/files/read",
        response_model=WorkspaceFileContent,
        dependencies=[Depends(require_session)],
    )
    def read_workspace_file(
        workspace_id: str,
        data: WorkspaceFileRequest,
    ) -> WorkspaceFileContent:
        try:
            return workspace_service.read_file(workspace_id, data)
        except WorkspaceError as exc:
            raise _workspace_http_error(exc) from exc

    @app.get(
        "/api/runs/{run_id}/actions",
        response_model=list[ActionView],
        dependencies=[Depends(require_session)],
    )
    def list_actions(run_id: str) -> list[ActionView]:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return action_runtime.list_views(run_id)

    @app.post(
        "/api/runs/{run_id}/actions",
        response_model=ActionView,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def create_action(run_id: str, data: ActionCreate) -> ActionView:
        try:
            return action_runtime.create(run_id, data)
        except ActionError as exc:
            raise _action_http_error(exc) from exc

    @app.get(
        "/api/actions/{action_id}",
        response_model=ActionView,
        dependencies=[Depends(require_session)],
    )
    def get_action(action_id: str) -> ActionView:
        try:
            return action_runtime.get_view(action_id)
        except ActionError as exc:
            raise _action_http_error(exc) from exc

    @app.post(
        "/api/actions/{action_id}/approve",
        response_model=ActionView,
        dependencies=[Depends(require_session)],
    )
    def approve_action(action_id: str, data: ActionApproval) -> ActionView:
        try:
            return action_runtime.approve(action_id, data)
        except ActionError as exc:
            raise _action_http_error(exc) from exc

    @app.post(
        "/api/actions/{action_id}/reject",
        response_model=ActionView,
        dependencies=[Depends(require_session)],
    )
    def reject_action(action_id: str, data: ActionApproval) -> ActionView:
        try:
            return action_runtime.reject(action_id, data)
        except ActionError as exc:
            raise _action_http_error(exc) from exc

    @app.post(
        "/api/actions/{action_id}/cancel",
        response_model=ActionView,
        dependencies=[Depends(require_session)],
    )
    def cancel_action(action_id: str, data: ActionCancel) -> ActionView:
        try:
            return action_runtime.cancel(action_id, data)
        except ActionError as exc:
            raise _action_http_error(exc) from exc

    @app.post(
        "/api/actions/{action_id}/execute",
        response_model=ActionView,
        status_code=202,
        dependencies=[Depends(require_session)],
    )
    def execute_action(action_id: str) -> ActionView:
        try:
            return action_runtime.execute(action_id)
        except ActionError as exc:
            raise _action_http_error(exc) from exc

    @app.get(
        "/api/runs/{run_id}/agent",
        response_model=AgentLoopView | None,
        dependencies=[Depends(require_session)],
    )
    def get_agent(run_id: str) -> AgentLoopView | None:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return agent_runtime.latest(run_id)

    @app.post(
        "/api/runs/{run_id}/agent/start",
        response_model=AgentLoopView,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def start_agent(run_id: str, data: AgentLoopCreate) -> AgentLoopView:
        try:
            return agent_runtime.start(run_id, data)
        except AgentError as exc:
            raise _agent_http_error(exc) from exc
        except ModelAdapterError as exc:
            raise HTTPException(status_code=exc.http_status, detail=exc.message) from exc

    @app.post(
        "/api/runs/{run_id}/agent/continue",
        response_model=AgentLoopView,
        dependencies=[Depends(require_session)],
    )
    def continue_agent(run_id: str) -> AgentLoopView:
        try:
            return agent_runtime.continue_loop(run_id)
        except AgentError as exc:
            raise _agent_http_error(exc) from exc

    @app.post(
        "/api/runs/{run_id}/agent/cancel",
        response_model=AgentLoopView,
        dependencies=[Depends(require_session)],
    )
    def cancel_agent(run_id: str, data: AgentCancel) -> AgentLoopView:
        try:
            return agent_runtime.cancel(run_id, data)
        except AgentError as exc:
            raise _agent_http_error(exc) from exc

    @app.post(
        "/api/runs/{run_id}/agent/grant/revoke",
        response_model=AgentLoopView,
        dependencies=[Depends(require_session)],
    )
    def revoke_agent_grant(
        run_id: str,
        data: AgentGrantRevoke,
    ) -> AgentLoopView:
        try:
            return agent_runtime.revoke_grant(run_id, data)
        except AgentError as exc:
            raise _agent_http_error(exc) from exc

    @app.post(
        "/api/runs/{parent_run_id}/delegations",
        response_model=DelegationView,
        status_code=201,
        dependencies=[Depends(require_session)],
    )
    def create_delegation(
        parent_run_id: str,
        data: DelegationCreate,
    ) -> DelegationView:
        try:
            return delegation_runtime.create(parent_run_id, data)
        except DelegationError as exc:
            raise HTTPException(
                status_code=exc.http_status,
                detail=exc.message,
            ) from exc

    @app.get(
        "/api/runs/{parent_run_id}/delegations",
        response_model=list[DelegationView],
        dependencies=[Depends(require_session)],
    )
    def list_delegations(parent_run_id: str) -> list[DelegationView]:
        if store.get_run(parent_run_id) is None:
            raise HTTPException(status_code=404, detail="run not found")
        return delegation_runtime.list_for_parent(parent_run_id)

    @app.get(
        "/api/delegations/{delegation_id}",
        response_model=DelegationView,
        dependencies=[Depends(require_session)],
    )
    def get_delegation(delegation_id: str) -> DelegationView:
        view = delegation_runtime.get(delegation_id)
        if view is None:
            raise HTTPException(status_code=404, detail="delegation not found")
        return view

    @app.get(
        "/api/usage",
        response_model=UsageLedger,
        dependencies=[Depends(require_session)],
    )
    def get_usage(
        project: str | None = Query(default=None, max_length=200),
        run_id: str | None = Query(default=None, max_length=64),
        model: str | None = Query(default=None, max_length=200),
        tool: str | None = Query(default=None, max_length=64),
        data_class: DataClass | None = None,
        run_limit: int = Query(default=100, ge=1, le=500),
    ) -> UsageLedger:
        return usage_ledger.build(
            project=project,
            run_id=run_id,
            model=model,
            tool=tool,
            data_class=data_class,
            run_limit=run_limit,
        )

    web_dir = Path(__file__).parent / "web"
    if web_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")

    return app
