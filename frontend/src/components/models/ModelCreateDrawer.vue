<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { useModelsStore } from "@/stores/models";
import { testModelConnectivity, type ModelConfig, type ModelProtocol, type ModelTestResult } from "@/api/models";

const props = defineProps<{
  modelValue: boolean;
  /** 传入则进入编辑模式，否则为新增。 */
  editTarget?: ModelConfig | null;
  /** 传入则基于源模型预填并允许复用其 API Key。 */
  cloneFrom?: ModelConfig | null;
}>();

const emit = defineEmits<{
  (event: "update:modelValue", value: boolean): void;
  (event: "created", id: string): void;
  (event: "updated", id: string): void;
  (event: "deleted", id: string): void;
}>();

const store = useModelsStore();
const submitting = ref(false);
const deleting = ref(false);
const testing = ref(false);
const testResult = ref<ModelTestResult | null>(null);
const isEdit = computed(() => Boolean(props.editTarget));
const isClone = computed(() => !isEdit.value && Boolean(props.cloneFrom));

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit("update:modelValue", value),
});

function defaultForm() {
  return {
    id: "",
    name: "",
    protocol: "chat_completions" as ModelProtocol,
    base_url: "",
    api_key: "",
    model: "",
    timeout_seconds: 60,
    enabled: true,
    declared_context_tokens: "",
    declared_max_output_tokens: "",
    concurrency_levels: "1,5,10,20",
  };
}

function fillFromTarget(target: ModelConfig | null | undefined, cloneSource?: ModelConfig | null | undefined) {
  const base = defaultForm();
  testResult.value = null;
  const src = target || cloneSource;
  if (!src) {
    form.value = base;
    return;
  }
  const cloning = !target && Boolean(cloneSource);
  form.value = {
    id: cloning ? "" : String(src.id ?? ""),
    name: cloning ? `${src.name || src.id} (副本)` : String(src.name ?? ""),
    protocol: (src.protocol as ModelProtocol) || "chat_completions",
    base_url: String(src.base_url ?? ""),
    api_key: "", // 列表返回的是脱敏 key；编辑留空不改，复制留空则复用源模型 key。
    model: String(src.model ?? ""),
    timeout_seconds: Number(src.timeout_seconds ?? 60) || 60,
    enabled: src.enabled !== false,
    declared_context_tokens: src.declared_context_tokens != null ? String(src.declared_context_tokens) : "",
    declared_max_output_tokens: src.declared_max_output_tokens != null ? String(src.declared_max_output_tokens) : "",
    concurrency_levels: Array.isArray(src.concurrency_levels) ? src.concurrency_levels.join(",") : "1,5,10,20",
  };
}

const form = ref(defaultForm());

function slugify(value: string) {
  return value
    .trim()
    .replace(/[^a-zA-Z0-9_.-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 128);
}

function maybeFillId() {
  if (form.value.id.trim()) return;
  const source = form.value.name || form.value.model;
  const id = slugify(source);
  if (id) form.value.id = id;
}

function toOptionalPositiveInteger(raw: string, field: string) {
  const text = String(raw || "").trim();
  if (!text) return undefined;
  const value = Number(text);
  if (!Number.isInteger(value) || value < 1) throw new Error(`${field} 必须是正整数`);
  return value;
}

function parseConcurrency(raw: string) {
  const text = String(raw || "").trim();
  if (!text) return [1, 5, 10, 20];
  const values = text.split(/[，,\s]+/).filter(Boolean).map(Number);
  if (!values.length) return [1, 5, 10, 20];
  if (values.some((item) => !Number.isInteger(item) || item < 1 || item > 200)) {
    throw new Error("并发等级只能包含 1-200 的正整数");
  }
  return Array.from(new Set(values)).sort((a, b) => a - b);
}

function validateRequired() {
  maybeFillId();
  if (!form.value.id.trim()) throw new Error("请填写模型 ID");
  if (!/^[a-zA-Z0-9_.-]+$/.test(form.value.id.trim())) throw new Error("模型 ID 只能包含字母、数字、下划线、点和横线");
  if (!form.value.name.trim()) throw new Error("请填写显示名称");
  if (!form.value.base_url.trim()) throw new Error("请填写 Base URL");
  if (!isEdit.value && !isClone.value && !form.value.api_key.trim()) throw new Error("请填写 API Key");
  if (!form.value.model.trim()) throw new Error("请填写上游模型名称");
  if (!Number.isInteger(form.value.timeout_seconds) || form.value.timeout_seconds < 1 || form.value.timeout_seconds > 600) {
    throw new Error("超时时间必须在 1-600 秒之间");
  }
}

function buildPayload() {
  validateRequired();
  return {
    id: form.value.id.trim(),
    name: form.value.name.trim(),
    protocol: form.value.protocol,
    base_url: form.value.base_url.trim(),
    api_key: form.value.api_key.trim(),
    copy_api_key_from: isClone.value && !form.value.api_key.trim() ? props.cloneFrom?.id : undefined,
    model: form.value.model.trim(),
    timeout_seconds: form.value.timeout_seconds,
    enabled: form.value.enabled,
    declared_context_tokens: toOptionalPositiveInteger(form.value.declared_context_tokens, "上下文窗口"),
    declared_max_output_tokens: toOptionalPositiveInteger(form.value.declared_max_output_tokens, "最大输出 tokens"),
    concurrency_levels: parseConcurrency(form.value.concurrency_levels),
  };
}

async function runConnectivityTest() {
  if (!form.value.base_url.trim() || !form.value.model.trim()) {
    ElMessage.warning("请先填写 Base URL 和上游模型名称");
    return;
  }
  if (!isEdit.value && !isClone.value && !form.value.api_key.trim()) {
    ElMessage.warning("请先填写 API Key");
    return;
  }
  testing.value = true;
  testResult.value = null;
  try {
    testResult.value = await testModelConnectivity({
      model_id: isEdit.value ? props.editTarget?.id : undefined,
      copy_api_key_from: isClone.value && !form.value.api_key.trim() ? props.cloneFrom?.id : undefined,
      protocol: form.value.protocol,
      base_url: form.value.base_url.trim(),
      api_key: form.value.api_key.trim() || undefined,
      model: form.value.model.trim(),
      timeout_seconds: Math.min(form.value.timeout_seconds || 15, 30),
    });
  } catch (err) {
    testResult.value = { ok: false, error: err instanceof Error ? err.message : String(err) };
  } finally {
    testing.value = false;
  }
}

function resetForm() {
  form.value = defaultForm();
}

function closeDrawer() {
  visible.value = false;
}

async function submit() {
  submitting.value = true;
  try {
    if (isEdit.value && props.editTarget) {
      // 编辑模式：api_key 留空则不传，后端 PUT 是部分更新，保留原 key。
      const payload: Record<string, unknown> = {
        name: form.value.name.trim(),
        protocol: form.value.protocol,
        base_url: form.value.base_url.trim(),
        model: form.value.model.trim(),
        timeout_seconds: form.value.timeout_seconds,
        enabled: form.value.enabled,
        declared_context_tokens: toOptionalPositiveInteger(form.value.declared_context_tokens, "上下文窗口"),
        declared_max_output_tokens: toOptionalPositiveInteger(form.value.declared_max_output_tokens, "最大输出 tokens"),
        concurrency_levels: parseConcurrency(form.value.concurrency_levels),
      };
      if (form.value.api_key.trim()) payload.api_key = form.value.api_key.trim();
      const updated = await store.update(props.editTarget.id, payload);
      ElMessage.success(`模型已更新：${updated.name || updated.id}`);
      emit("updated", updated.id);
      closeDrawer();
      return;
    }
    const created = await store.create(buildPayload());
    ElMessage.success(`模型已添加：${created.name || created.id}`);
    emit("created", created.id);
    closeDrawer();
    resetForm();
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : String(err));
  } finally {
    submitting.value = false;
  }
}

async function removeModel() {
  if (!props.editTarget) return;
  try {
    await ElMessageBox.confirm(`确定删除模型 ${props.editTarget.name || props.editTarget.id}？相关任务记录不会删除。`, "删除确认", { type: "warning" });
  } catch {
    return;
  }
  deleting.value = true;
  try {
    await store.remove(props.editTarget.id);
    ElMessage.success("模型已删除");
    emit("deleted", props.editTarget.id);
    closeDrawer();
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : String(err));
  } finally {
    deleting.value = false;
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      fillFromTarget(props.editTarget, props.cloneFrom);
      void store.load();
    }
  },
);
</script>

<template>
  <el-drawer v-model="visible" :title="isEdit ? '编辑模型' : (isClone ? '复制模型' : '添加模型')" size="520px" class="model-editor-drawer" destroy-on-close>
    <el-alert
      class="model-editor__hint"
      type="warning"
      :closable="false"
      :title="isEdit ? 'API Key 留空表示保留原 Key；填写则覆盖。列表接口只返回脱敏后的 key。' : (isClone ? `正在复制「${cloneFrom?.name || cloneFrom?.id}」：API Key 留空将直接复用源模型 Key，请修改模型 ID 与目标地址。` : 'API Key 会写入本地 data/models.json，请确认不要提交该文件。列表接口只返回脱敏后的 key。')"
    />

    <el-form label-position="top" class="model-editor-form">
      <el-form-item label="模型 ID">
        <el-input v-model="form.id" placeholder="如：ms-enclave-glm52" :disabled="isEdit" />
        <div class="form-help">唯一标识，只能包含字母、数字、下划线、点和横线。</div>
      </el-form-item>
      <el-form-item label="显示名称">
        <el-input v-model="form.name" placeholder="如：ms-enclave / GLM-5.2" @blur="maybeFillId" />
      </el-form-item>
      <el-row :gutter="12">
        <el-col :span="12">
          <el-form-item label="协议">
            <el-select v-model="form.protocol" class="full-width">
              <el-option label="Chat Completions" value="chat_completions" />
              <el-option label="Responses" value="responses" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="启用状态">
            <el-switch v-model="form.enabled" active-text="启用" inactive-text="停用" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item label="Base URL">
        <el-input v-model="form.base_url" placeholder="如：http://10.182.17.2:1234/v1" />
      </el-form-item>
      <el-form-item label="API Key">
        <el-input v-model="form.api_key" :placeholder="isEdit ? '留空保留原 Key' : (isClone ? `留空复用 ${cloneFrom?.id} 的 Key` : '请输入 API Key')" show-password />
      </el-form-item>
      <el-form-item label="上游模型名称">
        <el-input v-model="form.model" placeholder="如：LKL-GLM-5.2-FP8" @blur="maybeFillId" />
      </el-form-item>
      <el-row :gutter="12">
        <el-col :span="12">
          <el-form-item label="超时时间（秒）">
            <el-input-number v-model="form.timeout_seconds" :min="1" :max="600" class="full-width" />
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="并发等级">
            <el-input v-model="form.concurrency_levels" placeholder="1,5,10,20" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-collapse>
        <el-collapse-item title="可选：声明模型能力" name="capability">
          <el-row :gutter="12">
            <el-col :span="12">
              <el-form-item label="上下文窗口 tokens">
                <el-input v-model="form.declared_context_tokens" placeholder="可选" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="最大输出 tokens">
                <el-input v-model="form.declared_max_output_tokens" placeholder="可选" />
              </el-form-item>
            </el-col>
          </el-row>
        </el-collapse-item>
      </el-collapse>
    </el-form>

    <el-alert
      v-if="testResult"
      class="model-editor__test"
      :type="testResult.ok ? 'success' : 'error'"
      :closable="false"
      show-icon
      :title="testResult.ok ? `连通性测试通过（HTTP ${testResult.http_status ?? 200} · ${testResult.latency_ms ?? '—'} ms）` : `连通性测试失败${testResult.http_status ? `（HTTP ${testResult.http_status}）` : ''}`"
      :description="testResult.ok ? [testResult.model_echo ? `返回模型: ${testResult.model_echo}` : '', testResult.preview ? `回复预览: ${testResult.preview}` : ''].filter(Boolean).join(' ｜ ') : (testResult.error || '请检查地址、模型名或 API Key')"
    />

    <template #footer>
      <div class="drawer-footer">
        <el-button v-if="isEdit" type="danger" plain :loading="deleting" @click="removeModel">删除</el-button>
        <el-button plain :loading="testing" @click="runConnectivityTest">测试连通性</el-button>
        <span class="drawer-footer__spacer"></span>
        <el-button @click="closeDrawer">取消</el-button>
        <el-button v-if="!isEdit" @click="resetForm">重置</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">{{ isEdit ? "保存修改" : "添加并选中" }}</el-button>
      </div>
    </template>
  </el-drawer>
</template>

<style scoped>
.drawer-footer__spacer {
  flex: 1 1 auto;
}
.model-editor__test {
  margin-top: 12px;
}
</style>
