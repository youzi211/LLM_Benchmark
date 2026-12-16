from __future__ import annotations

from fastapi import APIRouter

from app.adapters.base import create_adapter
from app.api.errors import api_error
from app.core.models import (
    AdapterRequest,
    ModelConfig,
    ModelConfigCreate,
    ModelConfigPublic,
    ModelConfigUpdate,
    ModelTestRequest,
    ModelTestResponse,
)
from app.reports.markdown import redact_text
from app.storage.model_store import ModelStore
from app.utils.masking import mask_model_config

router = APIRouter(prefix="/models", tags=["models"])


def _store() -> ModelStore:
    return ModelStore()


@router.post("", response_model=ModelConfigPublic)
def create_model(config: ModelConfigCreate):
    try:
        return mask_model_config(_store().create(config))
    except ValueError as exc:
        if str(exc).startswith("model_id_reserved:"):
            raise api_error(409, "model_id_reserved", "模型 ID 存在历史记录，禁止复用")
        if str(exc).startswith("model_already_exists:"):
            raise api_error(400, "model_already_exists", f"Model config already exists: {config.id}")
        if str(exc).startswith("source_model_not_found:"):
            raise api_error(404, "source_model_not_found", f"Source model not found: {config.copy_api_key_from}")
        raise api_error(500, "storage_error", str(exc))


@router.post("/test", response_model=ModelTestResponse)
async def test_model_connectivity(request: ModelTestRequest):
    store = _store()
    source = store.get(request.model_id) if request.model_id else None
    if request.model_id and source is None:
        raise api_error(404, "model_not_found", f"Model config not found: {request.model_id}")
    key_source = store.get(request.copy_api_key_from) if request.copy_api_key_from else None
    if request.copy_api_key_from and key_source is None:
        raise api_error(404, "source_model_not_found", f"Source model not found: {request.copy_api_key_from}")

    protocol = request.protocol or (source.protocol if source else None)
    base_url = (request.base_url or (source.base_url if source else "")).strip()
    model_name = (request.model or (source.model if source else "")).strip()
    api_key = (
        (request.api_key or "").strip()
        or (key_source.api_key if key_source else "")
        or (source.api_key if source else "")
    )
    if not protocol or not base_url or not model_name:
        raise api_error(400, "invalid_model_test_request", "请填写协议、Base URL 和上游模型名称")
    if not api_key:
        raise api_error(400, "invalid_model_test_request", "请提供 API Key 或选择已有模型")

    temp_config = ModelConfig(
        id=request.model_id or "connectivity-probe",
        name=source.name if source else model_name,
        protocol=protocol,
        base_url=base_url,
        api_key=api_key,
        model=model_name,
        timeout_seconds=request.timeout_seconds,
    )
    try:
        adapter = create_adapter(temp_config)
        resp = await adapter.complete(AdapterRequest(prompt="Reply with OK.", max_tokens=8, temperature=0))
        raw_echo = None
        if isinstance(resp.raw, dict):
            raw_echo = resp.raw.get("model")
        preview = (resp.content or "").strip()[:120] or None
        err_text = None
        if isinstance(resp.error, dict):
            err_text = str(resp.error.get("message") or resp.error)
        elif resp.error:
            err_text = str(resp.error)
        err = redact_text(err_text) if err_text else None
        return ModelTestResponse(
            ok=resp.ok,
            latency_ms=round(resp.latency_ms, 1) if resp.latency_ms is not None else None,
            http_status=resp.http_status,
            model_echo=str(raw_echo) if raw_echo else None,
            preview=preview,
            error=err,
        )
    except Exception as exc:
        return ModelTestResponse(ok=False, error=redact_text(str(exc)))


@router.get("", response_model=list[ModelConfigPublic])
def list_models(include_archived: bool = False):
    return [mask_model_config(item) for item in _store().list(include_archived=include_archived)]


@router.get("/{model_id}", response_model=ModelConfigPublic)
def get_model(model_id: str):
    model = _store().get(model_id)
    if model is None:
        raise api_error(404, "model_not_found", f"Model config not found: {model_id}")
    return mask_model_config(model)


@router.put("/{model_id}", response_model=ModelConfigPublic)
def update_model(model_id: str, patch: ModelConfigUpdate):
    try:
        return mask_model_config(_store().update(model_id, patch))
    except KeyError:
        raise api_error(404, "model_not_found", f"Model config not found: {model_id}")
    except Exception as exc:
        raise api_error(500, "storage_error", str(exc))


@router.delete("/{model_id}")
def delete_model(model_id: str):
    try:
        deleted = _store().delete(model_id)
    except ValueError:
        raise api_error(409, "model_has_history", "模型存在评测历史，请使用归档操作")
    if not deleted:
        raise api_error(404, "model_not_found", f"Model config not found: {model_id}")
    return {"deleted": True}


@router.post("/{model_id}/archive", response_model=ModelConfigPublic)
def archive_model(model_id: str):
    from app.intelligence.config_store import EvalScopeConfigStore
    from app.suites.store import SuiteScheduleStore
    import os
    store = _store()
    references = []
    if store.get_analysis_model_id() == model_id:
        references.append("analysis_model_id")
    if EvalScopeConfigStore().load().judge_model_config_id == model_id:
        references.append("judge_model_config_id")
    if os.getenv("LLM_BENCHMARK_EVALSCOPE_JUDGE_MODEL_CONFIG_ID") == model_id:
        references.append("environment_judge")
    references.extend(s.schedule_id for s in SuiteScheduleStore().list(limit=None) if s.enabled and s.model_id == model_id)
    if references:
        raise api_error(409, "model_in_use", "请先解除默认模型或定时任务引用", {"references": references})
    try:
        return mask_model_config(store.archive(model_id))
    except KeyError:
        raise api_error(404, "model_not_found", "模型不存在")


@router.post("/{model_id}/restore", response_model=ModelConfigPublic)
def restore_model(model_id: str):
    try:
        return mask_model_config(_store().archive(model_id, restore=True))
    except KeyError:
        raise api_error(404, "model_not_found", "模型不存在")
