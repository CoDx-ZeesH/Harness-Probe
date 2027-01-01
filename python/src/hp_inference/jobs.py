"""Asynchronous jobs (CT-3 section 3.4): state machine, event log and execution.

Implementer-defined choices, also stated in ``inference.yaml``:

- One job runs at a time, in submission order. Other jobs wait in ``queued``.
- Job records and their events are kept in memory for the life of the service process.
- ``generate_batch`` items wait for a free slot instead of returning ``BUSY``.
- ``analysis`` lists at most ``MAX_FINDINGS`` input findings as log events.
"""

import asyncio
import json
import logging
import subprocess
import sys
import tempfile
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from hp_analysis.location import new_analysis_id, remove_analysis
from hp_inference.contract_types import now_timestamp
from hp_inference.errors import AnalysisErrorCode, ApiError
from hp_inference.models import (
    AnalysisJob,
    AnalysisResult,
    BatchItemResult,
    GenerateBatchJob,
    GenerateBatchResult,
    GenerateRequest,
    GgufInfo,
    JobError,
    JobFailure,
    JobProgress,
    JobRequest,
    JobState,
    JobStatus,
    ModelSmokeJob,
    ModelSmokeResult,
    ModelVerifyJob,
    ModelVerifyResult,
    SmokeCheck,
    TurnReply,
    VramEstimate,
)
from hp_inference.runtime import Runtime
from hp_inference.settings import Settings
from hp_llmops import gguf, sha, smoke, system_role, vram

log = logging.getLogger("hp_inference.jobs")

MAX_FINDINGS = 100
# Exit code of `python -m hp_analysis` for an ANL_* error, which it prints (CT-5 section 5.3).
_ANALYSIS_REFUSED = 4

FINISHED: frozenset[JobState] = frozenset({"succeeded", "failed", "cancelled"})
# Forward-only transitions (derived rule 6.7).
_NEXT: dict[JobState, frozenset[JobState]] = {
    "queued": frozenset({"running", "cancelled"}),
    "running": FINISHED,
}

type EventType = Literal["state", "progress", "log"]


@dataclass(frozen=True)
class JobEvent:
    seq: int
    timestamp: str
    type: EventType
    payload: dict[str, Any]


type Result = GenerateBatchResult | AnalysisResult | ModelVerifyResult | ModelSmokeResult


class AnalysisRefused(Exception):
    """The analysis stopped with a CT-5 code, which is not an API error code."""

    def __init__(self, code: AnalysisErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Job:
    job_id: str
    request: GenerateBatchJob | AnalysisJob | ModelVerifyJob | ModelSmokeJob
    created_at: str
    state: JobState = "queued"
    started_at: str | None = None
    finished_at: str | None = None
    error: JobFailure | None = None
    done: int = 0
    total: int = 0
    events: list[JobEvent] = field(default_factory=list)
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task[None] | None = None
    result: Result | None = None
    # generate_batch: per item index, in submission order.
    items: dict[int, BatchItemResult] = field(default_factory=dict)

    @property
    def finished(self) -> bool:
        return self.state in FINISHED

    def status(self, request_id: str) -> JobStatus:
        return JobStatus(
            request_id=request_id,
            job_id=self.job_id,
            type=self.request.type,
            state=self.state,
            progress=JobProgress(done=self.done, total=self.total),
            created_at=self.created_at,
            started_at=self.started_at,
            finished_at=self.finished_at,
            error=self.error,
        )

    async def emit(self, kind: EventType, payload: dict[str, Any]) -> None:
        async with self.changed:
            event = JobEvent(len(self.events) + 1, now_timestamp(), kind, payload)
            self.events.append(event)
            self.changed.notify_all()

    async def move(self, state: JobState, error: ApiError | AnalysisRefused | None = None) -> None:
        if state not in _NEXT.get(self.state, frozenset()):
            raise AssertionError(f"job {self.job_id}: {self.state} -> {state} is not allowed")
        self.state = state
        if state == "running":
            self.started_at = now_timestamp()
        if state in FINISHED:
            self.finished_at = now_timestamp()
        payload: dict[str, Any] = {"state": state}
        if error is not None:
            self.error = JobFailure(code=error.code, message=error.message)
            payload["error"] = self.error.model_dump()
        await self.emit("state", payload)

    async def progress(self) -> None:
        await self.emit("progress", {"done": self.done, "total": self.total})

    def _beyond(self, seen: int) -> Callable[[], bool]:
        return lambda: len(self.events) > seen or self.finished

    async def stream(self, after: int) -> AsyncIterator[JobEvent]:
        """Every event after ``after``, then live events, until the final state event."""
        while True:
            async with self.changed:
                await self.changed.wait_for(self._beyond(after))
                pending = self.events[after:]
                finished = self.finished
            for event in pending:
                yield event
            after += len(pending)
            if finished and after >= len(self.events):
                return


class JobRunner:
    def __init__(self, runtime: Runtime, settings: Settings) -> None:
        self._runtime = runtime
        self._settings = settings
        self._jobs: dict[str, Job] = {}
        self._queue: asyncio.Queue[Job] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None

    def get(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise ApiError("NOT_FOUND", "No such job")
        return job

    async def submit(self, request: JobRequest) -> Job:
        job = Job(str(uuid.uuid4()), request, now_timestamp())
        job.total = len(request.items) if isinstance(request, GenerateBatchJob) else 1
        self._jobs[job.job_id] = job
        await job.emit("state", {"state": "queued"})
        if self._worker is None:
            self._worker = asyncio.create_task(self._work())
        self._queue.put_nowait(job)
        return job

    async def cancel(self, job: Job) -> None:
        """Queued: cancelled at once. Running: its task is cancelled. Finished: no effect."""
        if job.state == "queued":
            await job.move("cancelled")
        elif job.state == "running" and job.task is not None:
            job.task.cancel()
            # Returns once the job is cancelled, or finished if it was ending already.
            await asyncio.wait([job.task])

    async def aclose(self) -> None:
        tasks = [j.task for j in self._jobs.values() if j.task is not None and not j.task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            # A running analysis stops its subprocess here.
            await asyncio.wait(tasks)
        if self._worker is not None:
            self._worker.cancel()

    async def _work(self) -> None:
        while True:
            job = await self._queue.get()
            if job.state != "queued":
                continue
            job.task = asyncio.create_task(self._run(job))
            await asyncio.wait([job.task])

    async def _run(self, job: Job) -> None:
        await job.move("running")
        steps: dict[str, Callable[[Job], Coroutine[Any, Any, Result]]] = {
            "generate_batch": self._generate_batch,
            "analysis": self._analysis,
            "model_verify": self._model_verify,
            "model_smoke": self._model_smoke,
        }
        try:
            job.result = await steps[job.request.type](job)
        except asyncio.CancelledError:
            job.result = self._partial(job)
            await job.move("cancelled")
            return
        except (ApiError, AnalysisRefused) as exc:
            job.result = self._partial(job)
            await job.move("failed", exc)
            return
        except Exception:
            log.exception("job %s: unexpected defect", job.job_id)
            job.result = self._partial(job)
            defect = ApiError("INTERNAL_ERROR", "Unexpected defect in the Python service")
            await job.move("failed", defect)
            return
        await job.move("succeeded")

    @staticmethod
    def _partial(job: Job) -> Result | None:
        """A failed or cancelled batch keeps the items attempted before it ended (CT-4 4.3)."""
        if isinstance(job.request, GenerateBatchJob):
            return _batch_result(job)
        return None

    # generate_batch

    async def _generate_batch(self, job: Job) -> Result:
        request = job.request
        assert isinstance(request, GenerateBatchJob)
        server = self._runtime.attached
        if server is None:
            raise ApiError("SERVER_UNREACHABLE", "No server is attached")
        lanes = asyncio.Semaphore(server.slots)
        fatal: list[ApiError] = []

        async def run_item(index: int) -> None:
            item = request.items[index]
            async with lanes:
                if fatal:
                    return
                call = GenerateRequest.model_validate(
                    {
                        "request_id": str(uuid.uuid4()),
                        "model_id": request.model_id,
                        "messages": [m.model_dump() for m in item.messages],
                        "constraint": item.constraint.model_dump(),
                        "sampling": item.sampling.model_dump(),
                        "timeout_s": request.item_timeout_s,
                    }
                )
                try:
                    response = await self._runtime.generate(call, wait=True)
                except ApiError as exc:
                    # The same code a synchronous call would return ends the whole job.
                    if exc.code in ("SERVER_UNREACHABLE", "ATTACH_MISMATCH"):
                        fatal.append(exc)
                        return
                    error = JobError(code=exc.code, message=exc.message)
                    job.items[index] = BatchItemResult(
                        item_key=item.item_key, status="failed", reply=None, error=error
                    )
                    await job.emit("log", {"message": f"item {item.item_key}: {exc.code}"})
                else:
                    reply = TurnReply.model_validate(
                        response.model_dump(exclude={"request_id"}, exclude_unset=True)
                    )
                    job.items[index] = BatchItemResult(
                        item_key=item.item_key, status="completed", reply=reply, error=None
                    )
                job.done += 1
                await job.progress()

        await asyncio.gather(*(run_item(i) for i in range(len(request.items))))
        if fatal:
            raise fatal[0]
        return _batch_result(job)

    # analysis

    async def _analysis(self, job: Job) -> Result:
        """Run ``hp_analysis`` in a subprocess (CT-3 section 3.4). Cancelling stops it and leaves
        no directory, even if the analysis had just completed."""
        request = job.request
        assert isinstance(request, AnalysisJob)
        analysis_id = new_analysis_id()
        root = self._settings.data_dir / "analysis"
        config = {
            "kind": request.kind,
            "roster": request.roster,
            "dataset_location": str(self._settings.data_dir / "parquet"),
            "freeze_manifest": str(self._settings.data_dir / "freeze" / "MANIFEST.json"),
            "analysis_root": str(root),
            "tau_analysis_id": request.tau_analysis_id,
        }
        try:
            await job.emit("log", {"message": f"analysis {analysis_id} ({request.kind})"})
            code, stdout, stderr = await _run_analysis(config, analysis_id)
            if code == _ANALYSIS_REFUSED:
                refusal = json.loads(stdout)
                findings = refusal["findings"]
                for finding in findings[:MAX_FINDINGS]:
                    message = f"{finding['code']} {finding['dataset']}: {finding['detail']}"
                    await job.emit("log", {"message": message})
                if len(findings) > MAX_FINDINGS:
                    more = len(findings) - MAX_FINDINGS
                    await job.emit("log", {"message": f"{more} more findings"})
                raise AnalysisRefused(refusal["code"], refusal["message"])
            if code != 0:
                log.error("analysis %s: exit code %d\n%s", analysis_id, code, stderr)
                raise ApiError("INTERNAL_ERROR", "The analysis stopped with an unexpected defect")
            job.done = 1
            await job.progress()
        except asyncio.CancelledError:
            remove_analysis(root, analysis_id)
            raise
        return AnalysisResult(type="analysis", analysis_id=analysis_id, manifest=json.loads(stdout))

    # model_verify and model_smoke

    async def _readiness(self, model_id: str, slots: int, ctx_per_slot: int) -> list[SmokeCheck]:
        try:
            async with self._runtime.slot(model_id, wait=True):
                result = await smoke.run_smoke(
                    self._runtime.client,
                    model_id,
                    slots,
                    ctx_per_slot,
                    self._settings.generate_timeout_s,
                )
        except ApiError as exc:
            detail = f"{exc.code}: {exc.message}"
            return [SmokeCheck(name="attached", passed=False, detail=detail)]
        attached = SmokeCheck(name="attached", passed=True, detail=f"{model_id} is attached")
        checks = [SmokeCheck(name=c.name, passed=c.passed, detail=c.detail) for c in result.checks]
        return [attached, *checks]

    async def _model_verify(self, job: Job) -> Result:
        request = job.request
        assert isinstance(request, ModelVerifyJob)
        path = Path(request.model_path)
        try:
            # Gigabytes: read off the event loop.
            actual = await asyncio.to_thread(sha.file_sha256, path)
            metadata = await asyncio.to_thread(gguf.read_metadata, path)
            size = path.stat().st_size
        except OSError as exc:
            raise ApiError("BAD_REQUEST", f"Cannot read the model file: {exc.strerror}") from exc
        except gguf.GgufError as exc:
            raise ApiError("BAD_REQUEST", f"Not a usable GGUF file: {exc}") from exc
        matches = actual == request.model_sha256
        if not matches:
            message = f"{sha.ModelHashMismatch.code}: SHA-256 differs from the registry"
            await job.emit("log", {"message": message})

        role: bool | None = None
        if metadata.chat_template is not None:
            try:
                role = system_role.supports_system_role(metadata.chat_template)
            except system_role.ChatTemplateError as exc:
                await job.emit("log", {"message": f"chat template: {exc}"})

        estimate = vram.estimate_vram(
            metadata,
            size,
            slots=request.slots,
            ctx_per_slot=request.ctx_per_slot,
            cache_type_k=request.cache_type_k,
            cache_type_v=request.cache_type_v,
            gpu_layers=request.gpu_layers,
        )
        readiness = await self._readiness(request.model_id, request.slots, request.ctx_per_slot)
        job.done = 1
        await job.progress()
        return ModelVerifyResult(
            type="model_verify",
            model_id=request.model_id,
            model_sha256=actual,
            sha256_matches=matches,
            metadata=GgufInfo(
                n_layers=metadata.n_layers,
                n_kv_heads=metadata.n_kv_heads,
                head_dim=metadata.head_dim,
                n_ctx_train=metadata.n_ctx_train,
                chat_template=metadata.chat_template,
            ),
            supports_system_role=role,
            vram_estimate=VramEstimate(
                weights_bytes=estimate.weights_bytes,
                kv_cache_bytes=estimate.kv_cache_bytes,
                overhead_bytes=estimate.overhead_bytes,
                total_bytes=estimate.total_bytes,
            ),
            readiness=readiness,
        )

    async def _model_smoke(self, job: Job) -> Result:
        request = job.request
        assert isinstance(request, ModelSmokeJob)
        server = self._runtime.attached
        slots, ctx = (server.slots, server.ctx_per_slot) if server else (1, 1)
        checks = await self._readiness(request.model_id, slots, ctx)
        job.done = 1
        await job.progress()
        return ModelSmokeResult(
            type="model_smoke",
            model_id=request.model_id,
            passed=all(c.passed for c in checks),
            checks=checks,
        )


async def _run_analysis(config: dict[str, Any], analysis_id: str) -> tuple[int, str, str]:
    """Exit code, stdout and stderr. When cancelled, the process has ended before this returns."""
    with tempfile.TemporaryDirectory(prefix="hp-analysis-") as folder:
        path = Path(folder) / "config.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        process = subprocess.Popen(
            [sys.executable, "-m", "hp_analysis", str(path), analysis_id],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        # Leaving the pool waits until the output closes. In a Windows virtual environment
        # python.exe is a launcher, so that is when the real process has ended.
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                out, err = await asyncio.wrap_future(pool.submit(process.communicate))
            except asyncio.CancelledError:
                process.kill()
                raise
        return process.returncode, out, err


def _batch_result(job: Job, offset: int = 0, limit: int | None = None) -> GenerateBatchResult:
    request = job.request
    assert isinstance(request, GenerateBatchJob)
    attempted = [job.items[i] for i in sorted(job.items)]
    end = len(attempted) if limit is None else min(len(attempted), offset + limit)
    return GenerateBatchResult(
        type="generate_batch",
        total_items=len(request.items),
        reported_items=len(attempted),
        offset=offset,
        next_offset=end if end < len(attempted) else None,
        items=attempted[offset:end],
    )


def result_page(job: Job, offset: int, limit: int) -> Result:
    """``BAD_REQUEST`` for an unfinished job (CT-3 section 3.4), and for a finished job that has
    no result: any other type of job that failed or was cancelled."""
    if not job.finished:
        raise ApiError("BAD_REQUEST", f"The job is {job.state}: it has no result yet")
    if isinstance(job.request, GenerateBatchJob):
        return _batch_result(job, offset, limit)
    if job.result is None:
        raise ApiError("BAD_REQUEST", f"The job is {job.state} and has no result")
    return job.result
