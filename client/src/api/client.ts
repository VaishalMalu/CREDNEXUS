const API_BASE = '/api/v1';

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
  role: 'borrower' | 'credit_officer' | 'admin';
  preferred_language: 'en' | 'ta' | 'hi';
}

class ApiClient {
  private token: string | null = localStorage.getItem('crednexus_token');

  setToken(token: string | null) {
    this.token = token;
    if (token) localStorage.setItem('crednexus_token', token);
    else localStorage.removeItem('crednexus_token');
  }

  getToken(): string | null {
    return this.token;
  }

  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      ...(options.headers as Record<string, string> | undefined),
    };
    if (!(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
    }
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    if (!res.ok) {
      let msg = `Request failed (${res.status})`;
      try {
        const err = await res.json();
        msg = err.message || err.detail || msg;
      } catch {
        // ignore parse error
      }
      throw new Error(msg);
    }
    return res.json() as Promise<T>;
  }

  login(email: string, password: string) {
    return this.request<{ access_token: string; user: AuthUser }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
  }

  register(payload: { email: string; full_name: string; password: string; preferred_language: string }) {
    return this.request<{ access_token: string; user: AuthUser }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  me() {
    return this.request<AuthUser>('/auth/me');
  }

  updateLanguage(preferred_language: string) {
    return this.request<{ preferred_language: string }>('/auth/language', {
      method: 'PUT',
      body: JSON.stringify({ preferred_language }),
    });
  }

  listProducts() {
    return this.request<
      Array<{
        product_code: string;
        product_name: string;
        description: string;
        min_amount_inr: number;
        max_amount_inr: number;
        min_tenure_months: number;
        max_tenure_months: number;
        base_interest_rate_pct: number;
        collateral_free_limit_inr: number;
      }>
    >('/applications/products');
  }

  listApplications(params: { page?: number; status?: string; search?: string } = {}) {
    const qs = new URLSearchParams();
    if (params.page) qs.set('page', String(params.page));
    if (params.status) qs.set('status', params.status);
    if (params.search) qs.set('search', params.search);
    return this.request<{ items: any[]; total: number; page: number; page_size: number }>(
      `/applications/?${qs.toString()}`
    );
  }

  createApplication(payload: Record<string, unknown>) {
    return this.request<{ case_id: string; borrower_id: string; status: string }>('/applications/', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  extractDocumentPreview(docType: string, file: File) {
    const fd = new FormData();
    fd.append('data', file);
    return this.request<any>(
      `/documents/extract-preview?doc_type=${encodeURIComponent(docType)}`,
      { method: 'POST', body: fd }
    );
  }

  uploadDocument(caseId: string, docType: string, file: File, linkedGapId?: string) {
    const fd = new FormData();
    fd.append('data', file);
    const gapParam = linkedGapId ? `&linked_gap_id=${encodeURIComponent(linkedGapId)}` : '';
    return this.request<any>(
      `/documents/upload?case_id=${encodeURIComponent(caseId)}&doc_type=${encodeURIComponent(docType)}${gapParam}`,
      { method: 'POST', body: fd }
    );
  }

  getDocumentStatus(documentId: string) {
    return this.request<any>(`/documents/${encodeURIComponent(documentId)}/status`);
  }

  getDocumentExtraction(documentId: string) {
    return this.request<any>(`/documents/${encodeURIComponent(documentId)}/extraction`);
  }

  getDocumentEvidence(documentId: string) {
    return this.request<any>(`/documents/${encodeURIComponent(documentId)}/evidence`);
  }

  getCaseWorkspace(caseId: string) {
    return this.request<any>(`/underwriting/cases/${encodeURIComponent(caseId)}`);
  }

  runUnderwriting(caseId: string, changedModules: string[] | null = null) {
    return this.request<any>(`/underwriting/cases/${encodeURIComponent(caseId)}/run`, {
      method: 'POST',
      body: JSON.stringify({
        changed_modules: changedModules,
        trigger: changedModules ? 'delta_recalculation' : 'officer_full_run',
      }),
    });
  }

  requestEvidenceGap(caseId: string, payload: Record<string, unknown>) {
    return this.request<any>(`/underwriting/cases/${encodeURIComponent(caseId)}/evidence-gaps`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  simulateScenario(caseId: string, payload: Record<string, unknown>) {
    return this.request<any>(`/underwriting/cases/${encodeURIComponent(caseId)}/simulate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  submitDecision(caseId: string, payload: Record<string, unknown>) {
    return this.request<any>(`/underwriting/cases/${encodeURIComponent(caseId)}/decision`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  voiceInteract(payload: { case_id: string; language: string; consent_captured: boolean; message: string }) {
    return this.request<any>('/voice/interact', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  createVideoSession(payload: { case_id: string; consent_captured: boolean; language: string }) {
    return this.request<any>('/video/sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  listVideoSessions(caseId: string) {
    return this.request<any[]>(`/video/sessions/${encodeURIComponent(caseId)}`);
  }

  reviewVideoSession(videoSessionId: string, review_status: string, notes: string) {
    return this.request<any>(`/video/sessions/${encodeURIComponent(videoSessionId)}/review`, {
      method: 'POST',
      body: JSON.stringify({ review_status, notes }),
    });
  }

  listPolicies() {
    return this.request<any[]>('/admin/policies');
  }

  updatePolicy(policyId: string, threshold: string, is_active: boolean) {
    return this.request<any>(`/admin/policies/${encodeURIComponent(policyId)}`, {
      method: 'PUT',
      body: JSON.stringify({ threshold, is_active }),
    });
  }

  getMonitoring() {
    return this.request<any>('/admin/monitoring');
  }

  getAuditLogs() {
    return this.request<any[]>('/admin/audit-logs');
  }

  createAAConsent(caseId: string, fiTypes: string[] = ['DEPOSIT', 'GSTR', 'ITR', 'BUREAU']) {
    return this.request<any>('/aa/consent', {
      method: 'POST',
      body: JSON.stringify({ case_id: caseId, fi_types: fiTypes, consent_approved: true }),
    });
  }

  fetchAAData(caseId: string, consentId: string) {
    return this.request<any>('/aa/fetch', {
      method: 'POST',
      body: JSON.stringify({ case_id: caseId, consent_id: consentId }),
    });
  }

  getPolicyIntelligence() {
    return this.request<any>('/aa/policy-intelligence');
  }

  fetchDigiLocker(caseId: string) {
    return this.request<any>('/aa/digilocker/fetch', {
      method: 'POST',
      body: JSON.stringify({ case_id: caseId, consent_approved: true }),
    });
  }

  async fetchDocumentBlobUrl(documentId: string): Promise<string> {
    const headers: Record<string, string> = {};
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }
    const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}/file`, { headers });
    if (!res.ok) {
      throw new Error(`Unable to load document (${res.status})`);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  }
}

export const api = new ApiClient();
