// Typed PayLink API Client with Live X-Correlation-ID & Security Telemetry Ring Buffer

export interface ApiTraceEntry {
  id: string;
  timestamp: string;
  method: string;
  path: string;
  status: number;
  latencyMs: number;
  correlationId: string | null;
  robotsTag: string | null;
  etag: string | null;
  ok: boolean;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  correlationId: string | null;

  constructor(
    status: number,
    code: string,
    message: string,
    details: unknown = null,
    correlationId: string | null = null
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.correlationId = correlationId;
  }
}

export interface HealthResponse {
  app: string;
  database: string;
  version: string;
  broker: string;
  billers?: Record<string, string>;
}

export interface UserProfile {
  user_id: string;
  wallet_id: string | null;
  full_name: string;
  email: string | null;
  phone_number: string;
  national_id_masked: string | null;
  role: 'CUSTOMER' | 'AGENT' | 'SUPPORT' | 'ADMIN';
  status: string;
  verification_level: 'BASIC' | 'VERIFIED';
  blocked_until: string | null;
  locale: 'en-US' | 'ar-EG' | string;
  available_balance: string;
  held_balance: string;
  terminal_id: string | null;
  shop_name: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  payment_id: string;
  payment_reference: string;
  channel: string;
  recipient_address: string;
  template_code: string;
  rendered_message: string;
  delivery_status: string;
  attempt_count: number;
  last_error: string | null;
  created_at: string;
}

export interface CreateBillerPayload {
  code: string;
  name: string;
  category: string;
  protocol_type: string;
  endpoint_url: string;
  active_api_version: string;
  service_code: string;
  service_display_name: string;
  required_input_fields: Record<string, { regex?: string; label?: string }>;
  min_amount: string;
  max_amount: string;
}

export interface BillerServiceItem {
  id: string;
  service_code: string;
  display_name: string;
  min_amount: string;
  max_amount: string;
  required_input_fields: Record<string, { regex?: string; label?: string }>;
  is_active: boolean;
}

export interface BillerItem {
  id: string;
  code: string;
  name: string;
  category: string;
  protocol_type: string;
  active_api_version: string;
  endpoint_url?: string;
  is_active: boolean;
  services: BillerServiceItem[];
}

export interface PublicCatalogResponse {
  '@context': string;
  '@type': string;
  name: string;
  currenciesAccepted: string;
  billers: BillerItem[];
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user_id: string;
  wallet_id: string | null;
  full_name?: string;
  email?: string | null;
  phone_number?: string;
  role: 'CUSTOMER' | 'AGENT' | 'SUPPORT' | 'ADMIN';
  verification_level: 'BASIC' | 'VERIFIED';
  terminal_id: string | null;
}

export interface WalletView {
  wallet_id: string;
  user_id: string;
  currency: string;
  available_balance: string;
  held_balance: string;
}

export interface LedgerTransaction {
  id: string;
  ledger_bucket: string;
  entry_type: string;
  amount: string;
  reference_id: string;
  correlation_id: string;
  created_at: string;
}

export interface InquiryResponse {
  biller_code: string;
  biller_name: string;
  service_code: string;
  category: string;
  customer_name: string;
  inquiry_reference: string;
  bill_amount: string;
  service_fee: string;
  total_amount: string;
  currency: string;
}

export interface PaymentReceipt {
  payment_id: string;
  reference_number: string;
  status: string;
  biller_code: string;
  biller_reference: string | null;
  bill_amount: string;
  service_fee: string;
  total_amount: string;
  agent_commission: string;
  failure_reason: string | null;
  message: string;
  wallet_available_balance: string;
  wallet_held_balance: string;
  correlation_id: string;
  elapsed_ms: number;
}

export interface PaymentListItem {
  payment_id: string;
  reference_number: string;
  biller_code: string;
  biller_name: string;
  status: string;
  bill_amount: string;
  service_fee: string;
  total_amount: string;
  agent_commission: string;
  biller_reference: string | null;
  failure_reason: string | null;
  retry_count: number;
  correlation_id: string;
  created_at: string;
}

export interface SupportPaymentForensics {
  payment: {
    id: string;
    reference_number: string;
    status: string;
    bill_amount: string;
    service_fee: string;
    total_amount: string;
    biller_reference: string | null;
    failure_reason: string | null;
    retry_count: number;
    correlation_id: string;
  };
  state_transitions: Array<{
    from_state: string;
    to_state: string;
    trigger_event: string;
    actor_type: string;
    latency_ms: number;
    error_code: string | null;
    correlation_id: string;
    transitioned_at: string;
  }>;
  ledger_entries: Array<{
    id: string;
    bucket: string;
    entry_type: string;
    amount: string;
    correlation_id: string;
  }>;
  notifications: Array<{
    id: string;
    channel: string;
    delivery_status: string;
    attempt_count: number;
    rendered_message: string;
    last_error: string | null;
  }>;
}

export interface SupportAccountItem {
  user_id: string;
  wallet_id: string | null;
  full_name: string;
  phone_number: string;
  national_id_masked: string;
  role: string;
  status: string;
  verification_level: string;
  blocked_until: string | null;
  available_balance: string;
  held_balance: string;
  terminal_id: string | null;
  created_at: string;
}

export interface OnboardAgentPayload {
  national_id: string;
  full_name: string;
  phone_number: string;
  password: string;
  terminal_id: string;
  shop_name: string;
}

export interface OnboardAgentResponse {
  user_id?: string;
  agent_id?: string;
  wallet_id: string;
  role: string;
  terminal_id: string;
  shop_name: string;
  verification_level: string;
}

export interface RefundRequestItem {
  id: string;
  payment_id: string;
  payment_reference: string;
  total_amount: string;
  payment_status: string;
  status: string;
  reason: string;
  created_at: string;
}

export interface DiscrepancyItem {
  id: string;
  payment_id: string | null;
  biller_reference: string;
  discrepancy_type: string;
  internal_amount: string;
  biller_amount: string;
  resolution_status: string;
  support_notes: string | null;
  created_at?: string;
}

export interface DailyTotalsResponse {
  date: string;
  total_payments: number;
  total_volume_egp: string;
  total_fees_earned_egp: string;
  total_commissions_paid_egp: string;
  per_biller: Record<
    string,
    { Completed: number; Failed: number; Refunded: number; Unknown: number; Rejected: number }
  >;
}

export interface LedgerIntegrityResponse {
  status: string;
  wallets_checked: number;
  total_drift_egp: string;
  anomalies: Array<Record<string, string>>;
}

export interface AuditLogItem {
  id: string;
  actor_id: string | null;
  actor_role: string;
  action_type: string;
  entity_type: string;
  entity_id: string | null;
  reason: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  correlation_id: string;
  created_at: string;
}

export interface AgentCommissionsResponse {
  agent_id: string;
  total_commissions_egp: string;
  count: number;
  commissions: Array<{
    id: string;
    reference_id: string;
    amount: string;
    created_at: string;
  }>;
}

// Ring buffer for Live API Telemetry Drawer
type TraceListener = (entries: ApiTraceEntry[]) => void;
const traceBuffer: ApiTraceEntry[] = [];
const traceListeners = new Set<TraceListener>();

export function getApiTraces(): ApiTraceEntry[] {
  return [...traceBuffer];
}

export function subscribeApiTraces(listener: TraceListener): () => void {
  traceListeners.add(listener);
  listener([...traceBuffer]);
  return () => traceListeners.delete(listener);
}

function pushTrace(entry: ApiTraceEntry) {
  traceBuffer.unshift(entry);
  if (traceBuffer.length > 35) traceBuffer.pop();
  const snap = [...traceBuffer];
  traceListeners.forEach((fn) => fn(snap));
}

export function generateIdempotencyKey(prefix = 'IDEM'): string {
  const rand =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID().replace(/-/g, '').slice(0, 14).toUpperCase()
      : Math.random().toString(36).slice(2, 16).toUpperCase();
  return `${prefix}-${Date.now().toString(36).toUpperCase()}-${rand}`;
}

async function request<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    token?: string | null;
    idempotencyKey?: string;
    allowStatuses?: number[];
  } = {}
): Promise<{ data: T; status: number; correlationId: string | null }> {
  const method = options.method || 'GET';
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }
  if (options.idempotencyKey) {
    headers['Idempotency-Key'] = options.idempotencyKey;
  }

  const started = performance.now();
  let res = await fetch(path, {
    method,
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  // Retry once on transient proxy socket reset for idempotent GET requests
  if (method === 'GET' && res.status >= 500) {
    await new Promise((r) => setTimeout(r, 120));
    res = await fetch(path, { method, headers });
  }
  const latencyMs = Math.max(1, Math.round(performance.now() - started));
  const correlationId = res.headers.get('X-Correlation-ID');
  const robotsTag = res.headers.get('X-Robots-Tag');
  const etag = res.headers.get('ETag');

  const isAllowed = res.ok || (options.allowStatuses?.includes(res.status) ?? false);
  pushTrace({
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    timestamp: new Date().toLocaleTimeString(),
    method,
    path,
    status: res.status,
    latencyMs,
    correlationId,
    robotsTag,
    etag,
    ok: isAllowed,
  });

  const text = await res.text();
  let json: Record<string, unknown> = {};
  try {
    json = text ? JSON.parse(text) : {};
  } catch {
    json = {};
  }

  if (!isAllowed) {
    const errObj = (json.error as Record<string, unknown> | undefined) ?? {};
    const code = String(errObj.code || `HTTP_${res.status}`);
    const message = String(errObj.message || json.detail || `Request failed (${res.status})`);
    throw new ApiError(res.status, code, message, errObj.details ?? null, correlationId);
  }

  return { data: json as T, status: res.status, correlationId };
}

export const api = {
  health: (includeBillers = false) =>
    request<HealthResponse>(includeBillers ? '/health?include_billers=true' : '/health').then(
      (r) => r.data
    ),
  billersHealth: () =>
    request<{ app: string; billers: Record<string, string> }>('/health/billers').then(
      (r) => r.data
    ),
  publicCatalog: () => request<PublicCatalogResponse>('/catalog').then((r) => r.data),

  register: (payload: {
    national_id?: string;
    full_name: string;
    email?: string;
    phone_number: string;
    password: string;
    locale: string;
  }) =>
    request<{
      user_id: string;
      wallet_id: string;
      full_name: string;
      email?: string | null;
      phone_number: string;
      role: string;
      verification_level: string;
    }>('/api/v1/accounts/register', { method: 'POST', body: payload }).then((r) => r.data),

  login: (identifier: string, password: string) =>
    request<LoginResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: { identifier, password },
    }).then((r) => r.data),

  refresh: (refresh_token: string) =>
    request<{ access_token: string; token_type: string }>('/api/v1/auth/refresh', {
      method: 'POST',
      body: { refresh_token },
    }).then((r) => r.data),

  getMyProfile: (token: string) =>
    request<UserProfile>('/api/v1/accounts/me', { token }).then((r) => r.data),

  updateMyProfile: (token: string, payload: { full_name?: string; locale?: 'en-US' | 'ar-EG' }) =>
    request<UserProfile>('/api/v1/accounts/me', {
      method: 'PATCH',
      token,
      body: payload,
    }).then((r) => r.data),

  listNotifications: (
    token: string,
    opts?: { channel?: string; status?: string; scope?: 'me' | 'all'; limit?: number }
  ) => {
    const params = new URLSearchParams();
    if (opts?.channel) params.set('channel', opts.channel);
    if (opts?.status) params.set('status', opts.status);
    if (opts?.scope) params.set('scope', opts.scope);
    if (opts?.limit) params.set('limit', String(opts.limit));
    const qs = params.toString();
    return request<{ count: number; notifications: NotificationItem[] }>(
      `/api/v1/notifications${qs ? `?${qs}` : ''}`,
      { token }
    ).then((r) => r.data);
  },

  listBillers: (token: string) =>
    request<{ count: number; billers: BillerItem[] }>('/api/v1/billers', { token }).then(
      (r) => r.data
    ),

  getWallet: (token: string, walletId: string) =>
    request<WalletView>(`/api/v1/wallets/${walletId}`, { token }).then((r) => r.data),

  getWalletTransactions: (token: string, walletId: string, limit = 50) =>
    request<{ wallet_id: string; count: number; transactions: LedgerTransaction[] }>(
      `/api/v1/wallets/${walletId}/transactions?limit=${limit}`,
      { token }
    ).then((r) => r.data),

  topUpWallet: (
    token: string,
    walletId: string,
    amount: string,
    source: 'SIMULATED_CARD' | 'AGENT_CASH',
    idempotencyKey: string
  ) =>
    request<{
      reference_id: string;
      wallet_id: string;
      source: string;
      amount: string;
      available_balance: string;
      held_balance: string;
      currency: string;
    }>(`/api/v1/wallets/${walletId}/topups`, {
      method: 'POST',
      token,
      idempotencyKey,
      body: { amount, source },
    }),

  inquireBill: (
    token: string,
    payload: {
      biller_code: string;
      service_code?: string;
      customer_inputs: Record<string, string>;
      quote_amount?: string;
    }
  ) =>
    request<InquiryResponse>('/api/v1/bills/inquire', {
      method: 'POST',
      token,
      body: payload,
    }).then((r) => r.data),

  payBill: (
    token: string,
    payload: {
      biller_code: string;
      service_code?: string;
      bill_amount: string;
      customer_inputs: Record<string, string>;
      customer_id?: string;
    },
    idempotencyKey: string
  ) =>
    // 200 Completed, 202 Unknown/Async/Batch, 422 Refused & Auto-Refunded (returns full receipt!)
    request<PaymentReceipt>('/api/v1/payments', {
      method: 'POST',
      token,
      idempotencyKey,
      body: payload,
      allowStatuses: [200, 202, 422],
    }),

  listPayments: (token: string, limit = 50) =>
    request<{ count: number; payments: PaymentListItem[] }>(`/api/v1/payments?limit=${limit}`, {
      token,
    }).then((r) => r.data),

  getPaymentReceipt: (token: string, reference: string) =>
    request<PaymentReceipt>(`/api/v1/payments/${encodeURIComponent(reference)}`, { token }).then(
      (r) => r.data
    ),

  listMyRefundRequests: (token: string) =>
    request<{ count: number; refund_requests: RefundRequestItem[] }>(
      '/api/v1/refund-requests/me',
      { token }
    ).then((r) => r.data),

  createRefundRequest: (token: string, paymentId: string, reason: string) =>
    request<{
      refund_request_id: string;
      payment_id: string;
      payment_status: string;
      status: string;
      reason: string;
    }>(`/api/v1/payments/${paymentId}/refund-requests`, {
      method: 'POST',
      token,
      body: { reason },
    }).then((r) => r.data),

  getAgentCommissions: (token: string, agentId: string) =>
    request<AgentCommissionsResponse>(`/api/v1/agents/${agentId}/commissions`, { token }).then(
      (r) => r.data
    ),

  // Support endpoints
  supportPaymentForensics: (token: string, reference: string) =>
    request<SupportPaymentForensics>(`/api/v1/support/payments/${encodeURIComponent(reference)}`, {
      token,
    }).then((r) => r.data),

  requeryPayment: (token: string, reference: string) =>
    request<Record<string, unknown>>(
      `/api/v1/admin/payments/${encodeURIComponent(reference)}/requery`,
      { method: 'POST', token }
    ).then((r) => r.data),

  listSupportAccounts: (token: string) =>
    request<{ count: number; accounts: SupportAccountItem[] }>('/api/v1/support/accounts', {
      token,
    }).then((r) => r.data),

  verifyAccount: (token: string, userId: string, reason: string) =>
    request<{ user_id: string; verification_level: string; status: string }>(
      `/api/v1/accounts/${userId}/verify`,
      { method: 'PATCH', token, body: { reason } }
    ).then((r) => r.data),

  blockAccount: (token: string, userId: string, reason: string) =>
    request<{ user_id: string; status: string }>(`/api/v1/support/accounts/${userId}/block`, {
      method: 'POST',
      token,
      body: { reason },
    }).then((r) => r.data),

  unblockAccount: (token: string, userId: string, reason: string) =>
    request<{ user_id: string; status: string }>(`/api/v1/support/accounts/${userId}/unblock`, {
      method: 'POST',
      token,
      body: { reason },
    }).then((r) => r.data),

  listRefundRequests: (token: string) =>
    request<{ count: number; refund_requests: RefundRequestItem[] }>(
      '/api/v1/support/refund-requests',
      { token }
    ).then((r) => r.data),

  approveRefundRequest: (token: string, requestId: string, notes: string) =>
    request<Record<string, unknown>>(`/api/v1/support/refund-requests/${requestId}/approve`, {
      method: 'POST',
      token,
      body: { notes },
    }).then((r) => r.data),

  listDiscrepancies: (token: string) =>
    request<{ count: number; discrepancies: DiscrepancyItem[] }>(
      '/api/v1/support/reconciliation/discrepancies',
      { token }
    ).then((r) => r.data),

  resolveDiscrepancy: (
    token: string,
    discrepancyId: string,
    resolution_status: 'OPEN' | 'UNDER_REVIEW' | 'RESOLVED',
    support_notes: string
  ) =>
    request<DiscrepancyItem>(`/api/v1/support/reconciliation/discrepancies/${discrepancyId}`, {
      method: 'PATCH',
      token,
      body: { resolution_status, support_notes },
    }).then((r) => r.data),

  // Admin endpoints
  getDailyTotals: (token: string, dateStr?: string) =>
    request<DailyTotalsResponse>(
      `/api/v1/admin/reports/daily-totals${dateStr ? `?date=${dateStr}` : ''}`,
      { token }
    ).then((r) => r.data),

  checkLedgerIntegrity: (token: string) =>
    request<LedgerIntegrityResponse>('/api/v1/admin/audit/ledger-integrity', { token }).then(
      (r) => r.data
    ),

  adminListBillers: (token: string) =>
    request<{ count: number; billers: BillerItem[] }>('/api/v1/admin/billers', { token }).then(
      (r) => r.data
    ),

  adminCreateBiller: (token: string, payload: CreateBillerPayload) =>
    request<BillerItem>('/api/v1/admin/billers', {
      method: 'POST',
      token,
      body: payload,
    }).then((r) => r.data),

  adminUpdateBiller: (
    token: string,
    code: string,
    updates: {
      is_active?: boolean;
      active_api_version?: string;
      name?: string;
      endpoint_url?: string;
    }
  ) =>
    request<BillerItem>(`/api/v1/admin/billers/${code}`, {
      method: 'PATCH',
      token,
      body: updates,
    }).then((r) => r.data),

  getBusinessRules: (token: string) =>
    request<{ rules: Record<string, string> }>('/api/v1/admin/config/business-rules', {
      token,
    }).then((r) => r.data),

  updateBusinessRules: (token: string, rules: Record<string, string>, reason: string) =>
    request<Record<string, unknown>>('/api/v1/admin/config/business-rules', {
      method: 'PUT',
      token,
      body: { rules, reason },
    }).then((r) => r.data),

  runReconciliation: (
    token: string,
    payload: { biller_code: string; file_name: string; csv_content: string }
  ) =>
    request<Record<string, unknown>>('/api/v1/admin/reconciliation/run', {
      method: 'POST',
      token,
      body: payload,
    }).then((r) => r.data),

  exportNetCoBatch: (token: string) =>
    request<{ exported_count: number; csv_content: string }>('/api/v1/admin/batch/netco/export', {
      method: 'POST',
      token,
    }).then((r) => r.data),

  ingestNetCoBatch: (token: string, csv_content: string) =>
    request<{ completed_count: number; refunded_count: number }>(
      '/api/v1/admin/batch/netco/ingest',
      { method: 'POST', token, body: { csv_content } }
    ).then((r) => r.data),

  getAuditLogs: (token: string, actionType?: string, limit = 100) =>
    request<{ count: number; audit_logs: AuditLogItem[] }>(
      `/api/v1/admin/audit-logs?limit=${limit}${actionType ? `&action_type=${encodeURIComponent(actionType)}` : ''}`,
      { token }
    ).then((r) => r.data),

  onboardAgent: (token: string, payload: OnboardAgentPayload) =>
    request<OnboardAgentResponse>('/api/v1/admin/agents', {
      method: 'POST',
      token,
      body: payload,
    }).then((r) => r.data),
};
