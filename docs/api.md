# API 接口文档

> 本文档是项目的一部分。后续新增、删除或修改接口时，必须同步更新本文档和 `README.md` 中的文档入口。

## 1. 基本约定

- 服务框架：FastAPI。
- 默认本地地址：`http://127.0.0.1:8020`。
- 所有业务接口前缀：`/api`。
- 当前不做平台鉴权；上游模型 API Key 仅保存在本地 `data/models.json`，不要提交。
- 请求与响应默认使用 JSON；报告下载接口返回 Markdown 文件。
- 时间字段使用 ISO 8601 字符串，通常带 UTC 时区。
- 本服务只采集评测数据和生成报告，不输出“上线通过 / 失败”的自动判定。

### 1.1 可视化控制台

主服务只提供 `/api/*` JSON 接口，不挂载任何页面（`GET /`、`GET /ui/` 均返回 404）。Web 控制台源码在 `frontend/`（Vue 3 + Vite），本地用 `npm run dev` 启动在 5174 端口，通过 vite 代理访问 8020 的 `/api`。

- 控制台主界面按三条评测线组织：基础评测、压测评测、能力评测。三条线共用顶部的已保存模型选择器（`GET /api/models`）。
- 基础评测页调用 `POST /api/tasks/run-async` 提交后台任务，轮询 `GET /api/tasks/{task_id}` 获取进度，并通过 `POST /api/tasks/{task_id}/cancel` 取消运行中的任务；任务列表和报告分别使用 `GET /api/tasks`、`GET /api/reports/{task_id}`。
- 压测评测页调用 `GET /api/stress/evalscope/health`、`POST /api/stress/tasks/default`、`GET /api/stress/tasks`、`GET /api/stress/tasks/{task_id}`、`GET /api/stress/tasks/{task_id}/result`、`POST /api/stress/tasks/{task_id}/cancel`、`GET /api/stress/tasks/{task_id}/raw-result`、`GET /api/stress/tasks/{task_id}/artifacts`、`GET /api/stress/tasks/{task_id}/artifacts/{artifact_path}` 和 `GET /api/stress/reports/{task_id}`。
- 能力评测页调用 `GET /api/intelligence/evalscope/health`、`GET /api/intelligence/evalscope/config`、`PUT /api/intelligence/evalscope/config`、`GET /api/intelligence/evalscope/judge-config`、`GET /api/intelligence/evalscope/judge-health`、`GET /api/intelligence/evalscope/sandbox-health`、`GET /api/intelligence/datasets`、`POST /api/intelligence/tasks/default`、`POST /api/intelligence/tasks`、`GET /api/intelligence/tasks`、`GET /api/intelligence/tasks/{task_id}`、`GET /api/intelligence/tasks/{task_id}/progress`、`GET /api/intelligence/tasks/{task_id}/result`、`POST /api/intelligence/tasks/{task_id}/cancel` 和 `GET /api/intelligence/reports/{task_id}`；数据集元信息会展示描述、本地可用状态、本地路径、本地 subset 列表和当前配置的 `subset_list`。
- 一键完整评测和定时任务作为辅助入口保留，分别调用 `/api/suites/default`、`/api/suites/quick`、`/api/suites`、`/api/suites/{suite_id}/report`、`/api/suites/{suite_id}/cancel` 以及 `/api/suites/schedules*`。
- 控制台不在浏览器 localStorage 中保存 API Key；临时模型完整评测仍遵循 `/api/suites/quick` 的安全边界，即不把传入 Key 写入 `data/models.json`、suite JSON 或报告。定时任务使用已保存模型配置。
- 控制台前端通过 `vite.config.ts` 中的 `/api` 代理访问 8020 端口，接口契约与本文一致。

## 2. 通用错误格式

当接口返回错误时，响应体统一为：

```json
{
  "error": {
    "code": "error_code",
    "message": "错误说明",
    "details": {}
  }
}
```

常见 HTTP 状态码：

| 状态码 | 含义 |
|---|---|
| `400` | 请求参数不合法，例如重复模型 ID、非法计划 ID、非法指标 ID。 |
| `404` | 资源不存在，例如模型、任务或报告不存在。 |
| `500` | 本地存储或服务内部异常。 |

## 3. 数据模型

### 3.1 ModelConfigCreate / ModelConfig

模型配置用于描述一个待评测模型接口或报告分析模型。

| 字段 | 类型 | 必填 | 说明 |
|---|---:|---:|---|
| `id` | string | 是 | 本地模型配置 ID。只允许字母、数字、下划线、点和短横线，最大 128 字符。 |
| `name` | string | 是 | 面向人的模型配置名称。 |
| `protocol` | string | 是 | 接口协议。可选：`chat_completions`、`responses`。 |
| `base_url` | string | 是 | 上游 OpenAI 兼容服务根地址，例如 `https://example.com/v1`。保存时会去掉末尾 `/`。 |
| `api_key` | string | 是 | 上游接口密钥。API 响应会脱敏，本地 `data/models.json` 明文保存。 |
| `model` | string | 是 | 传给上游接口的 `model` 名称。 |
| `timeout_seconds` | integer | 否 | 单次请求超时秒数，范围 1-600，默认 60。 |
| `enabled` | boolean | 否 | 是否启用该配置，默认 `true`。禁用后不可执行评测。 |
| `declared_context_tokens` | integer/null | 否 | 声明上下文长度；为空时跳过上下文长度指标。 |
| `declared_max_output_tokens` | integer/null | 否 | 声明最大输出长度；为空时输出长度指标使用默认 1024。 |
| `concurrency_levels` | integer[] | 否 | 并发评测档位，默认 `[1, 5, 10, 20]`，每个值范围 1-200，会去重排序。 |
| `created_at` | datetime | 响应 | 创建时间。 |
| `updated_at` | datetime | 响应 | 更新时间。 |

API 响应中的 `api_key` 会被脱敏，例如：

```json
{
  "api_key": "te...key"
}
```

### 3.2 ModelConfigUpdate

更新模型配置时所有字段均为可选，但不允许通过该接口修改 `id`、`created_at`。

可更新字段：

```text
name, protocol, base_url, api_key, model, timeout_seconds,
enabled, declared_context_tokens, declared_max_output_tokens, concurrency_levels
```

### 3.3 RunTaskRequest

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---:|---:|---:|---|
| `model_id` | string | 是 | 无 | 要评测的本地模型配置 ID。 |
| `plan_id` | string | 否 | `gateway_acceptance_v1` | 评测计划 ID。`gateway_baseline_v1` 为兼容旧名，指标集合相同。 |
| `metric_ids` | string[]/null | 否 | `null` | 指定只执行某些指标；为空时执行计划内全部指标。 |

### 3.4 TaskResult

任务接口返回结构化评测结果，并在本地 `data/tasks/` 持久化。

| 字段 | 类型 | 说明 |
|---|---:|---|
| `task_id` | string | 任务 ID，例如 `task_yyyymmddhhmmss_xxxxxxxx`。 |
| `job_id` | string/null | 异步执行对应的后台任务 ID。 |
| `status` | string | 任务状态：`queued`、`running`、`completed`、`error` 或 `interrupted`。 |
| `model_id` | string | 本地模型配置 ID。 |
| `model_config_name` | string/null | 模型配置名称。 |
| `upstream_model_name` | string/null | 传给上游接口的 `model` 名称。 |
| `protocol` | string/null | 模型协议。 |
| `plan_id` | string | 评测计划 ID。 |
| `metric_ids` | string[] | 本次请求解析后的指标列表。 |
| `started_at` | datetime | 开始时间。 |
| `finished_at` | datetime/null | 结束时间。 |
| `duration_ms` | number/null | 任务总耗时毫秒。 |
| `results` | MetricResult[] | 各指标结果。 |
| `report_path` | string/null | 本地 Markdown 报告路径。 |
| `analysis_model_id` | string/null | 本次报告分析模型 ID。 |
| `analysis` | object/null | LLM 报告分析结构化结果。 |
| `error` | object/null | 任务级错误。 |

### 3.5 MetricResult

| 字段 | 类型 | 说明 |
|---|---:|---|
| `metric_id` | string | 指标 ID。 |
| `metric_name` | string/null | 指标中文名。 |
| `status` | string | `completed`、`error`、`skipped`。 |
| `summary` | string | 指标摘要。 |
| `observations` | object | 观测数据。不同指标字段不同，详见 `docs/metric-test-methods.md`。 |
| `errors` | object[] | 错误列表。 |

缓存能力指标 `cache_behavior` 会在 `observations` 中返回三轮冷/热请求明细、缓存字段路径、cached tokens、命中轮次和延迟变化；具体字段以 `docs/metric-test-methods.md` 为准。

## 4. 健康检查

### GET `/health`

检查服务进程是否可访问。

#### 请求

无请求参数。

#### 响应示例

```json
{
  "status": "ok"
}
```

### GET `/api/health`

返回控制台使用的整体健康快照，包括运行时长、模型配置数量、EvalScope 数据集目录就绪状态和调度器状态；该接口不调用外部模型，适合高频轮询。

## 5. 模型配置接口

### POST `/api/models`

创建一个模型配置。

#### 请求示例

```json
{
  "id": "demo-chat",
  "name": "Demo Chat",
  "protocol": "chat_completions",
  "base_url": "http://127.0.0.1:9001/v1",
  "api_key": "<your-api-key>",
  "model": "demo-model",
  "timeout_seconds": 60,
  "enabled": true,
  "declared_context_tokens": 8192,
  "declared_max_output_tokens": 1024,
  "concurrency_levels": [1, 2]
}
```

#### 成功响应

`200 OK`，返回脱敏后的 `ModelConfigPublic`。

```json
{
  "id": "demo-chat",
  "name": "Demo Chat",
  "protocol": "chat_completions",
  "base_url": "http://127.0.0.1:9001/v1",
  "api_key": "<m...y>",
  "model": "demo-model",
  "timeout_seconds": 60,
  "enabled": true,
  "declared_context_tokens": 8192,
  "declared_max_output_tokens": 1024,
  "concurrency_levels": [1, 2],
  "created_at": "2026-08-05T00:00:00Z",
  "updated_at": "2026-08-05T00:00:00Z"
}
```

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `400` | `model_already_exists` | `id` 已存在。 |
| `404` | `source_model_not_found` | `copy_api_key_from` 指定的源模型不存在。 |
| `422` | FastAPI 参数校验错误 | 请求体字段缺失或格式不合法。 |
| `500` | `storage_error` | 本地存储异常。 |

> 创建时可选传 `copy_api_key_from`（已有模型 ID），当 `api_key` 留空时自动复用源模型的 API Key，便于同模型多节点快速克隆。

### POST `/api/models/test`

使用表单临时参数或已有模型配置（`model_id` / `copy_api_key_from`）发送一条最小请求（`max_tokens=8`）验证上游模型连通性，返回 `ok`、`latency_ms`、`http_status`、`model_echo`、`preview` 与脱敏后的 `error`。

### GET `/api/models`

获取所有模型配置。

#### 请求

无请求参数。

#### 成功响应

`200 OK`，返回 `ModelConfigPublic[]`。

```json
[
  {
    "id": "demo-chat",
    "name": "Demo Chat",
    "protocol": "chat_completions",
    "base_url": "http://127.0.0.1:9001/v1",
    "api_key": "<m...y>",
    "model": "demo-model",
    "timeout_seconds": 60,
    "enabled": true,
    "declared_context_tokens": 8192,
    "declared_max_output_tokens": 1024,
    "concurrency_levels": [1, 2],
    "created_at": "2026-08-05T00:00:00Z",
    "updated_at": "2026-08-05T00:00:00Z"
  }
]
```

### GET `/api/models/{model_id}`

获取单个模型配置。

#### 路径参数

| 参数 | 类型 | 说明 |
|---|---:|---|
| `model_id` | string | 本地模型配置 ID。 |

#### 成功响应

`200 OK`，返回 `ModelConfigPublic`。

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `model_not_found` | 模型配置不存在。 |

### PUT `/api/models/{model_id}`

更新模型配置。

#### 路径参数

| 参数 | 类型 | 说明 |
|---|---:|---|
| `model_id` | string | 本地模型配置 ID。 |

#### 请求示例

```json
{
  "name": "Demo Chat Updated",
  "timeout_seconds": 120,
  "declared_context_tokens": 128000,
  "concurrency_levels": [1, 5, 10]
}
```

#### 成功响应

`200 OK`，返回更新后的 `ModelConfigPublic`。

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `model_not_found` | 模型配置不存在。 |
| `422` | FastAPI 参数校验错误 | 字段类型或范围不合法。 |
| `500` | `storage_error` | 本地存储异常。 |

### DELETE `/api/models/{model_id}`

删除模型配置。

如果删除的是当前 `analysis_model_id` 指向的报告分析模型，`analysis_model_id` 会被清空。

#### 路径参数

| 参数 | 类型 | 说明 |
|---|---:|---|
| `model_id` | string | 本地模型配置 ID。 |

#### 成功响应

```json
{
  "deleted": true
}
```

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `model_not_found` | 模型配置不存在。 |

## 6. 指标与计划接口

### GET `/api/metrics`

获取当前服务支持的全部指标。

#### 成功响应

`200 OK`，返回 `MetricInfo[]`。

```json
[
  {
    "id": "connectivity",
    "priority": "P0",
    "name": "连通性",
    "description": "检查模型接口是否可访问、响应是否为可解析 JSON、是否返回有效内容、finish_reason 和 usage 等基础字段。",
    "default_in_gateway_baseline_v1": true
  }
]
```

### GET `/api/plans`

获取当前服务支持的评测计划。

#### 成功响应

`200 OK`，返回 `PlanInfo[]`。

```json
[
  {
    "id": "gateway_acceptance_v1",
    "name": "模型网关接入验收 V1",
    "description": "收缩后的默认自研指标计划：只做网关链路、协议兼容、错误结构、usage、长度与缓存 smoke；正式能力评测和正式性能压测交给 EvalScope。",
    "metric_ids": [
      "connectivity",
      "latency_breakdown",
      "context_length",
      "output_length",
      "error_handling",
      "token_usage_accuracy",
      "cache_behavior",
      "stream_spec"
    ]
  },
  {
    "id": "gateway_baseline_v1",
    "name": "模型网关接入验收 V1（兼容旧名）",
    "description": "兼容旧 plan_id；不再包含并发/限流正式压测，正式性能结果请使用 EvalScope stress。",
    "metric_ids": [
      "connectivity",
      "latency_breakdown",
      "context_length",
      "output_length",
      "error_handling",
      "token_usage_accuracy",
      "cache_behavior",
      "stream_spec"
    ]
  }
]
```

`concurrency` 与 `rate_limit` 仍会出现在 `/api/metrics`，可通过 `metric_ids` 显式运行，但不再属于默认计划；正式并发、吞吐、延迟分位数和限流/容量边界请使用 `/api/stress/*`。

### GET `/api/plans/{plan_id}`

获取单个评测计划。

#### 路径参数

| 参数 | 类型 | 说明 |
|---|---:|---|
| `plan_id` | string | 评测计划 ID。 |

#### 成功响应

`200 OK`，返回 `PlanInfo`。

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `plan_not_found` | 计划不存在。 |

## 7. 任务接口

### POST `/api/tasks/run`

同步执行一次模型评测。接口会在评测完成后返回完整 `TaskResult`，并同时落库保存任务历史与 Markdown 报告。

#### 请求示例：执行默认计划

```json
{
  "model_id": "demo-chat",
  "plan_id": "gateway_acceptance_v1"
}
```

#### 请求示例：只执行部分指标

```json
{
  "model_id": "demo-chat",
  "plan_id": "gateway_acceptance_v1",
  "metric_ids": ["connectivity", "stream_spec"]
}
```

#### 执行流程

1. 校验 `plan_id` 和 `metric_ids`。
2. 读取模型配置。
3. 校验模型是否存在、是否启用、协议是否支持。
4. 按指标顺序执行探测。
5. 构建报告事实包。
6. 如配置了报告分析模型，调用固定模型生成结构化分析。
7. 生成 Markdown 报告。
8. 保存 `TaskResult` 到 `data/tasks/`。
9. 返回完整 `TaskResult`。

#### 成功响应

`200 OK`，返回 `TaskResult`。

#### 任务级错误响应与任务内错误

部分错误会作为接口错误返回，例如非法计划或非法指标；部分错误会作为 `TaskResult.status = "error"` 返回，例如模型不存在、模型禁用、协议不支持。

| 场景 | HTTP 状态码 | 返回形式 |
|---|---:|---|
| `plan_id` 不存在 | `400` | `error.code = invalid_task_request` |
| `metric_ids` 包含未知指标 | `400` | `error.code = invalid_metric` |
| 模型配置不存在 | `200` | `TaskResult.status = error`，`error.code = model_not_found` |
| 模型配置禁用 | `200` | `TaskResult.status = error`，`error.code = model_disabled` |
| 协议不支持 | `200` | `TaskResult.status = error`，`error.code = invalid_protocol` |
| 单个指标失败 | `200` | `TaskResult.status = completed`，对应 `MetricResult.status = error` |
| 报告分析模型失败 | `200` | `TaskResult.status` 不受影响，`analysis.analysis_status = error` |

### POST `/api/tasks/run-async`

异步提交一次基础评测。请求体与 `RunTaskRequest` 相同。接口先持久化 `queued` 状态的 `TaskResult` 和后台 Job，再立即返回；前端应轮询 `GET /api/tasks/{task_id}` 获取任务进度和最终状态。

#### 请求示例

```json
{
  "model_id": "demo-chat",
  "plan_id": "gateway_acceptance_v1",
  "metric_ids": ["connectivity", "token_usage_accuracy"]
}
```

#### 成功响应

`202 Accepted`

```json
{
  "task_id": "task_20261029065532_005bbb51",
  "job_id": "job_20261029065532_1234abcd",
  "status": "queued"
}
```

非法计划或指标仍会在提交阶段返回 `400`。模型不存在、模型禁用、协议不支持等业务错误会写入任务结果，最终通过任务详情读取。

### POST `/api/tasks/{task_id}/cancel`

取消排队中或运行中的基础评测任务。接口会取消后台 Job，并把任务状态更新为 `interrupted`；已经结束的任务保持原状态并直接返回。任务不存在时返回 `404 task_not_found`。

### GET `/api/tasks`

获取历史任务列表，按 `started_at` 倒序返回。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|---|---:|---:|---|
| `limit` | integer | `100` | 返回条数上限。当前未额外限制范围，建议调用方传入合理值。 |

#### 请求示例

```http
GET /api/tasks?limit=20
```

#### 成功响应

`200 OK`，返回任务摘要数组；摘要不包含体积较大的 `results` 和 `analysis`，指标明细与报告分析通过 `GET /api/tasks/{task_id}` 获取。

### GET `/api/tasks/{task_id}`

获取单个历史任务。

#### 路径参数

| 参数 | 类型 | 说明 |
|---|---:|---|
| `task_id` | string | 任务 ID。 |

#### 成功响应

`200 OK`，返回 `TaskResult`。

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `task_not_found` | 任务不存在。 |

## 8. 报告接口

### GET `/api/reports/{task_id}`

下载某次评测生成的 Markdown 报告。

#### 路径参数

| 参数 | 类型 | 说明 |
|---|---:|---|
| `task_id` | string | 任务 ID。 |

#### 成功响应

- 状态码：`200 OK`
- `Content-Type`: `text/markdown; charset=utf-8`
- 文件名：`{task_id}.md`

#### 错误

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `report_not_found` | 任务不存在、任务无报告路径或报告文件不存在。 |

## 9. 报告分析模型配置

当前没有专门的 API 管理 `analysis_model_id`；它保存在 `data/models.json` 顶层。示例：

```json
{
  "analysis_model_id": "report-analyzer",
  "models": [
    {
      "id": "report-analyzer",
      "name": "报告分析模型",
      "protocol": "chat_completions",
      "base_url": "https://analysis.example.com/v1",
      "api_key": "<your-api-key>",
      "model": "report-analysis-model",
      "timeout_seconds": 60,
      "enabled": true,
      "declared_context_tokens": null,
      "declared_max_output_tokens": null,
      "concurrency_levels": [1]
    }
  ]
}
```

行为说明：

- `analysis_model_id` 未配置：评测正常完成，报告显示分析跳过。
- 分析模型不存在：评测正常完成，报告显示分析错误。
- 分析模型调用异常、返回非成功响应、返回非 JSON、字段校验失败：评测正常完成，报告显示分析错误。
- 报告分析只生成辅助摘要，不改变指标和任务原始事实。

## 10. 智力评测接口（EvalScope）

智力评测用于调用 EvalScope Python package 执行公开数据集能力测试。当前执行模式为 `in_process`：主服务直接 `import evalscope` 并调用 `evalscope.run_task(TaskConfig)`，不再代理到外部 EvalScope HTTP 包装服务。`data/evalscope.json` 是可选覆盖文件；默认不创建也会使用 `data/evalscope_datasets` 和 `outputs/evalscope`。代码执行类数据集（`humaneval`、`humaneval_plus`、`mbpp`、`mbpp_plus`、`live_code_bench`）需要配置 EvalScope sandbox 才能评分；未配置时会在任务执行阶段返回 `sandbox_required:<dataset>`，避免只生成预测却没有分数。FastAPI 主服务启动时不会在 `app.main` 中自动启动 sandbox；必须提前独立启动 `ms-enclave server` 或其他 EvalScope sandbox manager，或在同机验证时使用 `scripts/start_all.*` 的显式 sandbox 选项。EvalScope 的 `limit` 对多 subset 数据集按 subset 生效，本系统默认对 `live_code_bench` 注入 `dataset_args.live_code_bench.subset_list=["release_latest"]`，避免定时任务的 `intelligence_limit` 被多 subset 放大。

### 10.0 可选 sandbox 配置

远程 sandbox 推荐配置示例。该配置只告诉主服务连接哪个 sandbox manager；不会让 FastAPI 主服务自动拉起 sandbox 进程：

```json
{
  "datasets_dir": "data/evalscope_datasets",
  "outputs_dir": "outputs/evalscope",
  "sandbox_enabled": true,
  "sandbox_type": "docker",
  "sandbox_manager_config": {
    "base_url": "http://sandbox-host:1234"
  }
}
```

`base_url` 指向已经独立运行的 `ms-enclave server --host 0.0.0.0 --port 1234` 内网地址。该配置不保存模型密钥；模型和 Judge 密钥仍只来自 `data/models.json` 的模型配置。服务端读取 `sandbox_enabled`、`sandbox_type`、`sandbox_manager_config` 以兼容已有本地配置，构造 EvalScope `TaskConfig` 时会转换为官方推荐的 `sandbox={"enabled": true, "engine": "docker", "manager_config": {...}}`。

### 10.1 辅助查询接口

#### GET `/api/intelligence/evalscope/health`

检查当前 Python 环境是否可 import EvalScope。成功示例：

```json
{
  "status": "ok",
  "mode": "in_process",
  "evalscope_version": "1.14.1"
}
```

EvalScope 未安装或导入失败时返回 `502 evalscope_error`。

#### GET `/api/intelligence/evalscope/judge-config`

检查本地 Judge 配置是否完整。默认 Judge 来自 `data/models.json` 顶层 `analysis_model_id`；可选 `data/evalscope.json` 只允许用 `judge_model_config_id` 覆盖模型配置 ID。响应不会返回 API Key 明文。


#### GET `/api/intelligence/evalscope/config`

读取当前 EvalScope 本地配置。响应包含 `datasets_dir`、`outputs_dir`、`agent_runtime_dir`、`agent_bridge_host`、`judge_model_config_id`、`judge_generation_config`、`judge_worker_num`、`dataset_args`、`sandbox_enabled`、`sandbox_type` 和 `sandbox_manager_config`。`sandbox_manager_config` 中的 `api_key`、`token`、`password` 等敏感字段会被脱敏，不返回明文。

#### PUT `/api/intelligence/evalscope/config`

保存 EvalScope 本地配置到 `data/evalscope.json`。常用字段：

| 字段 | 类型 | 说明 |
|---|---:|---|
| `judge_model_config_id` | string/null | LLM-as-Judge 使用的已保存模型配置 ID；为空时回退到 `data/models.json` 顶层 `analysis_model_id`。 |
| `judge_generation_config` | object | Judge 生成参数，例如 `temperature`、`max_tokens`。 |
| `judge_worker_num` | integer | Judge 数据集的兼容并发设置，范围 1-128；映射到原生 eval_batch_size，同时影响推理与 Judge，任务显式值优先。 |
| `agent_runtime_dir` | string/null | OpenCode 与 DeepSeek Harness 的便携运行时目录；默认 `data/agent_runtime`，也可用环境变量 `LLM_BENCHMARK_AGENT_RUNTIME_DIR` 设置。 |
| `agent_bridge_host` | string/null | Agent 容器访问主机模型代理的地址；默认自动读取 Docker `bridge` 网关，也可用环境变量 `LLM_BENCHMARK_AGENT_BRIDGE_HOST` 设置。 |
| `sandbox_enabled` | boolean | 是否启用 EvalScope 代码执行 sandbox。 |
| `sandbox_type` | string | sandbox engine，默认 `docker`。 |
| `sandbox_manager_config` | object | 透传给 EvalScope sandbox manager 的配置，例如 `{ "base_url": "http://10.182.17.2:1234" }`。 |
| `sandbox_default_config` | object | 容器资源配置，可设置 `memory_limit`、`cpu_limit`、`platform`、`network_enabled`，传给 EvalScope 的 `sandbox.default_config`。 |

#### GET `/api/intelligence/evalscope/sandbox-health`

对当前 sandbox 配置做存活检查。`sandbox_enabled=false` 时返回 `status: disabled`；配置了 `sandbox_manager_config.base_url` / `url` / `endpoint` 时会优先请求远端 `/health`，并回退检查 `/sandboxes`，只有 2xx 响应才判定 `status: ok`；没有远端地址且 `sandbox_type=docker` 时检查本机 `docker info`。可传 `deep=true` 执行更严格的远端 smoke：创建一个短生命周期 sandbox，执行 `echo LLM_BENCHMARK_SANDBOX_OK`，再删除 sandbox；前端“测试 Sandbox”按钮默认使用该深度检查。

#### GET `/api/intelligence/evalscope/judge-health`

解析当前 Judge 模型配置并发送一次极小的非流式请求，验证 LLM-as-Judge 模型是否可用。未配置时返回 `status: missing`；请求失败时返回 `status: error` 和脱敏错误信息。

#### GET `/api/intelligence/evalscope/tasks`

兼容旧入口，返回本系统本地归档的智力评测任务列表，响应包含 `mode: in_process`。

#### GET `/api/intelligence/datasets`

列出本系统内置的 EvalScope 数据集元数据和默认数据集组合。注意：该接口表示“支持”，不代表本地已下载。

#### GET `/api/intelligence/datasets/local`

扫描可选 `data/evalscope.json` 中的 `datasets_dir`，未配置时扫描默认 `data/evalscope_datasets`，列出本地已下载、可直接评测的数据集。自定义评测前建议先调用该接口确认数据集可用。

### 10.2 IntelligenceDefaultRunRequest

| 字段 | 类型 | 必填 | 说明 |
|---|---:|---:|---|
| `model_id` | string | 是 | 本系统 `data/models.json` 中的模型配置 ID。 |

### 10.3 IntelligenceRunRequest

| 字段 | 类型 | 必填 | 说明 |
|---|---:|---:|---|
| `model_id` | string | 是 | 本系统模型配置 ID。 |
| `datasets` | string[] | 是 | EvalScope 数据集 ID，例如 `gsm8k`、`humaneval`。 |
| `limit` | integer/null | 否 | 每个数据集采样数量；为空时由 EvalScope 执行默认/全量逻辑。 |
| `eval_batch_size` | integer/null | 否 | EvalScope 并发评测批量大小。 |
| `generation_config` | object/null | 否 | 传给 EvalScope 的生成参数，例如 `temperature`、`max_tokens`。 |

### 10.4 IntelligenceTask

| 字段 | 类型 | 说明 |
|---|---:|---|
| `task_id` | string | 本系统智力评测任务 ID，例如 `intel_task_yyyymmddhhmmss_xxxxxxxx`。 |
| `evalscope_task_id` | string/null | 兼容字段；当前通常等于本系统任务 ID 或 EvalScope 原始结果中的任务 ID。 |
| `model_id` | string | 本系统模型配置 ID。 |
| `model_config_name` | string/null | 模型配置名称。 |
| `upstream_model_name` | string/null | 传给 EvalScope 的被测模型名，来自 `ModelConfig.model`。 |
| `evalscope_base_url` | string | 兼容字段；当前固定为 `in-process`，表示主服务内直接调用 EvalScope。 |
| `datasets` | string[] | 本次评测数据集。 |
| `status` | string | `pending`、`running`、`completed`、`failed`、`interrupted`。 |
| `progress` | string/null | 本地进度文本，例如当前数据集、样本完成数和整体百分比。 |
| `progress_detail` | object/null | EvalScope `progress.json` 汇总后的结构化进度，包含 `current_dataset`、`dataset_index`、`dataset_total`、`processed_count`、`total_count`、`percent`、`overall_percent` 和各已启动数据集进度。样本计数对应当前数据集，任务结束时保留最后上报值；历史任务顶层计数缺失时，页面使用匹配 `current_dataset` 的数据集进度，不按样本限制推算。 |
| `report_path` | string/null | 本地 Markdown 报告路径。 |
| `normalized_result` | object/null | 精简标准化结果，只包含数据集分数、能力维度汇总、状态和错误摘要；不嵌入完整 `report_table`、metrics 或原始报告。能力维度只展示数据集数和已评分数，不计算跨数据集平均分；保留兼容字段 `average_score: null` 不代表数据集没有分数。 |
| `raw_result` | object/null | 任务级完整 EvalScope 业务结果归档；大字段只保留这一份，详情通过结果 API 获取。 |
| `raw_output_dir` | string/null | EvalScope 原始输出目录定位；用于排查和获取原始产物。 |
| `error` | object/null | 脱敏后的任务错误。 |

### 10.5 提交默认智力评测

#### POST `/api/intelligence/tasks/default`

提交默认数据集组合。服务会读取模型配置并映射到 EvalScope `TaskConfig`：

| 本系统字段 | EvalScope 字段 |
|---|---|
| `ModelConfig.model` | `model` |
| `ModelConfig.base_url` + `protocol` | `api_url`，自动拼接 `/chat/completions` 或 `/responses` |
| `ModelConfig.api_key` | `api_key`，仅运行时使用，不写入本地任务配置或报告 |
| `analysis_model_id` 指向的模型配置 | 默认 Judge；仅在本次数据集需要 LLM Judge 时传给 EvalScope `judge_model_args` |

请求示例：

```json
{
  "model_id": "demo-chat"
}
```

成功响应：`200 OK`，返回 `IntelligenceTask`。模型不存在返回 `404 model_not_found`；模型禁用返回 `400 model_disabled`；包含 Judge 数据集但没有可用 Judge 时返回 `400 judge_required`；参数错误返回 `400 invalid_intelligence_task_request`。

### 10.6 提交自定义智力评测

#### POST `/api/intelligence/tasks`

提交指定数据集的 EvalScope 评测。

请求示例：

```json
{
  "model_id": "demo-chat",
  "datasets": ["gsm8k", "humaneval"],
  "limit": 100,
  "eval_batch_size": 10,
  "generation_config": {
    "temperature": 0.0,
    "max_tokens": 8192
  }
}
```

成功响应：`200 OK`，返回 `IntelligenceTask`。若 `datasets` 包含 `simple_qa`、`alpaca_eval`、`arena_hard` 等需要 LLM Judge 的数据集，服务会先解析默认 Judge；没有可用 Judge 时返回 `400 judge_required`，不会启动 EvalScope。

Agent 评测通过可选 `agent` 字段人工触发，例如 `{"framework": "opencode", "timeout": 1800}`；`framework` 也可为 `deepseek-harness`。Agent 数据集 ID 为 `swe_bench_verified_mini_agentic`、`swe_bench_pro_v2` 和 `terminal_bench_v4`。后两者使用 Harbor 任务容器和本地任务目录；Pro V2 会把 Agent 生成的补丁应用到全新官方任务镜像后再运行 verifier。运行前需准备 EvalScope、Harbor、Docker、对应任务镜像以及 `agent_runtime_dir` 下的便携 Node/OpenCode/DeepSeek Harness 运行时。该入口不会自动安装运行时或镜像；任务容器需要能访问主机模型代理。Terminal-Bench 与 Pro V2 可通过 `dataset_args.<数据集 ID>.extra_params.task_names` 限定任务；网络受限环境可用 `dataset_args.<数据集 ID>.extra_params.docker_registry_mirror` 指定镜像仓库前缀，原任务中的镜像标签与 digest 会在运行时保留。SWE-bench Pro V2 的 `subset_list` 支持 `default`（642 项）和 `hard`（51 项）。

Agent 请求示例：

```json
{
  "model_id": "demo-chat",
  "datasets": ["terminal_bench_v4"],
  "limit": 1,
  "eval_batch_size": 1,
  "agent": {
    "framework": "opencode",
    "timeout": 1800
  }
}
```

该入口不会改变默认或定时评测的数据集组合。若 Agent 运行时或对应数据集未就绪，任务会失败并在错误信息中记录缺失项。

### 10.7 查询本地智力评测任务

#### GET `/api/intelligence/tasks`

列出本系统保存的智力评测任务，按创建时间和任务 ID 倒序排列。查询参数：

| 参数 | 类型 | 默认值 | 说明 |
|---|---:|---:|---|
| `limit` | integer | `50` | 最大返回数量。 |

列表返回轻量任务摘要，不包含 `raw_result` 和 `normalized_result`；完整结果通过 `GET /api/intelligence/tasks/{task_id}/result` 获取。

#### GET `/api/intelligence/tasks/{task_id}`

读取本地任务。运行中任务会尝试读取 EvalScope 输出目录下的 `progress.json` 并刷新 `progress` / `progress_detail`；任务不存在返回 `404 intelligence_task_not_found`。

#### GET `/api/intelligence/tasks/{task_id}/progress`

读取本地能力评测任务的轻量进度快照，返回 `task_id`、`status`、`progress`、`progress_detail` 和 `updated_at`。该接口同样会从 EvalScope `progress.json` 刷新进度；任务不存在返回 `404 intelligence_task_not_found`。

#### POST `/api/intelligence/tasks/{task_id}/cancel`

请求取消单个智力评测任务。接口会立即把非终态任务标记为 `interrupted` 并取消后台 Job 的等待；由于 EvalScope 以 in-process 同步函数在线程池内运行，底层执行线程会 best-effort 放弃等待但可能继续自然结束，服务不会重启，也不会删除正在写入的输出目录。任务不存在返回 `404 intelligence_task_not_found`。

#### GET `/api/intelligence/tasks/{task_id}/result`

读取本地任务结果。若任务已结束但报告尚未生成，服务会补写 Markdown 报告并返回更新后的 `IntelligenceTask`。终态任务的完整 EvalScope 业务结果位于任务级 `raw_result`，`raw_output_dir` 提供原始输出目录定位；`normalized_result` 只用于页面、总览和摘要展示。

### 10.8 下载智力评测报告

#### GET `/api/intelligence/reports/{task_id}`

下载智力评测 Markdown 报告。报告包含“一眼看懂”、任务概览、Judge 状态提示、数据集分数表、能力维度汇总和“原始结果定位”章节；报告不再嵌入完整 `report_table` 或 JSON 附录，详情请通过任务结果 API 和 `raw_output_dir` 获取。

错误：

| 状态码 | `error.code` | 场景 |
|---|---|---|
| `404` | `intelligence_report_not_found` | 任务不存在、任务还未生成报告或报告文件不存在。 |

## 11. EvalScope 压测接口（Stress）

压测能力用于把本系统的模型配置交给 EvalScope `perf` 执行，当前执行模式同样为 `in_process`：主服务直接构造 `evalscope.perf.arguments.Arguments` 并调用 `evalscope.perf.main.run_perf_benchmark`。本系统负责任务编排、本地 JSON 落库、结果标准化和 Markdown 报告生成；正式并发、吞吐、延迟分位数和限流/容量边界以该接口为准。基础 `/api/tasks/run` 中的 `latency_breakdown` 只是单次链路 smoke，`concurrency` 与 `rate_limit` 仅作为显式兼容 smoke 指标保留。

> 配置位置：通常不需要 `data/evalscope.json`；目录默认值足够时直接运行。Judge 默认使用 `data/models.json` 顶层 `analysis_model_id` 指向的模型；如需覆盖，只在 `data/evalscope.json` 写 `judge_model_config_id`，不要在该文件保存 Judge 地址或密钥。

### 11.1 StressDefaultRunRequest / StressRunRequest

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---:|---:|---:|---|
| `model_id` | string | 是 | - | 本系统模型配置 ID。 |
| `parallel` | integer[]/null | 否 | `null` | EvalScope 并发档位；为空时采用 `app/evalscope_defaults.py` 中的 `DEFAULT_STRESS_PARALLEL`（当前 `[1, 5, 10, 20]`）。 |
| `number` | integer[]/null | 否 | `null` | 每个并发档位请求数；为空时采用 `app/evalscope_defaults.py` 中的 `DEFAULT_STRESS_NUMBER`（当前 `[10, 50, 100, 200]`）。 |
| `open_loop` | boolean | 否 | `false` | `false` 为闭环并发模式；`true` 为开环速率模式。 |
| `rate` | number/number[]/null | 否 | `null` | 开环目标请求速率（req/s）；列表长度必须与 `number` 一致。 |
| `warmup_num` | number/null | 否 | `null` | 预热请求数（>=1）或请求比例（0~1）。 |
| `duration` | number/null | 否 | `null` | 每个档位的最长执行秒数。 |
| `dataset` | string/null | 否 | `null` | EvalScope perf 数据集；为空时采用 `app/evalscope_defaults.py` 中的 `DEFAULT_STRESS_DATASET`（当前 `longalpaca`）。 |
| `dataset_path` | string/null | 否 | `null` | EvalScope perf 数据集路径。命中 `longalpaca` 等会从 ModelScope 下载的数据集、且 `data/stress_datasets/` 下有同名目录、`<name>.json` 或 `<name>.jsonl` 时自动补齐，使 EvalScope 改为本地加载，避免每次评测联网下载。 |
| `dataset_args` | object/null | 否 | `{}` | 数据集参数，例如自定义 prompt 文件。 |
| `data_source` | string/null | 否 | `null` | `modelscope`、`huggingface` 或 `local`。 |
| `min_prompt_length` / `max_prompt_length` | integer/null | 否 | `0` / `131072` | prompt 长度过滤范围，对齐 EvalScope 官方默认。`tokenizer_path` 为空时按字符长度过滤；`max_prompt_length=131072` 超出即丢弃。 |
| `min_tokens` / `max_tokens` | integer/null | 否 | `null` / `512` | 输出 token 范围；`min_tokens` 默认不发送，以兼容不支持该扩展字段的 OpenAI 网关。 |
| `stream` | boolean/null | 否 | `true` | 是否使用流式请求；TTFT 统计通常要求开启。 |
| `tokenizer_path` | string/null | 否 | `null` | EvalScope tokenizer 路径。为空时按字符长度过滤，适配 longalpaca 这类真实长文本语料。 |
| `prefix_length` | integer/null | 否 | `0` | 前缀长度，用于后续缓存/前缀压测。 |
| `extra_args` | object/null | 否 | `{}` | 透传给 EvalScope perf 的扩展参数。 |
| `multi_turn` / `min_turns` / `max_turns` | boolean / integer / integer | 否 | `false` / `null` / `null` | 多轮会话模式与轮数范围；名称含 `multi_turn` 的数据集必须开启多轮。 |
| `connect_timeout` / `read_timeout` / `total_timeout` | integer/null | 否 | `null` | 连接、读取和总超时秒数。 |
| `temperature` / `top_p` / `top_k` | number/null | 否 | `null` | 常用生成参数。 |
| `frequency_penalty` / `repetition_penalty` / `logprobs` / `n_choices` / `seed` | mixed/null | 否 | `null` | 其他常用生成参数。 |
| `stop` / `stop_token_ids` / `tokenize_prompt` | mixed/null | 否 | `null` | 停止条件及客户端 tokenize 开关。 |

`POST /api/stress/tasks` 当前与默认入口使用同一请求结构，便于后续扩展。

### 11.2 StressTask

| 字段 | 类型 | 说明 |
|---|---:|---|
| `task_id` | string | 本系统压测任务 ID。 |
| `evalscope_stress_task_id` | string/null | 兼容字段；当前通常等于本系统任务 ID。 |
| `model_id` | string | 本系统模型配置 ID。 |
| `model_config_name` | string/null | 模型配置名称。 |
| `upstream_model_name` | string/null | 传给上游模型服务的 `model` 名称。 |
| `protocol` | string/null | `chat_completions` 或 `responses`。 |
| `evalscope_base_url` | string | 兼容字段；当前固定为 `in-process`。 |
| `status` | string | `pending`、`running`、`completed`、`failed`、`interrupted`。 |
| `progress` / `progress_detail` | string / object/null | 中文进度摘要，以及 EvalScope 的请求总数、已完成数、百分比和更新时间。 |
| `request_config` | object | 已脱敏的压测请求配置，不包含 `api_key`。 |
| `normalized_result` | object/null | 精简标准化结果，只包含并发档位指标、吞吐、延迟、TTFT/TPOT、汇总和异常摘要；不嵌入完整原始结果。 |
| `raw_result` | object/null | 任务级完整 EvalScope perf 业务结果归档；大字段只保留这一份，详情通过结果 API 获取。 |
| `raw_output_dir` | string/null | EvalScope 原始输出目录定位；用于排查和获取原始产物。 |
| `report_path` | string/null | 本地 Markdown 压测报告路径。 |
| `error` | object/null | 脱敏后的错误。 |

### 11.3 本系统压测接口

#### GET `/api/stress/datasets`

支持可选 query 参数 `include_unavailable=true` 同时返回未落盘的数据集及其 `expected_path`、`download_hint`。

返回压测数据集元信息，只展示本地已下载的数据集和不需要下载的内置数据集（random、speed_benchmark）。返回 default_dataset 和 datasets 字典，每个数据集包含 pretty_name、description、categories、is_default、vailable_local。

#### GET `/api/stress/evalscope/health`

检查当前 Python 环境是否可 import EvalScope。成功时返回 `status`、`mode` 和 `evalscope_version`。EvalScope 不可用时返回 `502 evalscope_stress_error`。

#### POST `/api/stress/tasks/default`

按默认压测参数提交任务。服务会读取模型配置并映射：

| 本系统字段 | EvalScope perf 字段 |
|---|---|
| `ModelConfig.model` | `model` |
| `ModelConfig.base_url` + `protocol` | `url`，自动拼接 `/chat/completions` 或 `/responses` |
| `ModelConfig.protocol` | `api`，映射为 `openai` 或 `openai_responses` |
| `ModelConfig.api_key` | `api_key`，只在运行时传给 EvalScope，不落本地任务配置 |

请求示例：

```json
{
  "model_id": "demo-chat",
  "parallel": [1, 5],
  "number": [10, 50],
  "stream": true,
  "max_tokens": 512
}
```

> 不传 `dataset` 时使用 `app/evalscope_defaults.py` 中的 `DEFAULT_STRESS_DATASET`（当前为 `longalpaca`；若已离线落盘到 `data/stress_datasets/longalpaca.json` 或 `.jsonl`，runner 自动补齐 `dataset_path` 指向本地文件），并采用 EvalScope 官方默认的长度过滤（`min_prompt_length=0`、`max_prompt_length=131072`、`tokenizer_path=null`）。如需按 token 长度随机生成 prompt，显式传 `"dataset": "random"` 并设置 `min_prompt_length` / `max_prompt_length` / `tokenizer_path`。

成功响应：`200 OK`，返回 `StressTask`。模型不存在返回 `404 model_not_found`；模型禁用返回 `400 model_disabled`；参数错误返回 `400 invalid_stress_task_request`。

#### POST `/api/stress/tasks`

提交自定义压测任务。当前字段同 `StressDefaultRunRequest`，用于显式传入 `parallel`、`number`、`rate`、`prefix_length`、`dataset_args` 等参数。

#### GET `/api/stress/tasks`

读取本地压测任务列表，不触发新的 EvalScope 调用。可选 query 参数：`limit`，默认 `50`。

列表返回任务摘要和 `normalized_result`，不包含 `raw_result`；历史任务若缺失标准化档位，服务会在内存中按 `raw_result` 回填后再返回摘要，不回写任务文件。完整原始结果通过 `GET /api/stress/tasks/{task_id}/result`、`GET /api/stress/tasks/{task_id}/raw-result` 或 `raw_output_dir` 获取。

#### GET `/api/stress/tasks/{task_id}`

读取本地任务，并容错读取任务输出目录中的 EvalScope `progress.json` 以及已完成档位的 `benchmark_summary.json`（汇总为 `progress_detail.partial_runs`）。任务不存在返回 `404 stress_task_not_found`。

#### GET `/api/stress/tasks/{task_id}/logs`

读取任务输出目录中最新 `benchmark.log` 的尾部日志（可选 query 参数 `tail`，默认 `80`，最大 `500`），返回脱敏后的日志行列表。任务不存在返回 `404 stress_task_not_found`。

#### POST `/api/stress/tasks/{task_id}/cancel`

请求取消单个 EvalScope 压测任务。非终态任务会立即变为 `interrupted`，对应后台 Job 也会标为 `interrupted`；底层同步 perf 线程不会被强杀，会自然结束且不得覆盖已取消状态。任务不存在返回 `404 stress_task_not_found`。

#### GET `/api/stress/tasks/{task_id}/result`

获取压测结果。若任务已结束但报告尚未生成，服务会补写 Markdown 报告并返回更新后的 `StressTask`。终态任务的完整 EvalScope perf 业务结果位于任务级 `raw_result`，`raw_output_dir` 提供原始输出目录定位；`normalized_result` 只用于页面、总览和摘要展示。

如果 EvalScope 流程正常结束但所有业务请求都失败，任务状态会改为 `failed`，并写入 `StressWorkloadError`，避免把 0% 成功率误报为完成。

#### GET `/api/stress/tasks/{task_id}/raw-result`

以附件形式下载任务级完整 `raw_result` JSON；不存在时返回 `404 stress_raw_result_not_found`。

#### GET `/api/stress/tasks/{task_id}/artifacts`

递归列出 `raw_output_dir` 内的任务产物，返回相对路径、大小、修改时间和 MIME 类型。不会返回目录外文件。

#### GET `/api/stress/tasks/{task_id}/artifacts/{artifact_path:path}`

下载单个任务产物。实际 URL 中 `{artifact_path:path}` 表示可包含 `/` 的相对路径；该路径必须位于任务输出目录内，目录穿越、绝对路径和符号链接越界会被拒绝。

#### GET `/api/stress/reports/{task_id}`

下载本地 Markdown 压测报告。报告包含并发档位摘要、异常摘要和“原始结果定位”章节，不再嵌入完整 EvalScope 原始 JSON；报告尚未生成或文件不存在时返回 `404 stress_report_not_found`。

## 12. 统一总览报告接口（Overview）

统一总览报告用于把已有的网关接入验收任务、EvalScope 压测任务和 EvalScope 能力评测任务组合成一份中文 Markdown 导航摘要（章节顺序与 suite 执行顺序一致：网关 → 压测 → 能力评测）。本接口不自动触发新的评测任务，也不重做 EvalScope 可视化；它只负责汇总状态、关键指标、风险提示和三类详情报告入口。

### 12.1 OverviewReportRequest

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---:|---:|---:|---|
| `model_id` | string/null | 否 | 自动推断 | 模型配置 ID；为空时从已提供任务中按网关、能力、压测顺序推断。 |
| `gateway_task_id` | string/null | 否 | `null` | `/api/tasks/run` 生成的网关接入验收任务 ID。 |
| `intelligence_task_id` | string/null | 否 | `null` | `/api/intelligence/*` 生成的能力评测任务 ID。 |
| `stress_task_id` | string/null | 否 | `null` | `/api/stress/*` 生成的压测任务 ID。 |
| `title` | string/null | 否 | `模型评测总览报告` | Markdown 报告标题。 |

至少需要提供一个任务 ID。第一版允许只生成部分总览；未提供的模块会在报告中显示为“未提供”。

### 12.2 OverviewReport

| 字段 | 类型 | 说明 |
|---|---:|---|
| `overview_id` | string | 总览报告 ID，例如 `overview_report_yyyymmddhhmmss_xxxxxxxx`。 |
| `title` | string | 报告标题。 |
| `model_id` | string/null | 模型配置 ID。 |
| `created_at` | string | 创建时间。 |
| `gateway_task_id` / `intelligence_task_id` / `stress_task_id` | string/null | 三类被引用任务 ID。 |
| `components` | object[] | 三类模块摘要，包括状态、摘要、详情入口、关键观测和关注点。 |
| `summary` | object | 已提供模块数、完成模块数、关注点数量等总览统计。 |
| `report_path` | string/null | 本地 Markdown 总览报告路径。 |

### 12.3 查询任务统计摘要

#### GET `/api/overview/task-summary`

在三个任务 Store 截断列表前扫描全部任务，返回首页 KPI 使用的全量统计：

| 字段 | 类型 | 说明 |
|---|---|---|
| `today_count` | integer | `Asia/Shanghai` 时区当天启动或创建的任务数。 |
| `final_count` | integer | 全部已结束任务数，包含完成、部分完成、失败、中断和错误。 |
| `completed_count` | integer | 状态为 `completed` 的已结束任务数。 |
| `completion_rate` | number/null | 完成数 / 已结束任务数，按百分数保留一位小数；无已结束任务时为空。 |
| `avg_duration_ms` | integer/null | 有正耗时记录的任务平均耗时；无记录时为空。 |

列表接口继续只返回最近任务；首页 KPI 使用本接口，避免用截断后的列表计算“今日评测”和完成率。统计采用逐条读取并累计，不在内存中同时保留全部任务。

### 12.4 创建总览报告

#### POST `/api/overview/reports`

请求示例：

```json
{
  "gateway_task_id": "task_20260806120000_aaaaaaaa",
  "intelligence_task_id": "intel_task_20260806121000_bbbbbbbb",
  "stress_task_id": "stress_task_20260806122000_cccccccc"
}
```

成功响应：`200 OK`，返回 `OverviewReport`，并写入本地 `data/overview_reports/` 和 `reports/overview/YYYY-MM-DD/`。

### 12.5 查询总览报告列表

#### GET `/api/overview/reports`

读取本地总览报告列表。可选 query 参数：`limit`，默认 `50`。

### 12.6 查询总览报告元数据

#### GET `/api/overview/reports/{overview_id}`

返回已生成的 `OverviewReport` 元数据。不存在时返回 `404 overview_report_not_found`。

### 12.7 下载总览 Markdown

#### GET `/api/overview/reports/{overview_id}/markdown`

下载统一总览 Markdown 报告。报告包含“一眼看懂”、模型与任务信息、网关接入验收摘要、EvalScope 压测摘要、EvalScope 能力评测摘要和详细报告入口（章节顺序与 suite 执行顺序一致：网关 → 压测 → 能力评测）。报告不存在或文件丢失时返回 `404 overview_report_not_found`。

## 12.8 后台 Job 查询

#### GET `/api/jobs`

返回进程内 JobExecutor 已持久化的后台 job 列表，可选 query 参数 `limit`，默认 `50`。

#### GET `/api/jobs/{job_id}`

返回单个后台 job 记录。不存在时返回 `404 job_not_found`。

Job 状态包括 `queued`、`running`、`completed`、`failed`、`interrupted`。suite、intelligence、stress 后台执行都会写入 `data/jobs/`。

## 13. 一键评测套件接口（Suites）

### 13.0 查询 EvalScope 评测 profiles

#### GET `/api/evalscope/profiles`

路由签名：GET `/api/evalscope/profiles`

返回服务内置和本地覆盖的 EvalScope 评测 profile。profile 用于给定时评测提供一组稳定默认值，减少调用方每次手写数据集、压测档位和样本上限。

内置 profile：

| profile | 说明 | 是否需要 sandbox |
|---|---|---:|
| `scheduled_light` | 默认定时轻量评测；包含网关 smoke、轻量压测、非代码类能力评测。默认数据集为 `gsm8k`、`math_500`、`ceval`，默认 `intelligence_limit=50`。 | 否 |
| `scheduled_code` | 代码能力定时评测；默认数据集为 `humaneval`、`mbpp`。 | 是 |
| `full_offline` | 人工触发的较完整离线 profile，包含代码类和非代码类数据集。 | 是 |

如果需要自定义，可在本地 `data/evalscope_profiles.json` 中增加同名或新 profile。该文件属于运行配置，不应提交 Git。内置 profile 的数据集组合和压测默认值统一维护在 `app/evalscope_defaults.py`，避免修改默认数据集时散落到 runner、profile 和测试中。

Suites 是“一键评测模型并出报告”的编排层。它复用已有三类能力，执行顺序为：先执行网关接入验收 smoke，再提交 EvalScope 压测，最后提交 EvalScope 能力评测，全部完成后自动生成统一总览报告（总览章节顺序与之保持一致：网关 → 压测 → 能力评测）。先跑压测是为了在长时能力评测之前先拿到性能数据，避免能力评测卡死整条 suite 时丢失性能结果。Suites 不新增评测指标，也不重造 EvalScope 可视化，只负责串联、等待终态、归档 suite 状态和生成 overview 入口。已有模型配置时使用 `POST /api/suites/default`；临时外部模型可使用 `POST /api/suites/quick` 直接传 `url`、`key`、`model`。

### 13.1 SuiteDefaultRunRequest

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---:|---:|---:|---|
| `model_id` | string | 是 | - | 要评测的模型配置 ID。 |
| `title` | string/null | 否 | `null` | 总览报告标题；为空时使用默认标题。 |
| `run_gateway` | boolean | 否 | `true` | 是否执行网关接入验收。 |
| `run_intelligence` | boolean | 否 | `true` | 是否执行 EvalScope 能力评测。 |
| `run_stress` | boolean | 否 | `true` | 是否执行 EvalScope 压测。 |
| `gateway_plan_id` | string | 否 | `gateway_acceptance_v1` | 网关验收计划。 |
| `gateway_metric_ids` | string[]/null | 否 | `null` | 显式指定网关验收指标；为空时按计划默认指标执行。 |
| `stress_options` | object | 否 | `{}` | 压测参数子集，例如 `parallel`、`number`、`rate`、`prefix_length`、`dataset_args`。 |
| `intelligence_limit` | integer/null | 否 | `null` | 能力评测每个数据集取前 N 条样本截断；`null` 表示不限制（全量评测）。手动发起的 default 评测默认不限；需精确分数时不传即可。 |
| `wait_for_completion` | boolean | 否 | `false` | `false` 时后台运行并立即返回 suite；`true` 时接口等待整套评测完成后返回。 |
| `poll_interval_seconds` | number/null | 否 | runner 默认值 | 等待 EvalScope 任务终态时的轮询间隔。 |
| `timeout_seconds` | number/null | 否 | `null` | 单个 EvalScope 等待阶段的超时时间。 |

至少需要启用一个模块。默认请求会执行三类评测；如果只想半夜跑压测，可以把 `run_gateway`、`run_intelligence` 设为 `false`。

### 13.2 SuiteRun

| 字段 | 类型 | 说明 |
|---|---:|---|
| `suite_id` | string | 一键评测套件 ID，例如 `suite_yyyymmddhhmmss_xxxxxxxx`。 |
| `model_id` | string | 模型配置 ID。 |
| `status` | string | `queued`、`running`、`completed`、`partial`、`failed`、`interrupted`。 |
| `current_step` | string/null | 当前执行步骤，按执行顺序为：`gateway`、`stress`、`intelligence`、`overview`。 |
| `gateway_task_id` / `intelligence_task_id` / `stress_task_id` | string/null | 三类子任务 ID。 |
| `overview_id` | string/null | 自动生成的统一总览报告 ID。 |
| `overview_report_path` | string/null | 总览 Markdown 本地路径。 |
| `steps` | object[] | 每个步骤的状态、任务 ID、开始/完成时间和消息。 |
| `errors` | object[] | 步骤异常摘要，写入前会脱敏。 |

### 13.3 立即启动一键评测

#### POST `/api/suites/default`

后台运行示例：

```json
{
  "model_id": "demo-chat",
  "stress_options": {
    "parallel": [1, 5],
    "number": [10, 50]
  }
}
```

脚本同步等待示例：

```json
{
  "model_id": "demo-chat",
  "wait_for_completion": true,
  "poll_interval_seconds": 10,
  "timeout_seconds": 86400,
  "stress_options": {
    "parallel": [1, 5],
    "number": [10, 50]
  }
}
```

成功响应：`200 OK`，返回 `SuiteRun`。后台模式初始状态通常为 `queued`，随后可通过 `GET /api/suites/{suite_id}` 查询进度。

### 13.4 临时模型一键评测

#### POST `/api/suites/quick`

调用方不需要先创建模型配置，直接传 OpenAI 兼容服务地址、密钥和上游模型名即可启动 suite。服务会为本次请求生成 `inline_*` 临时模型 ID，并用进程内临时模型存储驱动网关 smoke、EvalScope 能力评测和 EvalScope 压测；不会写入 `data/models.json`，也不会把传入的 `key`/`api_key` 持久化到 suite JSON 或报告中。

请求字段：

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|---|---:|---:|---:|---|
| `url` / `base_url` | string | 是 | - | OpenAI 兼容基础地址，例如 `http://127.0.0.1:9001/v1`。也可传完整 `/chat/completions` 或 `/responses` 端点，服务会按 `protocol` 去掉末尾接口路径。 |
| `key` / `api_key` | string | 否 | `""` | 上游 API Key。无鉴权网关可以留空；响应、suite 文件和报告不会保存明文。 |
| `model` | string | 是 | - | 上游模型名。 |
| `name` | string/null | 否 | `null` | 临时模型展示名；为空时使用 `临时模型 <model>`。 |
| `protocol` | string | 否 | `chat_completions` | `chat_completions` 或 `responses`。 |
| `timeout_seconds` | integer | 否 | `60` | 单次上游请求超时时间，传给临时 `ModelConfig`。 |
| `context_window_tokens` / `declared_context_tokens` / `context_window` / `max_context_tokens` | integer/null | 建议 | `null` | 模型上下文窗口大小。用于网关 smoke 的 `context_length`；不传时该指标会跳过。 |
| `max_output_tokens` / `declared_max_output_tokens` | integer/null | 建议 | `null` | 模型最大输出长度。用于 `output_length`；不传时按默认 1024 tokens 观察。 |
| `concurrency_levels` | integer[] | 否 | `[1,5,10,20]` | 网关 smoke 兼容并发档位声明。 |
| `title`、`run_gateway`、`run_intelligence`、`run_stress`、`gateway_plan_id`、`gateway_metric_ids`、`stress_options`、`intelligence_limit`、`wait_for_completion`、`poll_interval_seconds` | - | 否 | 同 `SuiteDefaultRunRequest` | 与默认 suite 语义一致；`intelligence_limit` 默认 `null` 不限制。 |
| `timeout_seconds_total` | number/null | 否 | `null` | suite 等待 EvalScope 能力评测/压测终态的超时时间；对应默认 suite 的 `timeout_seconds`。 |

请求示例：

```json
{
  "url": "http://127.0.0.1:9001/v1",
  "key": "<your-api-key>",
  "model": "demo-model",
  "context_window_tokens": 8192,
  "max_output_tokens": 1024,
  "title": "demo-model quick benchmark",
  "stress_options": {
    "parallel": [1, 5],
    "number": [10, 50]
  }
}
```

如果调用方希望同步等待整套评测结束，可以设置：

```json
{
  "url": "http://127.0.0.1:9001/v1/chat/completions",
  "api_key": "<your-api-key>",
  "model": "demo-model",
  "context_window_tokens": 8192,
  "max_output_tokens": 1024,
  "wait_for_completion": true,
  "poll_interval_seconds": 10,
  "timeout_seconds_total": 86400
}
```

成功响应：`200 OK`，返回 `SuiteRun`，其中 `model_id` 形如 `inline_yyyymmddhhmmss_xxxxxxxx`。后台模式依赖当前服务进程内的临时模型配置；如果进程在任务完成前重启，临时密钥不会被恢复，应重新提交 quick suite。

### 13.5 查询 Profile 列表

#### GET `/api/suites/profiles`

返回所有内置和自定义 Profile 的完整配置（名称、描述、数据集、limit、压测参数等）。用于定时任务创建表单展示 Profile 详情。

### 13.6 查询 suite 列表

#### GET `/api/suites`

读取本地 suite 列表。可选 query 参数：`limit`，默认 `50`。

### 13.7 查询 suite 详情

#### GET `/api/suites/{suite_id}`

返回 suite 元数据、步骤状态、三类子任务 ID 和 overview ID。不存在时返回 `404 suite_not_found`。

#### POST `/api/suites/{suite_id}/cancel`

请求取消单个 suite。非终态 suite 会立即标记为 `interrupted`，当前运行步骤标记为 `interrupted`，尚未开始的步骤标记为 `skipped`，并级联取消已提交的 intelligence/stress 子任务。不存在时返回 `404 suite_not_found`。

### 13.8 下载 suite 总览报告

#### GET `/api/suites/{suite_id}/report`

下载 suite 自动生成的 overview Markdown。suite 尚未完成、没有生成 overview 或文件丢失时返回 `404 suite_report_not_found`。

### 13.8 创建定时评测计划

#### POST `/api/suites/schedules`

定时计划保存在本地 `data/suite_schedules/`。服务启动后内置轻量轮询器会检查 `next_run_at`，到点后异步投递 `SuiteDefaultRunRequest`，调度循环不会等待整套评测完成。适合半夜低峰期执行模型评测。`run_once=true` 表示只执行一次，触发后计划会自动停用；周期任务使用 `interval_days` 控制重复间隔。

只执行一次请求示例：

```json
{
  "name": "tonight-demo-chat",
  "model_id": "demo-chat",
  "profile": "scheduled_light",
  "run_once": true,
  "run_date": "2026-08-08",
  "time_of_day": "00:00",
  "timezone": "Asia/Shanghai",
  "stress_parallel": [1, 5],
  "stress_number": [10, 50]
}
```

周期执行请求示例：

```json
{
  "name": "nightly-demo-chat",
  "model_id": "demo-chat",
  "profile": "scheduled_light",
  "run_once": false,
  "time_of_day": "02:00",
  "timezone": "Asia/Shanghai",
  "interval_days": 1,
  "stress_parallel": [1, 5],
  "stress_number": [10, 50]
}
```

关键字段：

| 字段 | 类型 | 默认值 | 说明 |
|---|---:|---:|---|
| `name` | string | - | 计划名称。 |
| `model_id` | string | - | 要评测的模型配置 ID。 |
| `profile` | string/null | `scheduled_light` | 定时评测 profile。默认 `scheduled_light` 不依赖 sandbox；`scheduled_code` 和 `full_offline` 需要 `data/evalscope.json` 启用 sandbox。传 `null` 可跳过 profile，仅使用请求字段和代码兜底默认值。 |
| `enabled` | boolean | `true` | 是否启用。 |
| `time_of_day` | string | `02:00` | 每次触发的本地时间，格式 `HH:MM`。 |
| `timezone` | string | `Asia/Shanghai` | 计算 `next_run_at` 使用的时区。 |
| `interval_days` | integer | `1` | 周期任务每隔多少天运行一次；`run_once=true` 时不会用于重复。 |
| `run_once` | boolean | `false` | 是否只执行一次。为 `true` 时到点执行后自动停用计划。 |
| `run_date` | date/null | `null` | 一次性任务的执行日期，格式 `YYYY-MM-DD`；和 `time_of_day`、`timezone` 一起计算 `next_run_at`。 |
| `next_run_at` | datetime/null | 自动计算 | 可显式指定下一次 UTC 触发时间，便于测试或临时调度；一次性任务也可直接传它。 |
| `stress_parallel` / `stress_number` | integer[]/null | `null` | 常用压测参数快捷字段。 |
| `stress_options` | object | `{}` | 更完整的压测参数。 |
| `run_gateway` / `run_intelligence` / `run_stress` | boolean | `true` | 触发时是否执行对应阶段。 |
| `gateway_plan_id` / `gateway_metric_ids` | string / string[]/null | `gateway_acceptance_v1` / `null` | 网关验收计划与指标。 |
| `intelligence_datasets` | string[]/null | profile 决定 | 能力评测数据集列表。默认由 profile 决定，内置组合维护在 `app/evalscope_defaults.py`；`scheduled_light` 不包含代码执行类数据集。 |
| `intelligence_limit` | integer/null | profile 决定 | 能力评测每个数据集取前 N 条样本截断。`scheduled_light` 默认为 `50`；不使用 profile 且未显式传值时回退为 `200`（对应常量 `DEFAULT_SCHEDULED_INTELLIGENCE_LIMIT`）。手动 `POST /api/suites/default` 不受此默认值约束。 |
| `intelligence_eval_batch_size` / `intelligence_generation_config` | integer/null / object/null | profile 决定 | profile 或请求可指定能力评测并发与生成参数，最终透传给 EvalScope。 |
| `poll_interval_seconds` / `timeout_seconds` | number/null | `null` | suite 内部等待 EvalScope 子任务终态的轮询间隔与超时。定时调度器自身始终异步投递，不会因该字段阻塞。 |

### 13.9 查询定时计划列表

#### GET `/api/suites/schedules`

读取本地定时计划列表。可选 query 参数：`limit`，默认 `50`。

### 13.10 查询定时计划详情

#### GET `/api/suites/schedules/{schedule_id}`

返回定时计划、下一次运行时间、最近一次 suite ID、运行次数和最近调度错误。`last_error` 只表示调度投递阶段错误；如果最近一次 suite 执行失败，应继续查询 last-run 或 suite 详情。不存在时返回 `404 suite_schedule_not_found`。

### 13.11 查询定时计划最近一次执行

#### GET `/api/suites/schedules/{schedule_id}/last-run`

返回定时计划和最近一次 suite 的合并诊断视图。适合排查“计划已触发但评测失败”的情况。

响应字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `schedule` | object | `SuiteSchedule` 原始计划。 |
| `suite` | object/null | `last_suite_id` 对应的 `SuiteRun`；尚未触发时为 `null`。 |
| `last_suite_status` | string/null | 最近 suite 的状态：`queued`、`running`、`completed`、`partial`、`failed`、`interrupted`。 |
| `last_suite_current_step` | string/null | 最近 suite 当前步骤。 |
| `last_suite_error_count` | integer | 最近 suite 的错误数量；尚未触发时为 `0`。 |
| `last_suite_errors` | object[] | 最近 suite 的错误摘要。 |

示例：

```json
{
  "schedule": {"schedule_id": "suite_schedule_20260807154500_ab12cd34", "last_suite_id": "suite_20260808000000_ab12cd34"},
  "suite": {"suite_id": "suite_20260808000000_ab12cd34", "status": "partial"},
  "last_suite_status": "partial",
  "last_suite_current_step": null,
  "last_suite_error_count": 1,
  "last_suite_errors": [{"step": "stress", "message": "stress task failed"}]
}
```

### 13.12 删除定时计划

#### DELETE `/api/suites/schedules/{schedule_id}`

删除本地定时计划。不存在时返回 `404 suite_schedule_not_found`。

### 13.13 手动触发定时计划

#### POST `/api/suites/schedules/{schedule_id}/trigger`

立即按该定时计划保存的请求启动一次 suite。可选 query 参数：`wait_for_completion`，默认 `false`。返回新建的 `SuiteRun`。如果手动触发的是 `run_once=true` 的一次性计划，该计划也会被自动停用，避免后续重复执行。
## 14. OpenAI 兼容协议说明

模型配置中的 `protocol` 决定上游调用风格：

| `protocol` | 上游路径 | 请求要点 | 响应解析 |
|---|---|---|---|
| `chat_completions` | `{base_url}/chat/completions` | `model`、`messages`、`temperature`、`stream`、可选 `max_tokens`。 | 读取 `choices[0].message.content` 或 `reasoning_content`、`finish_reason`、`usage`。 |
| `responses` | `{base_url}/responses` | `model`、`input`、`temperature`、`stream`、可选 `max_output_tokens`。 | 读取 `output_text`，或从 `output[].content[]` 拼接文本，读取 `usage`。 |

## 15. PowerShell 调用示例

### 创建模型

```powershell
$body = @{
  id = 'demo-chat'
  name = 'Demo Chat'
  protocol = 'chat_completions'
  base_url = 'http://127.0.0.1:9001/v1'
  api_key = '<your-api-key>'
  model = 'demo-model'
  timeout_seconds = 60
  enabled = $true
  declared_context_tokens = 8192
  declared_max_output_tokens = 1024
  concurrency_levels = @(1, 2)
} | ConvertTo-Json

Invoke-RestMethod -Uri 'http://127.0.0.1:8020/api/models' `
  -Method Post `
  -ContentType 'application/json' `
  -Body $body | ConvertTo-Json -Depth 10
```

### 执行评测并下载报告

```powershell
$runBody = @{ model_id = 'demo-chat'; plan_id = 'gateway_acceptance_v1' } | ConvertTo-Json
$result = Invoke-RestMethod -Uri 'http://127.0.0.1:8020/api/tasks/run' `
  -Method Post `
  -ContentType 'application/json' `
  -Body $runBody

$result | ConvertTo-Json -Depth 20
$taskId = $result.task_id
Invoke-WebRequest -Uri "http://127.0.0.1:8020/api/reports/$taskId" -OutFile "$taskId.md"
```


### 一键评测并下载总览报告

```powershell
$suiteBody = @{
  model_id = 'demo-chat'
  wait_for_completion = $true
  poll_interval_seconds = 10
  timeout_seconds = 86400
  stress_options = @{
    parallel = @(1, 5)
    number = @(10, 50)
  }
} | ConvertTo-Json -Depth 10
$suite = Invoke-RestMethod -Uri 'http://127.0.0.1:8020/api/suites/default' -Method Post -ContentType 'application/json' -Body $suiteBody
Invoke-WebRequest -Uri "http://127.0.0.1:8020/api/suites/$($suite.suite_id)/report" -OutFile "suite-overview.md"
```

### 创建半夜定时评测计划

```powershell
$scheduleBody = @{
  name = 'nightly-demo-chat'
  model_id = 'demo-chat'
  run_once = $false
  time_of_day = '02:00'
  timezone = 'Asia/Shanghai'
  interval_days = 1
  stress_parallel = @(1, 5)
  stress_number = @(10, 50)
} | ConvertTo-Json -Depth 10
Invoke-RestMethod -Uri 'http://127.0.0.1:8020/api/suites/schedules' -Method Post -ContentType 'application/json' -Body $scheduleBody | ConvertTo-Json -Depth 20
```
### 生成统一总览报告

```powershell
$overviewBody = @{
  gateway_task_id = $taskId
  intelligence_task_id = '<intel-task-id>'
  stress_task_id = '<stress-task-id>'
} | ConvertTo-Json
$overview = Invoke-RestMethod -Uri 'http://127.0.0.1:8020/api/overview/reports' -Method Post -ContentType 'application/json' -Body $overviewBody
Invoke-WebRequest -Uri "http://127.0.0.1:8020/api/overview/reports/$($overview.overview_id)/markdown" -OutFile "overview.md"
```



## 模型工作台 API

- GET `/api/model-evaluations`：search、include_archived（默认 false）、page（默认 1）、page_size（默认 25，最大 100）、sort_by（model_id / coverage / last_execution，默认 model_id）、order（asc / desc，默认 asc）；先对全部匹配记录排序，再分页，返回 total、items。同排序值按模型 ID 升序稳定排列。last_execution 仅使用有时区的任务创建/开始时间，无有效时间的模型始终排在最后，非法排序参数返回 422。
- GET `/api/model-evaluations/{model_id}`：按 basic、intelligence、stress 返回 latest_success、latest_attempt、partial_result、task_count；coverage 为完整成功链路数；last_execution_at 为最近一次有明确时区的任务创建/开始时间（UTC ISO 8601），没有已知时间时为 null。该字段按读取时计算，不回写归档。
- GET `/api/model-evaluations/{model_id}/history`：支持 lane、page、page_size；结果带 task_url、report_url、脱敏执行快照与小型指标表。
- POST `/api/model-comparisons`：传入 2–4 个唯一 model_ids，及可选 task_overrides（模型 ID → 链路 → 任务 ID）；只能选择属于该模型和链路的终态任务。返回 models、逐链路 comparability（equal / different / unknown）及原因。
- POST `/api/models/{model_id}/archive`：归档模型，保留密钥配置及历史，禁止新建评测。默认分析模型、显式 Judge 或启用的定时任务仍引用该模型时返回 409 model_in_use 及 references。
- POST `/api/models/{model_id}/restore`：恢复模型，保留归档前 enabled 状态。

模型 ID 存在历史记录时，DELETE 模型返回 409 model_has_history；重建已删除但有历史的 ID 返回 409 model_id_reserved。GET 模型列表新增 include_archived，默认只返回未归档配置。只读历史模型仍可通过模型工作台查询和对比。

latest_success 选择完整、有有效结果的 completed 任务，以完成时间和任务 ID 排序；新失败、运行中及部分执行不会覆盖它。缺少完整成功结果时，partial_result 单独提供部分证据。指标差不等于执行失败，包括压测请求全失败的测量结果，仍保留请求计数和错误诊断。

取消同步评测返回原非终态状态及 cancel_requested_at，表示取消中；运行线程退出后才写 interrupted 并释放并发名额。排队任务立即 interrupted。历史结果 GET 不补写报告或修改任务文件。

EvalScope 固定 1.14.1；judge_worker_num 是兼容配置名，在 Judge 数据集映射为 eval_batch_size，同时影响推理与评分并发。任务显式 eval_batch_size 优先。

### 工作台响应口径

模型摘要包含 `model_id`、`name`、`upstream_model`、`protocol`、`enabled`、`archived`、`historical_only`、`coverage`、`lanes`。名称只作展示，同名模型按 ID 独立统计。仅有套件历史的 ID 也保留为历史模型；不会自动恢复其配置或凭据。

每条链路的证据结构：

| 字段 | 含义 |
|---|---|
| `task_id` / `model_id` / `lane` | 原任务归属及链路 |
| `status` / `cancel_requested_at` | 执行状态与取消请求；非终态有取消标记时展示“取消中” |
| `created_at` / `completed_at` | 原记录时间，缺失为 null；不填入查询时刻 |
| `timestamp_timezone_known` | 原完成时间是否包含时区；旧无时区时间仅在排序时按服务本地时间解释，不改写文件 |
| `valid` / `complete` | 是否存在可用证据、所选任务是否完整；不表示模型质量达标 |
| `metrics` | 小型明细：网关检查结果、数据集主指标或压测负载点 |
| `snapshot` / `conditions_known` | 提交时脱敏执行快照；旧任务缺失时为 null / false |
| `load_mode` | 压测 open / closed / unknown，其他链路为 null |
| `task_url` / `report_url` | 原任务及报告；无报告时 report_url 为 null |

能力指标保留 `metric_id`、原始 `score`、`unit`、`direction`、`display_multiplier`、`sample_count`、`complete` 和 `unavailable_reason`；显示值为 score × display_multiplier。缺少声明主指标时不猜测总分，v2 报告不从顶层 score 取值。未知单位、样本量及方向保持 null。原始 EvalScope 报告仍只在任务归档和输出目录保存。

### 指定历史结果对比

```json
{
  "model_ids": ["candidate-a", "candidate-b"],
  "task_overrides": {
    "candidate-a": {"intelligence": "intel_task_example"}
  }
}
```

未指定的链路使用该模型默认成功结果，若无完整成功则采用可用部分结果。响应各链路增加 `selected`，并返回 `comparability`：`equal` 表示已知条件一致，`different` 表示检测到条件差异，`unknown` 表示缺结果、缺快照或版本信息不足。比较包含数据集、采样、生成参数、Judge、沙箱、负载、协议及超时；不对不同单位合成能力分，不产生模型总排名。

重复模型、数量不在 2–4 之间、覆盖项不属于选中模型、任务归属或链路不符、任务尚未结束均返回 422。模型及历史均不存在返回 404。API 返回数值、条件和来源，不返回 ECharts 配置。
