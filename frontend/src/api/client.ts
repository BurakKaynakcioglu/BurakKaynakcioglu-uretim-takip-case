import axios from "axios";

export const api = axios.create({
  baseURL: "/api",
  paramsSerializer: (params) => {
    const searchParams = new URLSearchParams();
    for (const key of Object.keys(params)) {
      const param = params[key];
      if (param !== undefined && param !== null) {
        if (Array.isArray(param)) {
          param.forEach((value) => {
            searchParams.append(key, String(value));
          });
        } else {
          searchParams.append(key, String(param));
        }
      }
    }
    return searchParams.toString();
  },
});

// ── Tipler ──
export interface IssueBreakdown {
  rule_code: string;
  severity: string;
  category: string;
  count: number;
  suggested_action: string;
  is_systemic: boolean;
  sample_record_ids: number[];
}

export interface ImportSummary {
  batch_id: number;
  filename: string;
  total_rows: number;
  imported_rows: number;
  duplicate_rows: number;
  rejected_rows: number;
  suspect_rows: number;
  clean_rows: number;
  is_duplicate_file: boolean;
  message: string;
  issue_breakdown: IssueBreakdown[];
}

export interface ProductionRow {
  id: number;
  source_record_id: number | null;
  status: string;
  tarih: string | null;
  is_emri_no: string | null;
  is_istasyon_adi: string | null;
  stok_adi: string | null;
  vardiya: number | null;
  availability: number | null;
  performance: number | null;
  quality: number | null;
  oee: number | null;
  calisma_sure: number | null;
  durus_sure: number | null;
  planli_durus: number | null;
  plansiz_durus: number | null;
  uretilen: number | null;
  hatali: number | null;
  [key: string]: unknown;
}

export interface Issue {
  id: number;
  record_pk: number;
  source_record_id: number | null;
  rule_code: string;
  severity: string;
  category: string;
  fields: string;
  message: string;
  suggested_action: string;
  observed_value: string | null;
  suggested_value: string | null;
  is_systemic: boolean;
}

export interface SubmissionUnit {
  production_date: string;
  shift: number;
  machine_count: number;
  total_production_units: number;
  oe_value: number;
  record_count: number;
  status: string;
  submission_id: number | null;
  http_status: number | null;
  error_message: string | null;
  attempts: number;
}

export interface SubmitResult {
  total_units: number;
  success_count: number;
  failed_count: number;
  skipped_count: number;
  details: SubmissionUnit[];
}

export interface SubmitHistoryEntry {
  id: number;
  production_date: string;
  shift: number;
  status: string;
  submission_id: number | null;
  http_status: number | null;
  attempts: number;
  record_count: number;
  payload: Record<string, unknown> | null;
  response: Record<string, unknown> | null;
  error_message: string | null;
  submitted_at: string | null;
}

export interface FilterValues {
  date_from?: string;
  date_to?: string;
  shifts?: number[];
  stations?: string[];
  product?: string;
  oee_min?: number;
  oee_max?: number;
  only_problematic?: boolean;
  status?: string[];
}

export interface CsvPreviewResult {
  filename: string;
  total_rows: number;
  columns: { key: string; label: string }[];
  preview: { raw: Record<string, string>; normalized: Record<string, unknown> }[];
}

export interface RecordsResult {
  total: number;
  items: ProductionRow[];
}

export interface FilterOptions {
  stations: string[];
  products: string[];
  date_min: string | null;
  date_max: string | null;
  shifts: number[];
}

export interface ValidationSummary {
  by_rule: {
    rule_code: string;
    severity: string;
    category: string;
    is_systemic: boolean;
    count: number;
  }[];
  status_counts: Record<string, number>;
  total_records: number;
}

export interface ValidationRuleDetail {
  code: string;
  severity: string;
  category: string;
  action: string;
  description: string;
}

export interface RecordDetailResult {
  record: ProductionRow;
  issues: Issue[];
  audit: {
    id: number;
    field: string;
    old_value: string | null;
    new_value: string | null;
    action: string;
    actor: string;
    timestamp: string;
  }[];
}

export interface SubmitConfig {
  submit_url: string;
  api_key_set: boolean;
  api_key_masked: string;
  verify_ssl: boolean;
  max_retries: number;
}

// ── Çağrılar ──
export const previewCsv = async (file: File): Promise<CsvPreviewResult> => {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post("/import/preview", fd);
  return data;
};

export const uploadCsv = async (
  file: File,
  onProgress?: (pct: number) => void,
): Promise<ImportSummary> => {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post("/import", fd, {
    onUploadProgress: (e) => {
      if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100));
    },
  });
  return data;
};

export const getMetrics = async (f: FilterValues): Promise<any> =>
  (await api.get("/metrics", { params: f })).data;

export const getRecords = async (
  f: FilterValues,
  limit = 100,
  offset = 0,
): Promise<RecordsResult> =>
  (await api.get("/records", { params: { ...f, limit, offset } })).data;

export const getFilterOptions = async (): Promise<FilterOptions> =>
  (await api.get("/records/options")).data;

export const getIssues = async (params: {
  severity?: string[];
  rule_code?: string;
  systemic_only?: boolean;
  limit?: number;
}): Promise<Issue[]> =>
  (await api.get("/validation/issues", { params })).data;

export const getValidationSummary = async (): Promise<ValidationSummary> =>
  (await api.get("/validation/summary")).data;

export const getRules = async (): Promise<ValidationRuleDetail[]> =>
  (await api.get("/validation/rules")).data;

export const getRecordDetail = async (pk: number): Promise<RecordDetailResult> =>
  (await api.get(`/validation/record/${pk}`)).data;

export const fixRecord = async (
  pk: number,
  updates: Record<string, unknown>,
): Promise<RecordDetailResult> =>
  (await api.post(`/validation/record/${pk}/fix`, { updates, actor: "user" })).data;

export const rejectRecord = async (pk: number): Promise<RecordDetailResult> =>
  (await api.post(`/validation/record/${pk}/reject`, { actor: "user" })).data;

export const approveRecord = async (pk: number): Promise<RecordDetailResult> =>
  (await api.post(`/validation/record/${pk}/approve`, { actor: "user" })).data;

export const getSubmitUnits = async (): Promise<SubmissionUnit[]> =>
  (await api.get("/submit/units")).data;

export const getSubmitConfig = async (): Promise<SubmitConfig> =>
  (await api.get("/submit/config")).data;

export const runSubmit = async (forceResend = false): Promise<SubmitResult> =>
  (await api.post("/submit", null, { params: { force_resend: forceResend } })).data;

export const getSubmitHistory = async (): Promise<SubmitHistoryEntry[]> =>
  (await api.get("/submit/history")).data;

// Filtreyi query string'e çevirip indirme linki üretir (Excel export)
export const buildExportUrl = (f: FilterValues) => {
  const p = new URLSearchParams();
  Object.entries(f).forEach(([k, v]) => {
    if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length)) return;
    if (Array.isArray(v)) v.forEach((x) => p.append(k, String(x)));
    else p.append(k, String(v));
  });
  return `/api/records/export.xlsx?${p.toString()}`;
};
