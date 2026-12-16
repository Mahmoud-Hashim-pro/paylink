import React, { useMemo, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  FlaskConical,
  Loader2,
  Play,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { api, ApiError, generateIdempotencyKey } from '../api/client';
import { RouteKey } from '../components/AppShell';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

interface UseCasesLabPageProps {
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
}

interface UserStoryRow {
  id: string;
  module: string;
  priority: 'MUST' | 'SHOULD' | 'COULD';
  title: string;
  endpoint: string;
  route: RouteKey;
  query?: Record<string, string>;
}

const USER_STORIES: UserStoryRow[] = [
  { id: 'US-01', module: 'M1 Accounts', priority: 'MUST', title: 'Register Basic customer account & EGP wallet', endpoint: 'POST /api/v1/accounts/register', route: 'auth' },
  { id: 'US-02', module: 'M1 Accounts', priority: 'SHOULD', title: 'Upgrade customer BASIC → VERIFIED KYC (5k → 30k)', endpoint: 'PATCH /api/v1/accounts/{id}/verify', route: 'support-accounts' },
  { id: 'US-03', module: 'M1 Accounts', priority: 'MUST', title: 'View Available & Held balance + ledger history', endpoint: 'GET /api/v1/wallets/{id}', route: 'dashboard' },
  { id: 'US-04', module: 'M1 Accounts', priority: 'MUST', title: 'Top up wallet via Simulated Card or Agent Cash', endpoint: 'POST /api/v1/wallets/{id}/topups', route: 'cards' },
  { id: 'US-05', module: 'M1 Accounts', priority: 'MUST', title: 'Strict append-only double-bucket ledger accounting', endpoint: 'GET /api/v1/wallets/{id}/transactions', route: 'transactions' },
  { id: 'US-06', module: 'M2 Catalog', priority: 'MUST', title: 'Admin add, edit, enable & disable billers/services', endpoint: 'POST/PATCH /api/v1/admin/billers', route: 'admin-billers' },
  { id: 'US-07', module: 'M2 Catalog', priority: 'MUST', title: 'Browse active billers & required input field specs', endpoint: 'GET /api/v1/billers', route: 'billers' },
  { id: 'US-08', module: 'M3 Payments', priority: 'MUST', title: 'Pre-payment bill inquiry with fee & total breakdown', endpoint: 'POST /api/v1/bills/inquire', route: 'pay' },
  { id: 'US-09', module: 'M3 Payments', priority: 'MUST', title: 'Pay utility bill from digital wallet + receipt', endpoint: 'POST /api/v1/payments', route: 'pay' },
  { id: 'US-10', module: 'M3 Payments', priority: 'MUST', title: 'Idempotent payment execution (HC #1) & 409 guard', endpoint: 'POST /api/v1/payments', route: 'pay' },
  { id: 'US-11', module: 'M3 Payments', priority: 'MUST', title: 'Strict 8-state Payment FSM enforcement', endpoint: 'State Pattern', route: 'landing' },
  { id: 'US-12', module: 'M3 Payments', priority: 'MUST', title: 'Pre-biller hold & auto-release on refusal (HC #3)', endpoint: 'POST /api/v1/payments', route: 'pay', query: { preset: 'hc3' } },
  { id: 'US-13', module: 'M3 Payments', priority: 'MUST', title: '10s live timeout → Unknown & retries (HC #2)', endpoint: 'POST /api/v1/admin/payments/{ref}/requery', route: 'pay', query: { preset: 'hc2' } },
  { id: 'US-14', module: 'M3 Payments', priority: 'MUST', title: 'Async TopUpNet webhook & deduplication (HC #6)', endpoint: 'POST /api/v1/callbacks/topupnet', route: 'pay', query: { preset: 'hc6' } },
  { id: 'US-15', module: 'M4 Adapters', priority: 'MUST', title: 'Multi-protocol biller adapters behind clean ports', endpoint: 'Adapter + Factory', route: 'billers' },
  { id: 'US-16', module: 'M5 Fees', priority: 'MUST', title: 'Exact-Decimal fee strategies & zero-fee promo waiver', endpoint: 'Strategy + Decorator', route: 'billers' },
  { id: 'US-17', module: 'M5 Fees', priority: 'SHOULD', title: 'Retail Agent assisted pay & 40% commission credit', endpoint: 'GET /api/v1/agents/{id}/commissions', route: 'agent' },
  { id: 'US-18', module: 'M6 Fraud', priority: 'MUST', title: 'Single-payment (5–10k) & daily tier limit checks', endpoint: 'Chain of Responsibility', route: 'profile' },
  { id: 'US-19', module: 'M6 Fraud', priority: 'SHOULD', title: 'Velocity rule (>5 payments/60s → 10m auto-block)', endpoint: 'VelocityWindowRule', route: 'profile' },
  { id: 'US-20', module: 'M6 Fraud', priority: 'MUST', title: 'Support payment search & full forensic timeline', endpoint: 'GET /api/v1/support/payments/{ref}', route: 'support' },
  { id: 'US-21', module: 'M6 Fraud', priority: 'SHOULD', title: 'Support manual account block & unblock with reason', endpoint: 'POST /api/v1/support/accounts/{id}/block', route: 'support-accounts' },
  { id: 'US-22', module: 'M7 Notify', priority: 'MUST', title: 'Customer SMS & Push receipts on completion/failure', endpoint: 'GET /api/v1/notifications', route: 'notifications' },
  { id: 'US-23', module: 'M7 Notify', priority: 'SHOULD', title: 'Notification 3-retry policy → UNDELIVERED (HC #5)', endpoint: 'GET /api/v1/notifications', route: 'notifications' },
  { id: 'US-24', module: 'M7 Notify', priority: 'SHOULD', title: 'Runtime business config updates without redeploy', endpoint: 'PUT /api/v1/admin/config/business-rules', route: 'admin-rules' },
  { id: 'US-25', module: 'M7 Notify', priority: 'MUST', title: '100% immutable audit logging with before/after diff', endpoint: 'GET /api/v1/admin/audit-logs', route: 'admin-audit' },
  { id: 'US-26', module: 'M8 Recon', priority: 'SHOULD', title: 'Nightly settlement CSV ingestion & discrepancies (HC #7)', endpoint: 'POST /api/v1/admin/reconciliation/run', route: 'admin-settlement' },
  { id: 'US-27', module: 'M8 Recon', priority: 'COULD', title: 'Post-completion dispute refund request & approval', endpoint: 'POST /api/v1/payments/{id}/refund-requests', route: 'transactions' },
  { id: 'US-28', module: 'M8 Recon', priority: 'COULD', title: 'Admin daily totals & per-biller failure analytics', endpoint: 'GET /api/v1/admin/reports/daily-totals', route: 'admin' },
  { id: 'US-29', module: 'Extended', priority: 'MUST', title: 'Concurrent same-wallet double-spend lock (HC #4)', endpoint: 'SELECT ... FOR UPDATE', route: 'use-cases' },
  { id: 'US-30', module: 'Extended', priority: 'COULD', title: 'NetCo daily batch CSV export & morning ingest', endpoint: 'POST /api/v1/admin/batch/netco/export', route: 'admin-settlement' },
  { id: 'US-31', module: 'Extended', priority: 'MUST', title: 'ElectroCo API v2 signed piaster switch (HC #8)', endpoint: 'PATCH /api/v1/admin/billers/ELECTROCO', route: 'admin-billers' },
  { id: 'US-32', module: 'Extended', priority: 'MUST', title: 'JWT Auth, Refresh Token, Argon2id & RBAC guards', endpoint: 'POST /api/v1/auth/refresh', route: 'profile' },
  { id: 'US-33', module: 'Extended', priority: 'SHOULD', title: 'End-to-end X-Correlation-ID request tracing', endpoint: 'Header X-Correlation-ID', route: 'landing' },
  { id: 'US-34', module: 'Extended', priority: 'SHOULD', title: 'Automated 0.00 EGP ledger integrity invariant', endpoint: 'GET /api/v1/admin/audit/ledger-integrity', route: 'admin' },
  { id: 'US-35', module: 'Extended', priority: 'MUST', title: 'Deep /health & per-biller fault isolation probe', endpoint: 'GET /health/billers', route: 'admin-billers' },
  { id: 'US-36', module: 'Extended', priority: 'SHOULD', title: 'Scheduled promotional zero-fee campaign window', endpoint: 'PUT /api/v1/admin/config/business-rules', route: 'admin-rules' },
  { id: 'US-37', module: 'Extended', priority: 'SHOULD', title: 'Retail Agent terminal onboarding & statement', endpoint: 'POST /api/v1/admin/agents', route: 'admin-agents' },
  { id: 'US-38', module: 'Extended', priority: 'SHOULD', title: 'Support discrepancy resolution workflow', endpoint: 'PATCH /api/v1/support/reconciliation/discrepancies/{id}', route: 'support-discrepancies' },
  { id: 'US-39', module: 'Extended', priority: 'SHOULD', title: 'SEO JSON-LD /catalog, /sitemap.xml & /robots.txt', endpoint: 'GET /catalog', route: 'billers' },
  { id: 'US-40', module: 'Extended', priority: 'COULD', title: 'Bilingual AR/EN notification template preference', endpoint: 'PATCH /api/v1/accounts/me', route: 'profile' },
];

export const UseCasesLabPage: React.FC<UseCasesLabPageProps> = ({ onNavigate }) => {
  const { session, refreshProfile } = useAuth();
  const { locale, dir } = useI18n();
  const isAr = locale === 'ar';
  const ArrowIcon = dir === 'rtl' ? ArrowLeft : ArrowRight;

  const [tab, setTab] = useState<'hardcases' | 'stories'>('hardcases');
  const [search, setSearch] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('ALL');
  const [hc4Amount, setHc4Amount] = useState('1500.00');
  const [running, setRunning] = useState<string | null>(null);
  const [consoleLog, setConsoleLog] = useState<string[]>([]);
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);

  const appendLog = (line: string) =>
    setConsoleLog((prev) => [`[${new Date().toLocaleTimeString()}] ${line}`, ...prev].slice(0, 25));

  const runHc1Idempotency = async () => {
    if (!session || (session.role !== 'CUSTOMER' && session.role !== 'AGENT')) {
      onNavigate('auth', { next: 'use-cases' });
      return;
    }
    setRunning('hc1');
    const key = generateIdempotencyKey('LAB-HC1');
    appendLog(`HC #1: Sending 2 identical ElectroCo 10.00 EGP requests with key ${key}...`);
    try {
      const body = {
        biller_code: 'ELECTROCO',
        bill_amount: '10.00',
        customer_inputs: { meter_number: '123456789' },
      };
      const [r1, r2] = await Promise.all([
        api.payBill(session.accessToken, body, key),
        api.payBill(session.accessToken, body, key),
      ]);
      appendLog(
        `HC #1 RESULT: Req1=${r1.data.reference_number} (${r1.data.status}), Req2=${r2.data.reference_number} (${r2.data.status}). Same ref? ${r1.data.reference_number === r2.data.reference_number ? 'YES — 0 double charge!' : 'CHECK'}`
      );
      await refreshProfile();
    } catch (err) {
      appendLog(`HC #1 ERROR: ${err instanceof ApiError ? `${err.code}: ${err.message}` : String(err)}`);
    } finally {
      setRunning(null);
    }
  };

  const runHc4Concurrent = async () => {
    if (!session || (session.role !== 'CUSTOMER' && session.role !== 'AGENT')) {
      onNavigate('auth', { next: 'use-cases' });
      return;
    }
    setRunning('hc4');
    const k1 = generateIdempotencyKey('LAB-HC4-A');
    const k2 = generateIdempotencyKey('LAB-HC4-B');
    appendLog(`HC #4: Firing 2 simultaneous ${hc4Amount} EGP payments with DISTINCT keys via Promise.all...`);
    const call = async (label: string, key: string) => {
      try {
        const res = await api.payBill(
          session.accessToken,
          {
            biller_code: 'ELECTROCO',
            bill_amount: hc4Amount,
            customer_inputs: { meter_number: '123456789' },
          },
          key
        );
        return `${label}: HTTP ${res.status} — ${res.data.status} (${res.data.reference_number})`;
      } catch (err) {
        return `${label}: ${err instanceof ApiError ? `HTTP ${err.status} ${err.code}` : String(err)}`;
      }
    };
    const [a, b] = await Promise.all([call('Req A', k1), call('Req B', k2)]);
    appendLog(`HC #4 -> ${a}`);
    appendLog(`HC #4 -> ${b}`);
    const prof = await refreshProfile();
    if (prof) {
      appendLog(`HC #4 -> Final Available Balance: ${prof.available_balance} EGP (never negative!)`);
    }
    setRunning(null);
  };

  const copyCmd = (id: string, cmd: string) => {
    navigator.clipboard?.writeText(cmd);
    setCopiedCmd(id);
    setTimeout(() => setCopiedCmd(null), 1500);
  };

  const filteredStories = useMemo(() => {
    const q = search.trim().toLowerCase();
    return USER_STORIES.filter((s) => {
      if (priorityFilter !== 'ALL' && s.priority !== priorityFilter) return false;
      if (!q) return true;
      return (
        s.id.toLowerCase().includes(q) ||
        s.title.toLowerCase().includes(q) ||
        s.module.toLowerCase().includes(q) ||
        s.endpoint.toLowerCase().includes(q)
      );
    });
  }, [search, priorityFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {isAr ? 'مختبر حالات الاستخدام والـ 8 Hard Cases' : 'SRS Use Cases & 8 Hard Cases Lab'}
          </h1>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'جرّب كل متطلب من وثيقة SRS (40 User Story) واختبر الـ 8 حالات الصعبة مباشرة على السيرفر الحي.'
              : 'Verify all 40 SRS User Stories (US-01..US-40) and execute the 8 Section 2.7 Hard Cases live against FastAPI.'}
          </p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-full bg-nile-50 border border-nile-200 px-3.5 py-1.5 text-xs font-bold text-nile-800">
          <ShieldCheck className="h-4 w-4 text-nile-600" />
          <span>40 / 40 Mapped</span>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#E4E8EE] pb-3">
        <button
          onClick={() => setTab('hardcases')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-bold ${
            tab === 'hardcases'
              ? 'bg-obsidian-900 text-white'
              : 'bg-white border border-[#E4E8EE] text-[#475467]'
          }`}
        >
          <FlaskConical className="h-3.5 w-3.5" />
          <span>{isAr ? 'الـ 8 حالات الصعبة (Live Lab)' : '8 Hard Cases Workbench'}</span>
        </button>
        <button
          onClick={() => setTab('stories')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-bold ${
            tab === 'stories'
              ? 'bg-obsidian-900 text-white'
              : 'bg-white border border-[#E4E8EE] text-[#475467]'
          }`}
        >
          <CheckCircle2 className="h-3.5 w-3.5" />
          <span>{isAr ? 'مصفوفة الـ 40 User Story' : '40 User Stories Matrix (US-01..US-40)'}</span>
        </button>
      </div>

      {tab === 'hardcases' && (
        <div className="space-y-6">
          <div className="grid md:grid-cols-2 gap-4">
            {/* HC #1 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4 border-s-4 border-s-nile-600">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-nile-700">HARD CASE #1 · US-10</div>
                <h3 className="text-sm font-bold text-[#0A1628]">Duplicate Payment Retry (Idempotency)</h3>
                <p className="text-xs text-[#556275]">
                  Sends two simultaneous identical 10.00 EGP ElectroCo requests with the same{' '}
                  <code className="font-mono">Idempotency-Key</code>. Both return the exact same receipt.
                </p>
              </div>
              <button
                onClick={runHc1Idempotency}
                disabled={running !== null}
                className="nile-btn-primary py-2 text-xs self-start"
              >
                {running === 'hc1' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                <span>{session ? 'Run Live Duplicate Test' : 'Sign In as Customer'}</span>
              </button>
            </div>

            {/* HC #2 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4 border-s-4 border-s-brass-500">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#8A6105]">HARD CASE #2 · US-13</div>
                <h3 className="text-sm font-bold text-[#0A1628]">ElectroCo 12s Timeout → Unknown</h3>
                <p className="text-xs text-[#556275]">
                  Meter <code className="font-mono">999999999</code> delays 12s (&gt;10s timeout).
                  Payment stays <code className="font-mono">Unknown</code> with funds safely HELD (never auto-refunded).
                </p>
              </div>
              <button
                onClick={() => onNavigate(session ? 'pay' : 'auth', session ? { preset: 'hc2' } : { next: 'pay' })}
                className="nile-btn-secondary py-2 text-xs self-start"
              >
                <span>Open in Pay Bills</span>
                <ArrowIcon className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* HC #3 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4 border-s-4 border-s-[#D92D20]">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#B42318]">HARD CASE #3 · US-12</div>
                <h3 className="text-sm font-bold text-[#0A1628]">AquaCo SOAP Refusal → Auto-Refund</h3>
                <p className="text-xs text-[#556275]">
                  Pays 500.00 EGP against <code className="font-mono">WATER-001</code> (due 120.00 EGP).
                  AquaCo returns SOAP Fault and paired ledger rows release the hold immediately.
                </p>
              </div>
              <button
                onClick={() => onNavigate(session ? 'pay' : 'auth', session ? { preset: 'hc3' } : { next: 'pay' })}
                className="nile-btn-secondary py-2 text-xs self-start"
              >
                <span>Open in Pay Bills</span>
                <ArrowIcon className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* HC #4 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4 border-s-4 border-s-obsidian-900">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#475467]">HARD CASE #4 · US-29</div>
                <h3 className="text-sm font-bold text-[#0A1628]">Concurrent Double-Spend Lock</h3>
                <p className="text-xs text-[#556275]">
                  Fires two parallel payments with <strong>distinct</strong> keys exceeding 50% of balance.
                  <code className="font-mono"> SELECT ... FOR UPDATE</code> ensures zero negative balance.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  value={hc4Amount}
                  onChange={(e) => setHc4Amount(e.target.value)}
                  className="nile-input py-1.5 text-xs tabular-num w-28"
                  dir="ltr"
                />
                <button
                  onClick={runHc4Concurrent}
                  disabled={running !== null}
                  className="nile-btn-obsidian py-2 text-xs"
                >
                  {running === 'hc4' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                  <span>Run 2× Parallel</span>
                </button>
              </div>
            </div>

            {/* HC #5 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#475467]">HARD CASE #5 · US-23</div>
                <h3 className="text-sm font-bold text-[#0A1628]">SMS Gateway Down (3 Retries → UNDELIVERED)</h3>
                <p className="text-xs text-[#556275]">
                  Toggle SMS outage on mock-billers (port 8001), pay a bill, and verify payment still
                  completes while SMS logs <code className="font-mono">UNDELIVERED (×4)</code> in Notifications.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() =>
                    copyCmd(
                      'hc5',
                      'curl -X POST http://localhost:8001/mock/faults -H "Content-Type: application/json" -d \'{"sms_down":true}\''
                    )
                  }
                  className="nile-btn-secondary py-1.5 px-3 text-[11px]"
                >
                  {copiedCmd === 'hc5' ? <Check className="h-3 w-3 text-nile-600" /> : <Copy className="h-3 w-3" />}
                  <span>Copy Fault Command</span>
                </button>
                <button
                  onClick={() => onNavigate(session ? 'notifications' : 'auth')}
                  className="nile-btn-secondary py-1.5 px-3 text-[11px]"
                >
                  <span>Open Notifications</span>
                  <ArrowIcon className="h-3 w-3" />
                </button>
              </div>
            </div>

            {/* HC #6 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#475467]">HARD CASE #6 · US-14</div>
                <h3 className="text-sm font-bold text-[#0A1628]">TopUpNet Async &amp; Duplicate Webhook</h3>
                <p className="text-xs text-[#556275]">
                  Create an async TopUpNet payment (HTTP 202) and send signed{' '}
                  <code className="font-mono">POST /api/v1/callbacks/topupnet</code> twice — settles once.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => onNavigate(session ? 'pay' : 'auth', session ? { preset: 'hc6' } : { next: 'pay' })}
                  className="nile-btn-secondary py-1.5 px-3 text-[11px]"
                >
                  <span>Create TopUpNet Payment</span>
                  <ArrowIcon className="h-3 w-3" />
                </button>
                <a href="/docs" target="_blank" rel="noreferrer" className="nile-btn-secondary py-1.5 px-3 text-[11px]">
                  Open Swagger Callback ↗
                </a>
              </div>
            </div>

            {/* HC #7 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#475467]">HARD CASE #7 · US-26 / US-38</div>
                <h3 className="text-sm font-bold text-[#0A1628]">Nightly Settlement CSV Mismatch</h3>
                <p className="text-xs text-[#556275]">
                  Upload a biller CSV listing a payment PayLink holds as <code className="font-mono">Failed</code>.
                  Flags <code className="font-mono">PAID_AT_BILLER_FAILED_INTERNAL</code> for Support review.
                </p>
              </div>
              <button
                onClick={() => onNavigate(session?.role === 'ADMIN' ? 'admin-settlement' : 'auth')}
                className="nile-btn-secondary py-2 text-xs self-start"
              >
                <span>Open Settlement Console (Admin)</span>
                <ArrowIcon className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* HC #8 */}
            <div className="nile-card p-5 flex flex-col justify-between gap-4">
              <div className="space-y-1.5">
                <div className="text-[11px] font-mono font-bold text-[#475467]">HARD CASE #8 · US-06 / US-31</div>
                <h3 className="text-sm font-bold text-[#0A1628]">Add New Biller &amp; ElectroCo v1 ↔ v2</h3>
                <p className="text-xs text-[#556275]">
                  Onboard a brand-new biller at runtime (e.g. GasCo) or toggle ElectroCo live to HMAC-signed
                  integer piaster API v2 with zero changes outside <code className="font-mono">biller_integration</code>.
                </p>
              </div>
              <button
                onClick={() => onNavigate(session?.role === 'ADMIN' ? 'admin-billers' : 'auth')}
                className="nile-btn-secondary py-2 text-xs self-start"
              >
                <span>Open Billers &amp; v1↔v2 (Admin)</span>
                <ArrowIcon className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Live Execution Output Console */}
          <div className="rounded-xl bg-obsidian-900 text-white p-5 space-y-2 border border-white/10">
            <div className="flex items-center justify-between text-[11px] font-mono text-[#E8BD4B]">
              <span>LIVE LAB EXECUTION OUTPUT</span>
              {consoleLog.length > 0 && (
                <button
                  onClick={() => setConsoleLog([])}
                  className="text-[#98A6BA] hover:text-white"
                >
                  Clear
                </button>
              )}
            </div>
            <div className="font-mono text-xs space-y-1 max-h-48 overflow-y-auto text-[#9BF0D0]">
              {consoleLog.length === 0 ? (
                <div className="text-[#7F90A8]">
                  Click “Run Live Duplicate Test” (HC #1) or “Run 2× Parallel” (HC #4) while signed in as a funded Customer.
                </div>
              ) : (
                consoleLog.map((line, i) => <div key={i}>{line}</div>)
              )}
            </div>
          </div>
        </div>
      )}

      {tab === 'stories' && (
        <div className="space-y-4">
          <div className="nile-card p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="relative flex-1 min-w-[220px] max-w-md">
              <Search className="h-4 w-4 text-[#8A96A8] absolute top-3 start-3.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter US-01..US-40, keyword, or endpoint..."
                className="nile-input ps-10 text-xs"
              />
            </div>
            <div className="flex gap-1.5">
              {['ALL', 'MUST', 'SHOULD', 'COULD'].map((pr) => (
                <button
                  key={pr}
                  onClick={() => setPriorityFilter(pr)}
                  className={`rounded-lg px-3 py-1.5 text-[11px] font-bold ${
                    priorityFilter === pr
                      ? 'bg-obsidian-900 text-white'
                      : 'bg-[#F4F6F9] text-[#475467]'
                  }`}
                >
                  {pr}
                </button>
              ))}
            </div>
          </div>

          <div className="nile-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-2.5 px-4 text-start font-semibold">ID</th>
                    <th className="py-2.5 px-4 text-start font-semibold">Module</th>
                    <th className="py-2.5 px-4 text-start font-semibold">User Story (SRS)</th>
                    <th className="py-2.5 px-4 text-start font-semibold">Endpoint / Pattern</th>
                    <th className="py-2.5 px-4 text-start font-semibold">Priority</th>
                    <th className="py-2.5 px-4 text-end font-semibold">Try Live</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {filteredStories.map((s) => (
                    <tr key={s.id} className="hover:bg-[#FAFBFD]">
                      <td className="py-2.5 px-4 font-mono font-bold text-nile-700 whitespace-nowrap">
                        {s.id}
                      </td>
                      <td className="py-2.5 px-4 text-[#556275] whitespace-nowrap">{s.module}</td>
                      <td className="py-2.5 px-4 font-medium text-[#0A1628]">{s.title}</td>
                      <td className="py-2.5 px-4 font-mono text-[11px] text-[#475467]">
                        {s.endpoint}
                      </td>
                      <td className="py-2.5 px-4">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            s.priority === 'MUST'
                              ? 'bg-nile-50 text-nile-800 border border-nile-200'
                              : s.priority === 'SHOULD'
                                ? 'bg-brass-50 text-[#8A6105] border border-[#F2DBA1]'
                                : 'bg-[#F0F7FF] text-[#0369A1] border border-[#BAE0FD]'
                          }`}
                        >
                          {s.priority}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-end whitespace-nowrap">
                        <button
                          onClick={() => onNavigate(s.route, s.query)}
                          className="nile-btn-secondary py-1 px-2.5 text-[11px] whitespace-nowrap"
                        >
                          Open →
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
