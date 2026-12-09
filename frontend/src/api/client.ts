import type {
  AssessmentContextResponse,
  ComplianceChecklist,
  ComplianceEvaluation,
  ComplianceEvaluationListItem,
  ComplianceOverview,
  CompliancePolicy,
  ComplianceReviewRecord,
  ObservationFilters,
  ObservationQueryResponse,
  AssessmentsResponse,
  AssessmentCompletionResponse,
  AlertDetailResponse,
  AuthUser,
  ExperimentalSafetyDetectResponse,
  ImageAssessmentParams,
  InsurancePreviewRequest,
  InsurancePreviewResponse,
  ObservationDetailResponse,
  PendingAssessmentContext,
  SafetyAnalyticsResponse,
  FindingObservationFilters,
  FindingObservationListResponse,
  SafetyCaseFilters,
  SafetyCaseListResponse,
  SafetyCaseResponse,
  SafetyReport,
  SafetyReportFilters,
  TokenResponse,
  WorkAreaPolicyAssignment,
  WorkAreaRecurrenceResponse,
} from '../types';

import { insuranceValidationError } from '../utils/insurancePreview.ts';
import { isComplianceAnalytics } from '../utils/complianceDashboard.ts';
import { isInsuranceAnalytics } from '../utils/insuranceDashboard.ts';
import type { ConsolidatedReport, ReportSelection } from '../types/reporting';
import { consolidatedFilename, isConsolidatedReport, isFingerprint, reportSelection, sameReportSelection } from '../utils/consolidatedReporting.ts';
import type { InsuranceHistoryPage, InsuranceAssessmentSummary, InsuranceAssessment, InsuranceCreateInput, InsuranceDraft, InsuranceDraftRevision, InsuranceHumanReview, InsurancePage, InsuranceReviewInput, InsuranceUpdateInput } from '../types';

const TOKEN_KEY = 'safesite.access_token';

export async function fetchComplianceObservationQueue(filters: import('../types').ComplianceQueueFilters = {}, signal?: AbortSignal): Promise<import('../types').ComplianceQueuePage> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined && value !== '') query.set(key, String(value)); });
  const response = await apiFetch(`/compliance/observations?${query}`, { signal });
  if (!response.ok) throw new ApiError(response.status, await parseError(response, 'Compliance queue unavailable'));
  const page = await response.json() as import('../types').ComplianceQueuePage;
  if (!page || !Array.isArray(page.items) || !Number.isInteger(page.total) || page.total < 0 || !Number.isInteger(page.limit) || page.limit < 1 || !Number.isInteger(page.offset) || page.offset < 0 || page.items.length > page.limit || new Set(page.items.map(item => item?.observation?.observation_id)).size !== page.items.length || page.items.some(item => !item?.observation?.observation_id || !['not_checked', 'evaluated', 'reviewed'].includes(item.workflow_status) || (item.workflow_status !== 'not_checked' && !item.latest_evaluation?.evaluation_id) || (item.latest_evaluation && item.latest_evaluation.observation_id !== item.observation.observation_id) || (item.workflow_status === 'not_checked' && item.latest_evaluation !== null))) {
    throw new ApiError(502, 'Invalid Compliance queue response');
  }
  return page;
}

async function checkReportingResponse(response: Response): Promise<void> {
  if (response.ok) return;
  let code = 'request_failed';
  try {
    const body = await response.json() as { detail?: { code?: unknown } };
    if (body.detail?.code === 'source_changed') code = 'source_changed';
  } catch { /* Untrusted error text is never displayed. */ }
  throw new ReportingApiError(response.status, code);
}

export async function previewConsolidatedReport(selection: ReportSelection, signal?: AbortSignal): Promise<ConsolidatedReport> {
  const selected = reportSelection(selection);
  const response = await apiFetch('/reports/consolidated/preview', { method: 'POST', signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(selected) });
  await checkReportingResponse(response);
  if (!response.headers.get('content-type')?.toLowerCase().includes('application/json')) throw new ReportingApiError(502, 'unsupported_report');
  let value: unknown;
  try { value = await response.json(); } catch { throw new ReportingApiError(502, 'unsupported_report'); }
  if (!isConsolidatedReport(value) || !sameReportSelection(value.selection, selected)
      || (selected.kind !== 'incident' ? value.identity.observation_id !== selected.observation_id
        || (selected.compliance_evaluation_id != null && value.compliance.evaluation_id !== selected.compliance_evaluation_id)
        : value.identity.incident_id !== selected.incident_id
        || (selected.insurance_assessment_id != null && value.insurance.assessment_id !== selected.insurance_assessment_id))) {
    throw new ReportingApiError(502, 'unsupported_report');
  }
  return value;
}

export async function downloadConsolidatedReport(selection: ReportSelection, fingerprint: string, signal?: AbortSignal): Promise<{ blob: Blob; filename: string }> {
  if (!isFingerprint(fingerprint)) throw new ReportingApiError(422, 'invalid_fingerprint');
  const response = await apiFetch('/reports/consolidated/download', { method: 'POST', signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ selection: reportSelection(selection), expected_source_fingerprint: fingerprint }) });
  await checkReportingResponse(response);
  if (response.headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/pdf') throw new ReportingApiError(502, 'unsupported_report');
  const blob = await response.blob();
  if (await blob.slice(0, 5).text() !== '%PDF-') throw new ReportingApiError(502, 'unsupported_report');
  return { blob, filename: consolidatedFilename(response.headers.get('content-disposition')) };
}

export async function queryObservations(filters: ObservationFilters = {}, signal?: AbortSignal): Promise<ObservationQueryResponse> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  const res = await apiFetch(`/observation-query?${query}`, { signal });
  const contentType = res.headers.get('content-type')?.toLowerCase() ?? '';
  if (!contentType.includes('application/json')) {
    throw new ApiError(res.status, `Safety Incidents API returned a non-JSON response (HTTP ${res.status}). Check the /observation-query proxy to http://127.0.0.1:8000 and restart the frontend dev server if needed.`);
  }
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Unable to query observations'));
  try {
    return await res.json() as ObservationQueryResponse;
  } catch {
    throw new ApiError(res.status, 'Safety Incidents API returned invalid JSON. Check the backend response and try again.');
  }
}

export async function fetchAssessmentContext(id: number): Promise<AssessmentContextResponse> {
  const res = await apiFetch(`/assessments/${id}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Unable to load assessment'));
  return await res.json() as AssessmentContextResponse;
}

export async function correctAssessmentContext(id: number, expected_revision: number, context: Required<PendingAssessmentContext>): Promise<AssessmentContextResponse> {
  const res = await apiFetch(`/assessments/${id}/context`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ expected_revision, ...context }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Unable to correct assessment'));
  return await res.json() as AssessmentContextResponse;
}
const SESSION_EXPIRED_EVENT = 'safesite:session-expired';

export function getAccessToken(): string | null {
  return typeof window === 'undefined' ? null : window.localStorage.getItem(TOKEN_KEY);
}

export function storeAccessToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearAccessToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  readonly status: number;
  readonly fieldErrors: Record<string, string>;
  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

export class ReportingApiError extends ApiError {
  readonly code: string;
  constructor(status: number, code: string) { super(status, 'Consolidated report request failed'); this.code = code; }
}

async function parseError(res: Response, fallback: string): Promise<string> {
  try {
    const body = await res.json() as { detail?: string | { message?: string } };
    if (typeof body.detail === 'string') return body.detail;
    return body.detail?.message || fallback;
  } catch {
    return fallback;
  }
}

export async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getAccessToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const res = await fetch(input, { ...init, headers });
  if (res.status === 401) {
    clearAccessToken();
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
  return res;
}

export async function signup(email: string, password: string): Promise<AuthUser> {
  const res = await fetch('/auth/signup', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Signup failed'));
  return await res.json() as AuthUser;
}

export async function login(email: string, password: string): Promise<TokenResponse> {
  const res = await fetch('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Login failed'));
  return await res.json() as TokenResponse;
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  const res = await apiFetch('/auth/me');
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Session is no longer valid'));
  return await res.json() as AuthUser;
}

async function parseComplianceJson<T>(res: Response, fallback: string): Promise<T> {
  const contentType = res.headers.get('content-type')?.toLowerCase() ?? '';
  if (!contentType.includes('application/json')) {
    throw new ApiError(res.status, `Policy Checklist API returned a non-JSON response (HTTP ${res.status}). Check that the /compliance Vite proxy targets FastAPI at http://127.0.0.1:8000.`);
  }
  if (!res.ok) throw new ApiError(res.status, await parseError(res, fallback));
  try {
    return await res.json() as T;
  } catch {
    throw new ApiError(res.status, 'Policy Checklist API returned invalid JSON. Check the backend response and try again.');
  }
}

export async function fetchCompliancePolicies(): Promise<CompliancePolicy[]> {
  const res = await apiFetch('/compliance/policies');
  return await parseComplianceJson<CompliancePolicy[]>(res, 'Unable to load policy catalog');
}

export async function fetchObservationComplianceChecklist(observationId: string, signal?: AbortSignal): Promise<ComplianceChecklist> {
  const res = await apiFetch(`/compliance/observations/${encodeURIComponent(observationId)}/checklist`, { signal });
  return await parseComplianceJson<ComplianceChecklist>(res, 'Unable to evaluate policy checklist');
}

export async function previewInsuranceObservation(observationId: string, input: InsurancePreviewRequest): Promise<InsurancePreviewResponse> {
  const res = await apiFetch(`/insurance/observations/${encodeURIComponent(observationId)}/preview`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
  });
  const contentType = res.headers.get('content-type')?.toLowerCase() ?? '';
  if (!contentType.includes('application/json')) {
    throw new ApiError(res.status, `Insurance preview returned a non-JSON response (HTTP ${res.status}). Check that the backend API proxy is available.`);
  }
  if (!res.ok) {
    const error = insuranceValidationError(await res.json().catch(() => null));
    throw new ApiError(res.status, error.message, error.fields);
  }
  try {
    return await res.json() as InsurancePreviewResponse;
  } catch {
    throw new ApiError(res.status, 'Insurance preview returned invalid JSON. Try again or contact the administrator.');
  }
}

async function insuranceRequest<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await apiFetch(path, { method, ...(body === undefined ? {} : {
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }) });
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new ApiError(response.status, 'Insurance API returned a non-JSON response. Check the backend connection.');
  }
  let result: unknown;
  try { result = await response.json(); }
  catch { throw new ApiError(response.status, 'Insurance API returned invalid JSON. Retry without changing the pending action.'); }
  if (!response.ok) {
    const error = insuranceValidationError(result);
    throw new ApiError(response.status, error.message, error.fields);
  }
  return result as T;
}

export function listInsuranceIncidents(filters: { q?: string; observation_id?: string; limit?: number; offset?: number } = {}) {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  return insuranceRequest<InsurancePage<InsuranceDraft>>(`/insurance/incidents?${query}`);
}
export const fetchInsuranceDraft = (id: string) => insuranceRequest<InsuranceDraft>(`/insurance/incidents/${encodeURIComponent(id)}`);
export const fetchInsuranceDraftRevisions = (id: string) => insuranceRequest<InsurancePage<InsuranceDraftRevision>>(`/insurance/incidents/${encodeURIComponent(id)}/draft-revisions`);
export const createInsuranceIncident = (input: InsuranceCreateInput, key: string) => insuranceRequest<InsuranceDraftRevision>('/insurance/incidents', 'POST', { ...input, idempotency_key: key });
export const updateInsuranceDraft = (id: string, input: InsuranceUpdateInput, key: string) => insuranceRequest<InsuranceDraftRevision>(`/insurance/incidents/${encodeURIComponent(id)}/draft`, 'PUT', { ...input, idempotency_key: key });
export const fetchInsuranceAssessments = (id: string) => insuranceRequest<InsurancePage<InsuranceAssessment>>(`/insurance/incidents/${encodeURIComponent(id)}/assessments`);
export const fetchInsuranceAssessment = (id: string) => insuranceRequest<InsuranceAssessment>(`/insurance/assessments/${encodeURIComponent(id)}`);
export const saveInsuranceAssessment = (id: string, revision: number, key: string) => insuranceRequest<InsuranceAssessment>(`/insurance/incidents/${encodeURIComponent(id)}/assessments`, 'POST', { expected_draft_revision: revision, idempotency_key: key });
export const submitInsuranceReview = (id: string, input: InsuranceReviewInput, key: string) => insuranceRequest<InsuranceHumanReview>(`/insurance/assessments/${encodeURIComponent(id)}/reviews`, 'POST', { ...input, idempotency_key: key });
export const fetchInsuranceReviews = (id: string) => insuranceRequest<InsurancePage<InsuranceHumanReview>>(`/insurance/assessments/${encodeURIComponent(id)}/reviews`);

export async function fetchWorkAreaPolicyAssignments(workArea?: string): Promise<{ items: WorkAreaPolicyAssignment[]; total: number }> {
  const query = new URLSearchParams();
  if (workArea?.trim()) query.set('work_area', workArea.trim());
  const suffix = query.size ? `?${query.toString()}` : '';
  return await parseComplianceJson(await apiFetch(`/compliance/work-area-policies${suffix}`), 'Unable to load work-area policy configuration');
}

export async function configureWorkAreaPolicy(input: Pick<WorkAreaPolicyAssignment, 'work_area' | 'rule_id' | 'applicability' | 'source_reference'> & { required_components?: string[] | null }): Promise<WorkAreaPolicyAssignment> {
  return await parseComplianceJson(await apiFetch('/compliance/work-area-policies', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
  }), 'Unable to save work-area policy configuration');
}

export async function verifyWorkAreaPolicyAssignment(assignmentId: number): Promise<WorkAreaPolicyAssignment> {
  return await parseComplianceJson(await apiFetch(`/compliance/work-area-policies/${assignmentId}/verify`, { method: 'POST' }), 'Unable to verify work-area policy configuration');
}

export async function saveWorkAreaPolicySelection(items: import('../utils/policySelection').SelectionItem[]): Promise<{ items: WorkAreaPolicyAssignment[]; total: number }> {
  return await parseComplianceJson(await apiFetch('/compliance/work-area-policy-selection', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ items }),
  }), 'Unable to save policy selection; no complete save has been confirmed');
}

export async function fetchWorkAreaPolicyHistory(assignmentId: number): Promise<{ items: WorkAreaPolicyAssignment[]; total: number }> {
  return await parseComplianceJson(await apiFetch(`/compliance/work-area-policies/${assignmentId}/history`), 'Unable to load policy assignment history');
}

export async function saveComplianceEvaluation(observationId: string, idempotencyKey: string): Promise<ComplianceEvaluation> {
  return await parseComplianceJson(await apiFetch(`/compliance/observations/${encodeURIComponent(observationId)}/evaluations`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ idempotency_key: idempotencyKey }),
  }), 'Unable to save compliance evaluation');
}

export async function fetchComplianceEvaluations(filters: { observation_id?: string; evaluation_status?: 'completed' | 'needs_review'; limit?: number; offset?: number } = {}, signal?: AbortSignal): Promise<{ items: ComplianceEvaluationListItem[]; total: number; limit: number; offset: number }> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  return await parseComplianceJson(await apiFetch(`/compliance/evaluations?${query.toString()}`, { signal }), 'Unable to load compliance records');
}

export async function fetchComplianceOverview(): Promise<ComplianceOverview> {
  return await parseComplianceJson(await apiFetch('/compliance/overview'), 'Unable to load compliance overview');
}

export async function fetchComplianceEvaluation(evaluationId: string, signal?: AbortSignal): Promise<ComplianceEvaluation> {
  return await parseComplianceJson(await apiFetch(`/compliance/evaluations/${encodeURIComponent(evaluationId)}`, { signal }), 'Unable to load compliance evaluation');
}

export type ComplianceReviewInput =
  | { idempotency_key: string; review_kind: 'manual_assessment'; compliance_status: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | 'NOT_CHECKED'; note: string; evidence_reference?: string }
  | { idempotency_key: string; review_kind?: 'decision'; decision: ComplianceReviewRecord['decision']; note: string; evidence_reference?: string }
  | { idempotency_key: string; review_kind: 'positive_inspection'; inspection_result: NonNullable<ComplianceReviewRecord['inspection_result']>; note: string; evidence_reference: string };

export async function submitComplianceReview(evaluationResultId: number, input: ComplianceReviewInput): Promise<ComplianceReviewRecord> {
  return await parseComplianceJson(await apiFetch(`/compliance/evaluation-results/${evaluationResultId}/reviews`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
  }), 'Unable to record compliance review');
}

export interface ObservationsResult {
  data: ObservationDetailResponse[];
  isDatabaseConfigured: boolean;
  error: string | null;
}

export async function checkBackendHealth(): Promise<boolean> {
  try {
    const res = await fetch('/health', { method: 'GET' });
    if (!res.ok) return false;
    const body = await res.json();
    return body.status === 'ok';
  } catch {
    return false;
  }
}

export async function submitImageAssessment(
  file: File,
  params: ImageAssessmentParams
): Promise<AssessmentsResponse> {
  const searchParams = new URLSearchParams();
  if (params.observation_id?.trim()) {
    searchParams.append('observation_id', params.observation_id.trim());
  }
  if (params.work_area?.trim()) {
    searchParams.append('work_area', params.work_area.trim());
  }
  if (params.people_count !== undefined && !isNaN(params.people_count)) {
    searchParams.append('people_count', params.people_count.toString());
  }
  if (params.duration_minutes !== undefined && !isNaN(params.duration_minutes)) {
    searchParams.append('duration_minutes', params.duration_minutes.toString());
  }
  if (params.repeated_count !== undefined && !isNaN(params.repeated_count)) {
    searchParams.append('repeated_count', params.repeated_count.toString());
  }

  const queryString = searchParams.toString();
  const url = `/assessments/image${queryString ? `?${queryString}` : ''}`;

  const formData = new FormData();
  formData.append('file', file, file.name);

  const res = await apiFetch(url, {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    throw new ApiError(res.status, await parseError(res, `Assessment failed (HTTP ${res.status})`));
  }

  return (await res.json()) as AssessmentsResponse;
}

export async function fetchObservations(
  limit: number = 20,
  offset: number = 0
): Promise<ObservationsResult> {
  try {
    const res = await apiFetch(`/observations?limit=${limit}&offset=${offset}`);
    if (res.status === 401) throw new ApiError(401, 'Session expired');
    if (res.status === 503) {
      return {
        data: [],
        isDatabaseConfigured: false,
        error: null,
      };
    }
    if (!res.ok) {
      let msg = `Failed to fetch observations (HTTP ${res.status})`;
      try {
        const body = await res.json();
        if (body.detail) msg = body.detail;
      } catch {
        // Fallback
      }
      return {
        data: [],
        isDatabaseConfigured: true,
        error: msg,
      };
    }
    const data = (await res.json()) as ObservationDetailResponse[];
    return {
      data,
      isDatabaseConfigured: true,
      error: null,
    };
  } catch (err) {
    return {
      data: [],
      isDatabaseConfigured: true,
      error: err instanceof Error ? err.message : 'Network error fetching observations',
    };
  }
}

export async function fetchObservationDetail(
  observationId: string
): Promise<ObservationDetailResponse> {
  const res = await apiFetch(`/observations/${encodeURIComponent(observationId)}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, `Observation not found (HTTP ${res.status})`));
  return (await res.json()) as ObservationDetailResponse;
}

export async function updateObservationWorkArea(observationId: string, workArea: string): Promise<ObservationDetailResponse> {
  const res = await apiFetch(`/observations/${encodeURIComponent(observationId)}/work-area`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ work_area: workArea }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to save work area'));
  return await res.json() as ObservationDetailResponse;
}

export async function completePendingAssessment(
  assessmentId: number,
  context: PendingAssessmentContext
): Promise<AssessmentCompletionResponse> {
  const res = await apiFetch(`/assessments/${assessmentId}/complete`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(context),
  });
  if (!res.ok) {
    let message = `Assessment completion failed (HTTP ${res.status})`;
    try {
      const body = await res.json() as { detail?: string | { message?: string } };
      if (typeof body.detail === 'string') message = body.detail;
      else if (body.detail?.message) message = body.detail.message;
    } catch {
      // Keep the HTTP fallback if the response is not JSON.
    }
    throw new ApiError(res.status, message);
  }
  return await res.json() as AssessmentCompletionResponse;
}

export function getObservationImageUrl(
  observationId: string,
  variant: 'original' | 'annotated'
): string {
  return `/observations/${encodeURIComponent(observationId)}/image/${variant}`;
}

export async function fetchObservationImage(
  observationId: string,
  variant: 'original' | 'annotated',
  signal?: AbortSignal,
): Promise<string> {
  const res = await apiFetch(getObservationImageUrl(observationId, variant), { signal });
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Image unavailable'));
  const blob = await res.blob();
  signal?.throwIfAborted();
  return URL.createObjectURL(blob);
}

export async function fetchAlerts(observationId?: string): Promise<AlertDetailResponse[]> {
  const url = observationId ? `/alerts?observation_id=${encodeURIComponent(observationId)}` : '/alerts';
  const res = await apiFetch(url);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to load alerts'));
  return await res.json() as AlertDetailResponse[];
}

export async function fetchSafetyCases(filters: SafetyCaseFilters = {}): Promise<SafetyCaseListResponse> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  const res = await apiFetch(`/safety-cases${query.size ? `?${query}` : ''}`);
  return await parseSafetyCaseResponse<SafetyCaseListResponse>(res, 'Failed to load safety cases');
}

export async function fetchSafetyCase(observationId: string): Promise<SafetyCaseResponse> {
  const res = await apiFetch(`/safety-cases/${encodeURIComponent(observationId)}`);
  return await parseSafetyCaseResponse<SafetyCaseResponse>(res, 'Failed to load safety case');
}

async function parseSafetyCaseResponse<T>(res: Response, fallback: string): Promise<T> {
  const contentType = res.headers.get('content-type')?.toLowerCase() ?? '';
  if (!contentType.includes('application/json')) {
    throw new ApiError(res.status, `Safety Cases API returned a non-JSON response (HTTP ${res.status}). Check the /safety-cases Vite proxy and backend route.`);
  }
  if (!res.ok) throw new ApiError(res.status, await parseError(res, fallback));
  try { return await res.json() as T; }
  catch { throw new ApiError(res.status, 'Safety Cases API returned invalid JSON. Check the backend response and try again.'); }
}

export async function updateAlertStatus(
  alertId: number,
  status: 'acknowledged' | 'resolved' | 'dismissed'
): Promise<AlertDetailResponse> {
  const res = await apiFetch(`/alerts/${alertId}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Alert update failed'));
  return await res.json() as AlertDetailResponse;
}

export async function fetchZoneAnalytics(filters: Pick<FindingObservationFilters, 'start' | 'end'> = {}): Promise<SafetyAnalyticsResponse> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  const res = await apiFetch(`/analytics/zones${query.size ? `?${query}` : ''}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to load zone analytics'));
  return await res.json() as SafetyAnalyticsResponse;
}

export async function fetchFindingObservations(filters: FindingObservationFilters = {}): Promise<FindingObservationListResponse> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) query.set(key, String(value)); });
  const res = await apiFetch(`/analytics/finding-observations${query.size ? `?${query}` : ''}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to load supporting observations'));
  return await res.json() as FindingObservationListResponse;
}

export async function fetchWorkAreaRecurrence(start?: string, end?: string): Promise<WorkAreaRecurrenceResponse> {
  const query = new URLSearchParams();
  if (start) query.set('start', start);
  if (end) query.set('end', end);
  const url = `/analytics/work-area-recurrence${query.size ? `?${query}` : ''}`;
  const res = await apiFetch(url);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to load work-area recurrence'));
  return await res.json() as WorkAreaRecurrenceResponse;
}

export async function fetchReportWorkAreas(): Promise<string[]> {
  const res = await apiFetch('/reports/work-areas');
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to load work areas'));
  return (await res.json() as { work_areas: string[] }).work_areas;
}

function reportQuery(filters: SafetyReportFilters): string {
  const query = new URLSearchParams();
  query.set('scope', filters.scope);
  if (filters.start) query.set('start', filters.start);
  if (filters.end) query.set('end', filters.end);
  if (filters.scope === 'selected') {
    filters.workAreas.forEach((name) => query.append('work_area', name));
    if (filters.includeUnassigned) query.set('include_unassigned', 'true');
  }
  return query.toString();
}

export async function fetchSafetyReport(filters: SafetyReportFilters): Promise<SafetyReport> {
  const res = await apiFetch(`/reports/safety?${reportQuery(filters)}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to generate report preview'));
  return await res.json() as SafetyReport;
}

export async function downloadSafetyReport(filters: SafetyReportFilters): Promise<void> {
  const res = await apiFetch(`/reports/safety.pdf?${reportQuery(filters)}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res, 'Failed to download PDF report'));
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const disposition = res.headers.get('Content-Disposition') || '';
  const filename = disposition.match(/filename="([^"]+)"/)?.[1] || 'SafeSite_Safety_Report.pdf';
  const anchor = document.createElement('a');
  anchor.href = url; anchor.download = filename; document.body.appendChild(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function submitExperimentalSafetyDetect(
  file: File,
  params?: ImageAssessmentParams
): Promise<ExperimentalSafetyDetectResponse> {
  const searchParams = new URLSearchParams();
  if (params?.work_area?.trim()) {
    searchParams.append('work_area', params.work_area.trim());
  }
  if (params?.people_count !== undefined && !isNaN(params.people_count)) {
    searchParams.append('people_count', params.people_count.toString());
  }
  if (params?.duration_minutes !== undefined && !isNaN(params.duration_minutes)) {
    searchParams.append('duration_minutes', params.duration_minutes.toString());
  }
  if (params?.repeated_count !== undefined && !isNaN(params.repeated_count)) {
    searchParams.append('repeated_count', params.repeated_count.toString());
  }

  const queryString = searchParams.toString();
  const url = `/experimental/safety/detect${queryString ? `?${queryString}` : ''}`;

  const formData = new FormData();
  formData.append('file', file, file.name);

  const res = await apiFetch(url, {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    let errorDetail = `Detection failed (HTTP ${res.status})`;
    try {
      const errJson = await res.json();
      if (errJson && errJson.detail) {
        errorDetail = errJson.detail;
      }
    } catch {
      // Non-JSON response
    }
    throw new Error(errorDetail);
  }

  return (await res.json()) as ExperimentalSafetyDetectResponse;
}

export async function fetchComplianceAnalytics(filters: import('../types').ComplianceAnalyticsFilters = {}): Promise<import('../types').ComplianceAnalytics> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined) params.set(key, value); });
  const response = await apiFetch(`/compliance/analytics?${params}`);
  if (!response.ok) throw new ApiError(response.status, await parseError(response, 'Compliance analytics unavailable'));
  const data = await response.json();
  if (!isComplianceAnalytics(data)) {
    throw new ApiError(502, 'Unsupported Compliance analytics response');
  }
  return data as import('../types').ComplianceAnalytics;
}

export async function fetchInsuranceAnalytics(filters: import('../types').InsuranceAnalyticsFilters = {}): Promise<import('../types').InsuranceAnalytics> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key,value]) => { if (value !== undefined) params.set(key,value); });
  const response = await apiFetch(`/insurance/analytics?${params}`);
  if (!response.ok) throw new ApiError(response.status, await parseError(response,'Insurance analytics unavailable'));
  let data: unknown;
  try { data = await response.json(); } catch { throw new ApiError(502,'Invalid Insurance analytics response'); }
  if (!isInsuranceAnalytics(data)) throw new ApiError(502,'Unsupported or incomplete Insurance analytics response');
  return data;
}

export const fetchInsuranceDraftRevisionPage = (id: string, before?: number) => insuranceRequest<InsuranceHistoryPage<InsuranceDraftRevision>>(`/insurance/incidents/${encodeURIComponent(id)}/draft-revisions?limit=20${before === undefined ? "" : `&before=${before}`}`);

export const fetchInsuranceAssessmentPage = (id: string, before?: number) => insuranceRequest<InsuranceHistoryPage<InsuranceAssessmentSummary>>(`/insurance/incidents/${encodeURIComponent(id)}/assessments?limit=20${before === undefined ? "" : `&before=${before}`}`);
