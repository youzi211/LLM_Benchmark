from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse

from app.api.errors import api_error
from app.evalscope_defaults import (
    DEFAULT_STRESS_DATASET,
    LOCAL_RESOLVABLE_STRESS_DATASETS,
    STRESS_DATASET_METADATA,
)
from app.intelligence.config_store import EvalScopeConfigStore
from app.intelligence.evalscope_direct import evalscope_health
from app.storage.stress_task_store import StressTaskStore
from app.stress.runner import StressRunner
from app.stress.artifacts import list_task_artifacts, resolve_task_artifact
from app.stress.schemas import StressDefaultRunRequest, StressRunRequest
from app.utils.json_sanitize import make_json_safe

router = APIRouter(prefix="/stress", tags=["stress"])


def _runner() -> StressRunner:
    return StressRunner()


@router.get("/evalscope/health")
def evalscope_stress_health():
    health = evalscope_health()
    if health.get("status") != "ok":
        raise api_error(502, "evalscope_stress_error", health.get("error") or "EvalScope package is not available")
    return health



def _effective_default_stress_dataset(datasets: dict[str, dict]) -> str | None:
    usable = {
        name: meta
        for name, meta in datasets.items()
        if not meta.get("is_local_resolvable") or meta.get("available_local")
    }
    if DEFAULT_STRESS_DATASET in usable:
        return DEFAULT_STRESS_DATASET
    if "speed_benchmark" in usable:
        return "speed_benchmark"
    return next(iter(usable), None)


def _stress_dataset_metadata(include_unavailable: bool = False) -> dict:
    """Return stress dataset metadata.

    Non-local-resolvable datasets (random, speed_benchmark) are always shown
    because they don't require downloading. Local-resolvable datasets are shown
    when the local file/directory exists in data/stress_datasets/, or also
    included as unavailable hints when ``include_unavailable=True``.
    """
    datasets_dir = Path(os.getenv("LLM_BENCHMARK_STRESS_DATASETS_DIR", "data/stress_datasets"))
    result: dict[str, dict] = {}
    for name, meta in STRESS_DATASET_METADATA.items():
        row = dict(meta)
        row["name"] = name
        row["is_default"] = name == DEFAULT_STRESS_DATASET
        available_local = False
        local_path = None
        if name in LOCAL_RESOLVABLE_STRESS_DATASETS and datasets_dir.exists():
            candidate_dir = datasets_dir / name
            if candidate_dir.is_dir():
                available_local = True
                local_path = str(candidate_dir)
            else:
                for suffix in (".json", ".jsonl"):
                    candidate_file = datasets_dir / f"{name}{suffix}"
                    if candidate_file.is_file():
                        available_local = True
                        local_path = str(candidate_file)
                        break
        row["available_local"] = available_local
        if local_path:
            row["local_path"] = local_path
        if name in LOCAL_RESOLVABLE_STRESS_DATASETS and not available_local:
            if not include_unavailable:
                continue
            expected = str(datasets_dir / name)
            row["expected_path"] = expected
            row["download_hint"] = f"请将数据集下载到服务器 {expected}（或同名 .json/.jsonl）后点击刷新检测"
        result[name] = row
    return {"total": len(result), "default_dataset": _effective_default_stress_dataset(result), "datasets": result}


@router.get("/datasets")
def stress_datasets(include_unavailable: bool = False):
    return _stress_dataset_metadata(include_unavailable=include_unavailable)


@router.post("/tasks/default")
async def submit_default_stress_task(request: StressDefaultRunRequest):
    try:
        task = await _runner().submit_default(request.model_id, request)
    except ValueError as exc:
        text = str(exc)
        if text.startswith("model_not_found:"):
            raise api_error(404, "model_not_found", f"Model config not found: {request.model_id}")
        if text.startswith("model_disabled:"):
            raise api_error(400, "model_disabled", f"Model config is disabled: {request.model_id}")
        raise api_error(400, "invalid_stress_task_request", text)
    return make_json_safe(task)


@router.post("/tasks")
async def submit_custom_stress_task(request: StressRunRequest):
    return await submit_default_stress_task(request)


@router.get("/tasks")
def list_stress_tasks(limit: int = 50):
    tasks = StressTaskStore().list(limit=limit)
    return make_json_safe([
        StressRunner.normalize_for_list(task).model_dump(mode="json", exclude={"raw_result"})
        for task in tasks
    ])


@router.post("/tasks/{task_id}/cancel")
async def cancel_stress_task(task_id: str):
    task = await _runner().cancel(task_id)
    if task is None:
        raise api_error(404, "stress_task_not_found", f"Stress task not found: {task_id}")
    return make_json_safe(task)


@router.get("/tasks/{task_id}")
async def get_stress_task(task_id: str):
    task = await _runner().refresh_status(task_id)
    if task is None:
        raise api_error(404, "stress_task_not_found", f"Stress task not found: {task_id}")
    return make_json_safe(task)


@router.get("/tasks/{task_id}/logs")
def get_stress_task_logs(task_id: str, tail: int = 80):
    payload = _runner().read_log_tail(task_id, tail=tail)
    if payload is None:
        raise api_error(404, "stress_task_not_found", f"Stress task not found: {task_id}")
    return make_json_safe(payload)


@router.get("/tasks/{task_id}/result")
async def get_stress_result(task_id: str):
    task = await _runner().fetch_result(task_id)
    if task is None:
        raise api_error(404, "stress_task_not_found", f"Stress task not found: {task_id}")
    return make_json_safe(task)


def _task_with_output(task_id: str):
    task = StressTaskStore().get(task_id)
    if task is None:
        raise api_error(404, "stress_task_not_found", f"Stress task not found: {task_id}")
    if not task.raw_output_dir:
        raise api_error(404, "stress_artifacts_not_found", f"No raw output directory for stress task: {task_id}")
    return task


@router.get("/tasks/{task_id}/raw-result")
def download_stress_raw_result(task_id: str):
    task = StressTaskStore().get(task_id)
    if task is None:
        raise api_error(404, "stress_task_not_found", f"Stress task not found: {task_id}")
    if task.raw_result is None:
        raise api_error(404, "stress_raw_result_not_found", f"No raw result for stress task: {task_id}")
    return JSONResponse(
        content=make_json_safe(task.raw_result),
        headers={"Content-Disposition": f'attachment; filename="{task_id}-raw-result.json"'},
    )


@router.get("/tasks/{task_id}/artifacts")
def list_stress_artifacts(task_id: str):
    task = _task_with_output(task_id)
    try:
        artifacts = list_task_artifacts(Path(task.raw_output_dir))
    except (FileNotFoundError, OSError):
        raise api_error(404, "stress_artifacts_not_found", f"Raw output directory not found for task: {task_id}")
    return {"task_id": task_id, "artifacts": artifacts}


@router.get("/tasks/{task_id}/artifacts/{artifact_path:path}")
def download_stress_artifact(task_id: str, artifact_path: str):
    task = _task_with_output(task_id)
    try:
        artifact = resolve_task_artifact(Path(task.raw_output_dir), artifact_path)
    except ValueError as exc:
        raise api_error(400, "invalid_stress_artifact_path", str(exc))
    except (FileNotFoundError, OSError):
        raise api_error(404, "stress_artifact_not_found", f"Artifact not found: {artifact_path}")
    return FileResponse(path=artifact, filename=artifact.name)


@router.get("/reports/{task_id}")
def get_stress_report(task_id: str):
    task = StressTaskStore().get(task_id)
    if task is None or not task.report_path:
        raise api_error(404, "stress_report_not_found", f"Stress report not found for task: {task_id}")
    path = Path(task.report_path)
    if not path.exists():
        raise api_error(404, "stress_report_not_found", f"Stress report not found for task: {task_id}")
    return FileResponse(path, media_type="text/markdown; charset=utf-8", filename=path.name)

