import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileSpreadsheet,
  GitCompare,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sliders,
  Sparkles,
  Store,
  ToggleRight,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  api,
  ApiError,
  AuditLogItem,
  BillerItem,
  DailyTotalsResponse,
  LedgerIntegrityResponse,
  OnboardAgentResponse,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { ProtocolBadge } from '../components/StatusBadges';

export const AdminDashboardPage: React.FC = () => {
  const { session } = useAuth();
  const { t } = useI18n();

  const [tab, setTab] = useState<'overview' | 'billers' | 'rules' | 'recon' | 'agents' | 'audit'>(
    'overview'
  );
  const [totals, setTotals] = useState<DailyTotalsResponse | null>(null);
  const [integrity, setIntegrity] = useState<LedgerIntegrityResponse | null>(null);
  const [billers, setBillers] = useState<BillerItem[]>([]);
  const [billerHealth, setBillerHealth] = useState<Record<string, string>>({});
  const [rules, setRules] = useState<Record<string, string>>({});
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [auditFilter, setAuditFilter] = useState('');
  const [expandedAuditId, setExpandedAuditId] = useState<string | null>(null);

  // Agent onboarding (US-37)
  const [agentName, setAgentName] = useState('');
  const [agentNid, setAgentNid] = useState('');
  const [agentPhone, setAgentPhone] = useState('');
  const [agentPassword, setAgentPassword] = useState('');
  const [agentTerminalId, setAgentTerminalId] = useState('');
  const [agentShopName, setAgentShopName] = useState('');
  const [onboardedAgent, setOnboardedAgent] = useState<OnboardAgentResponse | null>(null);

  // Reconciliation & NetCo Batch states
  const [reconBiller, setReconBiller] = useState('ELECTROCO');
  const [reconCsv, setReconCsv] = useState(
    'payment_reference,biller_reference,amount\nPAY-SAMPLE-001,ELC-SETTLE-001,200.00'
  );
  const [reconResult, setReconResult] = useState<string | null>(null);
  const [netcoCsv, setNetcoCsv] = useState('');

  // Promo builder
  const [promoBiller, setPromoBiller] = useState('ELECTROCO');

  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; msg: string } | null>(null);

  const loadAll = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    try {
      const [tot, integ, bRes, hRes, rRes, aRes] = await Promise.all([
        api.getDailyTotals(session.accessToken),
        api.checkLedgerIntegrity(session.accessToken),
        api.adminListBillers(session.accessToken),
        api.billersHealth().catch(() => ({ app: 'unknown', billers: {} })),
        api.getBusinessRules(session.accessToken),
        api.getAuditLogs(session.accessToken, auditFilter || undefined, 80),
      ]);
      setTotals(tot);
      setIntegrity(integ);
      setBillers(bRes.billers);
      setBillerHealth(hRes.billers || {});
      setRules(rRes.rules);
      setAuditLogs(aRes.audit_logs);
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Failed loading admin data.',
      });
    } finally {
      setBusy(false);
    }
  }, [session, auditFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleToggleElectroVersion = async (b: BillerItem) => {
    if (!session) return;
    const nextVer = b.active_api_version.toLowerCase() === 'v1' ? 'v2' : 'v1';
    setBusy(true);
    setBanner(null);
    try {
      await api.adminUpdateBiller(session.accessToken, b.code, { active_api_version: nextVer });
      setBanner({
        type: 'ok',
        msg: `${b.code} live adapter switched to ${nextVer.toUpperCase()} without touching other modules.`,
      });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Version switch failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleToggleBillerActive = async (b: BillerItem) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      await api.adminUpdateBiller(session.accessToken, b.code, { is_active: !b.is_active });
      setBanner({
        type: 'ok',
        msg: `${b.code} is now ${!b.is_active ? 'ACTIVE' : 'DISABLED'}.`,
      });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Biller update failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveRules = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      await api.updateBusinessRules(session.accessToken, rules, 'Admin dashboard runtime update');
      setBanner({ type: 'ok', msg: 'Business rules applied at runtime & audited.' });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Rule update failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleActivatePromo = async (clear = false) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    const now = new Date();
    const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000);
    try {
      await api.updateBusinessRules(
        session.accessToken,
        clear
          ? { promo_biller_code: '', promo_valid_from: '', promo_valid_until: '' }
          : {
              promo_biller_code: promoBiller,
              promo_valid_from: now.toISOString(),
              promo_valid_until: tomorrow.toISOString(),
            },
        clear ? 'Admin cleared zero-fee promotion' : `Admin activated 24h zero-fee promo for ${promoBiller}`
      );
      setBanner({
        type: 'ok',
        msg: clear
          ? 'Zero-fee promotion cleared.'
          : `Zero-fee promotion active for ${promoBiller} for the next 24 hours!`,
      });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Promo update failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleRunRecon = async () => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.runReconciliation(session.accessToken, {
        biller_code: reconBiller,
        file_name: `settlement-${reconBiller.toLowerCase()}-${Date.now()}.csv`,
        csv_content: reconCsv,
      });
      setReconResult(JSON.stringify(res, null, 2));
      setBanner({ type: 'ok', msg: 'Nightly settlement CSV reconciliation completed.' });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Reconciliation failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleExportNetco = async () => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.exportNetCoBatch(session.accessToken);
      setNetcoCsv(res.csv_content);
      setBanner({ type: 'ok', msg: `Exported ${res.exported_count} pending NetCo payments.` });
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Export failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleIngestNetco = async () => {
    if (!session || !netcoCsv.trim()) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.ingestNetCoBatch(session.accessToken, netcoCsv);
      setBanner({
        type: 'ok',
        msg: `NetCo morning ingest: ${res.completed_count} Completed, ${res.refunded_count} Refunded.`,
      });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Ingest failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const perBillerChart = Object.entries(totals?.per_biller ?? {}).map(([code, st]) => ({
    biller: code,
    Completed: st.Completed,
    Refunded: st.Refunded,
    Unknown: st.Unknown,
    Failed: st.Failed + st.Rejected,
  }));

  const revenueChart = totals
    ? [
        { name: 'Volume', egp: parseFloat(totals.total_volume_egp) || 0 },
        { name: 'Fees', egp: parseFloat(totals.total_fees_earned_egp) || 0 },
        { name: 'Commissions', egp: parseFloat(totals.total_commissions_paid_egp) || 0 },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {t.admin.pageTitle}
          </h1>
          <p className="text-sm text-[#556275] mt-0.5">{t.admin.pageSub}</p>
        </div>
        <button onClick={loadAll} className="nile-btn-secondary py-2 px-3.5 text-xs">
          <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} />
          <span>{t.customer.refreshBtn}</span>
        </button>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#E4E8EE] pb-3">
        {[
          { key: 'overview' as const, label: t.admin.tabOverview },
          { key: 'billers' as const, label: t.admin.tabBillers },
          { key: 'rules' as const, label: t.admin.tabRules },
          { key: 'recon' as const, label: t.admin.tabRecon },
          { key: 'agents' as const, label: t.admin.tabAgents },
          { key: 'audit' as const, label: `${t.admin.tabAudit} (${auditLogs.length})` },
        ].map((tb) => (
          <button
            key={tb.key}
            data-testid={`admin-tab-${tb.key}`}
            onClick={() => setTab(tb.key)}
            className={`rounded-lg px-4 py-2 text-xs font-bold transition-all ${
              tab === tb.key
                ? 'bg-obsidian-900 text-white shadow-xs'
                : 'bg-white border border-[#E4E8EE] text-[#475467] hover:bg-[#F3F5F8]'
            }`}
          >
            {tb.label}
          </button>
        ))}
      </div>

      {banner && (
        <div
          className={`rounded-lg border p-3.5 text-xs flex items-center gap-2 ${
            banner.type === 'ok'
              ? 'border-nile-200 bg-nile-50 text-nile-900'
              : 'border-[#FECDCA] bg-[#FEF3F2] text-[#B42318]'
          }`}
        >
          {banner.type === 'ok' ? (
            <CheckCircle2 className="h-4 w-4 text-nile-600 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          <span>{banner.msg}</span>
        </div>
      )}

      {/* TAB 1: ANALYTICS & LEDGER INTEGRITY */}
      {tab === 'overview' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="nile-card p-5 border-s-4 border-s-nile-600">
              <div className="text-xs font-semibold text-[#556275]">{t.admin.kpiVolume}</div>
              <div className="tabular-num text-2xl font-extrabold text-[#0A1628] mt-2">
                {totals?.total_volume_egp ?? '0.00'}{' '}
                <span className="text-xs font-medium text-[#667085]">{t.common.egp}</span>
              </div>
            </div>
            <div className="nile-card p-5 border-s-4 border-s-brass-500">
              <div className="text-xs font-semibold text-[#556275]">{t.admin.kpiFees}</div>
              <div className="tabular-num text-2xl font-extrabold text-nile-700 mt-2">
                {totals?.total_fees_earned_egp ?? '0.00'}{' '}
                <span className="text-xs font-medium text-[#667085]">{t.common.egp}</span>
              </div>
            </div>
            <div className="nile-card p-5">
              <div className="text-xs font-semibold text-[#556275]">{t.admin.kpiCommissions}</div>
              <div className="tabular-num text-2xl font-extrabold text-[#0A1628] mt-2">
                {totals?.total_commissions_paid_egp ?? '0.00'}{' '}
                <span className="text-xs font-medium text-[#667085]">{t.common.egp}</span>
              </div>
            </div>
            <div className="nile-card p-5">
              <div className="text-xs font-semibold text-[#556275]">{t.admin.kpiCount}</div>
              <div className="tabular-num text-2xl font-extrabold text-[#0A1628] mt-2">
                {totals?.total_payments ?? 0}
              </div>
            </div>
          </div>

          {/* Mathematical Ledger Integrity Audit Card */}
          <div className="nile-card p-6 bg-obsidian-900 text-white flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-5 w-5 text-[#7CE5BE]" />
                <h2 className="text-base font-bold">{t.admin.integrityCardTitle}</h2>
              </div>
              <p className="text-xs text-[#B5C1D2] max-w-2xl">{t.admin.integrityCardSub}</p>
            </div>
            <div className="flex items-center gap-4 shrink-0">
              {integrity && (
                <div className="text-end">
                  <div
                    data-testid="ledger-integrity-status"
                    className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold ${
                      integrity.status === 'VERIFIED'
                        ? 'bg-nile-600/30 border border-nile-500/50 text-[#7CE5BE]'
                        : 'bg-[#B42318]/30 border border-[#F97066] text-[#FCA5A5]'
                    }`}
                  >
                    {integrity.status === 'VERIFIED'
                      ? t.admin.integrityVerified
                      : t.admin.integrityDrift}
                  </div>
                  <div className="text-[11px] font-mono text-[#98A6BA] mt-1">
                    {integrity.wallets_checked} wallets · drift {integrity.total_drift_egp} EGP
                  </div>
                </div>
              )}
              <button onClick={loadAll} className="nile-btn-primary py-2 px-3.5 text-xs">
                {t.admin.runIntegrityBtn}
              </button>
            </div>
          </div>

          {/* Dual Recharts Analytics Row */}
          <div className="grid lg:grid-cols-12 gap-6">
            <div className="lg:col-span-7 nile-card p-6">
              <h3 className="text-sm font-bold text-[#0A1628] mb-4">{t.admin.chartBillerTitle}</h3>
              {perBillerChart.length === 0 ? (
                <div className="h-64 flex items-center justify-center text-xs text-[#667085]">
                  Run a customer or agent bill payment to populate live per-biller telemetry.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={perBillerChart}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E4E8EE" />
                      <XAxis dataKey="biller" tick={{ fontSize: 11, fill: '#475467' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475467' }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="Completed" fill="#0B6E4F" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Refunded" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Unknown" fill="#C69214" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Failed" fill="#B42318" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="lg:col-span-5 nile-card p-6">
              <h3 className="text-sm font-bold text-[#0A1628] mb-4">{t.admin.chartRevenueTitle}</h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={revenueChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E4E8EE" />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475467' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#475467' }} />
                    <Tooltip />
                    <Bar dataKey="egp" name="EGP" fill="#0C1524" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: BILLERS & ELECTROCO v1 <-> v2 LIVE SWITCH */}
      {tab === 'billers' && (
        <div className="space-y-4">
          <div className="nile-card p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-[#475467]">
              Per-biller reachability isolation (<code className="font-mono">GET /health/billers</code>)
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const res = await api.billersHealth();
                  setBillerHealth(res.billers || {});
                  setBanner({ type: 'ok', msg: 'Probed all biller health endpoints.' });
                } catch {
                  setBanner({ type: 'err', msg: 'Failed probing biller health.' });
                } finally {
                  setBusy(false);
                }
              }}
              className="nile-btn-secondary py-1.5 px-3 text-xs"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} />
              <span>{t.admin.refreshHealthBtn}</span>
            </button>
          </div>
          <div className="grid md:grid-cols-2 gap-4">
            {billers.map((b) => {
              const health = billerHealth[b.code] || 'unknown';
              const isUp = health === 'up' || health === 'batch_ready';
              return (
            <div key={b.id} className="nile-card p-6 flex flex-col justify-between gap-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-bold text-[#0A1628]">{b.name}</h3>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        b.is_active
                          ? 'bg-nile-50 text-nile-800 border border-nile-200'
                          : 'bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA]'
                      }`}
                    >
                      {b.is_active ? 'ACTIVE' : 'DISABLED'}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-mono font-bold uppercase ${
                        isUp
                          ? 'bg-nile-50 text-nile-700 border border-nile-200'
                          : 'bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA]'
                      }`}
                    >
                      {health}
                    </span>
                  </div>
                  <div className="font-mono text-xs text-[#667085] mt-1">
                    {b.code} · {b.category}
                  </div>
                </div>
                <ProtocolBadge protocol={b.protocol_type} version={b.active_api_version} />
              </div>

              {b.code === 'ELECTROCO' && (
                <div className="rounded-lg border border-brass-100 bg-brass-50/70 p-3 text-xs text-[#7A5607]">
                  <strong>Phase 2 Change Request Ready:</strong> Toggle ElectroCo live between{' '}
                  <code className="font-mono">v1</code> (EGP decimal JSON) and{' '}
                  <code className="font-mono">v2</code> (renamed keys + exact integer piasters +
                  HMAC-SHA256 <code className="font-mono">X-Signature</code>).
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#EDF1F5]">
                {b.code === 'ELECTROCO' && (
                  <button
                    disabled={busy}
                    data-testid="toggle-electroco-version"
                    onClick={() => handleToggleElectroVersion(b)}
                    className="nile-btn-primary py-2 px-3.5 text-xs"
                  >
                    <GitCompare className="h-3.5 w-3.5" />
                    <span>
                      {t.admin.switchVersionBtn} →{' '}
                      {b.active_api_version === 'v1' ? 'V2 (Signed Piasters)' : 'V1 (Standard)'}
                    </span>
                  </button>
                )}
                <button
                  disabled={busy}
                  onClick={() => handleToggleBillerActive(b)}
                  className="nile-btn-secondary py-2 px-3.5 text-xs"
                >
                  <ToggleRight className="h-3.5 w-3.5" />
                  <span>{t.admin.toggleActiveBtn}</span>
                </button>
              </div>
            </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 3: RUNTIME BUSINESS RULES & ZERO-FEE PROMO */}
      {tab === 'rules' && (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-5 nile-card p-6 space-y-4 border-t-4 border-t-brass-500">
            <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
              <Sparkles className="h-4 w-4 text-brass-600" />
              <span>Zero-Fee Promotional Decorator Engine</span>
            </div>
            <p className="text-xs text-[#556275]">
              Activating a promotional window wraps the active Fee Strategy in{' '}
              <code className="font-mono">ZeroFeePromoDecorator</code> at runtime (0.00 EGP customer
              fee, 0.00 EGP agent commission).
            </p>
            <div className="rounded-lg bg-[#F8FAFC] border border-[#E4E8EE] p-3 text-xs font-mono">
              Active Promo:{' '}
              <strong className="text-nile-700">{rules.promo_biller_code || 'NONE'}</strong>
            </div>
            <select
              value={promoBiller}
              onChange={(e) => setPromoBiller(e.target.value)}
              className="nile-input text-xs font-mono"
            >
              <option value="ELECTROCO">ELECTROCO</option>
              <option value="AQUACO">AQUACO</option>
              <option value="TOPUPNET">TOPUPNET</option>
              <option value="NETCO">NETCO</option>
            </select>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => handleActivatePromo(false)}
                className="nile-btn-primary py-2 px-3.5 text-xs"
              >
                {t.admin.activatePromoBtn}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => handleActivatePromo(true)}
                className="nile-btn-secondary py-2 px-3.5 text-xs"
              >
                {t.admin.clearPromoBtn}
              </button>
            </div>
          </div>

          <form onSubmit={handleSaveRules} className="lg:col-span-7 nile-card p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
                <Sliders className="h-4 w-4 text-nile-600" />
                <span>Section 2.6 System Configurations (DB-Driven)</span>
              </div>
              <button type="submit" disabled={busy} className="nile-btn-obsidian py-2 px-4 text-xs">
                {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>{t.admin.saveRulesBtn}</span>
              </button>
            </div>

            <div className="grid sm:grid-cols-2 gap-3 max-h-[460px] overflow-y-auto pe-1">
              {Object.entries(rules)
                .filter(([k]) => !k.startsWith('promo_'))
                .sort(([a], [b]) => a.localeCompare(b))
                .map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-[#E4E8EE] p-3 bg-[#FAFBFD]">
                    <label className="block font-mono text-[11px] font-bold text-[#475467] mb-1">
                      {k}
                    </label>
                    <input
                      type="text"
                      value={v}
                      onChange={(e) => setRules((prev) => ({ ...prev, [k]: e.target.value }))}
                      className="nile-input py-1.5 text-xs tabular-num"
                      dir="ltr"
                    />
                  </div>
                ))}
            </div>
          </form>
        </div>
      )}

      {/* TAB 4: SETTLEMENT RECONCILIATION & NETCO BATCH */}
      {tab === 'recon' && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="nile-card p-6 space-y-4">
            <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
              <FileSpreadsheet className="h-4 w-4 text-nile-600" />
              <span>Nightly Settlement CSV Reconciliation</span>
            </div>
            <select
              value={reconBiller}
              onChange={(e) => setReconBiller(e.target.value)}
              className="nile-input text-xs font-mono"
            >
              <option value="ELECTROCO">ELECTROCO</option>
              <option value="AQUACO">AQUACO</option>
              <option value="TOPUPNET">TOPUPNET</option>
              <option value="NETCO">NETCO</option>
            </select>
            <textarea
              rows={5}
              value={reconCsv}
              onChange={(e) => setReconCsv(e.target.value)}
              className="nile-input font-mono text-xs"
              dir="ltr"
            />
            <button
              type="button"
              disabled={busy}
              onClick={handleRunRecon}
              className="nile-btn-primary text-xs"
            >
              {t.admin.runReconBtn}
            </button>
            {reconResult && (
              <pre className="rounded-lg bg-obsidian-900 text-[#9BF0D0] p-3.5 text-[11px] font-mono overflow-x-auto">
                {reconResult}
              </pre>
            )}
          </div>

          <div className="nile-card p-6 space-y-4">
            <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
              <FileSpreadsheet className="h-4 w-4 text-brass-600" />
              <span>NetCo Daily Batch CSV Export &amp; Morning Ingest</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={handleExportNetco}
                className="nile-btn-secondary text-xs"
              >
                {t.admin.exportNetcoBtn}
              </button>
              <button
                type="button"
                disabled={busy || !netcoCsv.trim()}
                onClick={handleIngestNetco}
                className="nile-btn-obsidian text-xs"
              >
                {t.admin.ingestNetcoBtn}
              </button>
            </div>
            <textarea
              rows={8}
              value={netcoCsv}
              onChange={(e) => setNetcoCsv(e.target.value)}
              placeholder="payment_reference,status,biller_reference&#10;PAY-...,PAID,NETCO-001"
              className="nile-input font-mono text-xs"
              dir="ltr"
            />
          </div>
        </div>
      )}

      {/* TAB 5: AGENT TERMINAL ONBOARDING (US-37) */}
      {tab === 'agents' && (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!session) return;
              setBusy(true);
              setBanner(null);
              try {
                const res = await api.onboardAgent(session.accessToken, {
                  full_name: agentName.trim(),
                  national_id: agentNid.trim(),
                  phone_number: agentPhone.trim(),
                  password: agentPassword,
                  terminal_id: agentTerminalId.trim(),
                  shop_name: agentShopName.trim(),
                });
                setOnboardedAgent(res);
                setBanner({
                  type: 'ok',
                  msg: `Onboarded ${res.shop_name} (${res.terminal_id}) with VERIFIED KYC & EGP float wallet.`,
                });
                setAgentName('');
                setAgentNid('');
                setAgentPhone('');
                setAgentPassword('');
                setAgentTerminalId('');
                setAgentShopName('');
                await loadAll();
              } catch (err) {
                setBanner({
                  type: 'err',
                  msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Onboarding failed.',
                });
              } finally {
                setBusy(false);
              }
            }}
            className="lg:col-span-7 nile-card p-6 space-y-4 border-t-4 border-t-nile-600"
          >
            <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
              <Store className="h-4 w-4 text-nile-600" />
              <span>{t.admin.onboardAgentTitle}</span>
            </div>
            <p className="text-xs text-[#556275]">{t.admin.onboardAgentSub}</p>

            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={agentName}
                  onChange={(e) => setAgentName(e.target.value)}
                  placeholder="El-Salam Retail Agent"
                  className="nile-input text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1">
                  Egyptian National ID (14 digits)
                </label>
                <input
                  type="text"
                  required
                  value={agentNid}
                  onChange={(e) => setAgentNid(e.target.value)}
                  placeholder="29505051234567"
                  className="nile-input font-mono text-xs"
                  dir="ltr"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1">
                  Mobile Number
                </label>
                <input
                  type="text"
                  required
                  value={agentPhone}
                  onChange={(e) => setAgentPhone(e.target.value)}
                  placeholder="+201099887755"
                  className="nile-input font-mono text-xs"
                  dir="ltr"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1">
                  Initial Password
                </label>
                <input
                  type="password"
                  required
                  value={agentPassword}
                  onChange={(e) => setAgentPassword(e.target.value)}
                  placeholder="AgentPassword#2026"
                  className="nile-input text-xs"
                  dir="ltr"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1">
                  POS Terminal ID
                </label>
                <input
                  type="text"
                  required
                  value={agentTerminalId}
                  onChange={(e) => setAgentTerminalId(e.target.value)}
                  placeholder="TERM-ALEX-002"
                  className="nile-input font-mono text-xs"
                  dir="ltr"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1">Shop Name</label>
                <input
                  type="text"
                  required
                  value={agentShopName}
                  onChange={(e) => setAgentShopName(e.target.value)}
                  placeholder="El-Salam PayLink POS"
                  className="nile-input text-xs"
                />
              </div>
            </div>

            <button type="submit" disabled={busy} className="nile-btn-primary text-xs">
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>{t.admin.onboardAgentBtn}</span>
            </button>
          </form>

          <div className="lg:col-span-5 nile-card p-6 bg-[#FAFBFD] space-y-3 text-xs">
            <div className="font-bold text-[#0A1628]">Provisioned Terminal Details</div>
            {onboardedAgent ? (
              <div className="space-y-2 font-mono">
                <div>
                  <span className="text-[#667085]">Terminal:</span> {onboardedAgent.terminal_id}
                </div>
                <div>
                  <span className="text-[#667085]">Shop:</span> {onboardedAgent.shop_name}
                </div>
                <div>
                  <span className="text-[#667085]">KYC Tier:</span> {onboardedAgent.verification_level}
                </div>
                <div className="break-all">
                  <span className="text-[#667085]">Wallet ID:</span> {onboardedAgent.wallet_id}
                </div>
                <div className="break-all">
                  <span className="text-[#667085]">User ID:</span> {onboardedAgent.user_id}
                </div>
              </div>
            ) : (
              <p className="text-[#556275]">
                Submit the form to create a new VERIFIED Retail Agent and POS Terminal (
                <code className="font-mono">POST /api/v1/admin/agents</code>).
              </p>
            )}
          </div>
        </div>
      )}

      {/* TAB 6: IMMUTABLE SECURITY AUDIT LOGS */}
      {tab === 'audit' && (
        <div className="space-y-4">
          <div className="nile-card p-4 flex flex-wrap items-center gap-3">
            <select
              value={auditFilter}
              onChange={(e) => setAuditFilter(e.target.value)}
              className="nile-input max-w-xs text-xs font-mono"
            >
              <option value="">{t.admin.auditFilterAll}</option>
              <option value="REGISTER_ACCOUNT">REGISTER_ACCOUNT</option>
              <option value="TOPUP">TOPUP</option>
              <option value="HOLD">HOLD</option>
              <option value="CAPTURE">CAPTURE</option>
              <option value="RELEASE">RELEASE</option>
              <option value="BILLER_EDIT">BILLER_EDIT</option>
              <option value="CONFIG_UPDATE">CONFIG_UPDATE</option>
              <option value="VERIFY_ACCOUNT">VERIFY_ACCOUNT</option>
              <option value="BLOCK_ACCOUNT">BLOCK_ACCOUNT</option>
              <option value="RECONCILIATION_RUN">RECONCILIATION_RUN</option>
            </select>
          </div>

          <div className="nile-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-3 px-4 text-start font-semibold">Action</th>
                    <th className="py-3 px-4 text-start font-semibold">Actor</th>
                    <th className="py-3 px-4 text-start font-semibold">Reason</th>
                    <th className="py-3 px-4 text-start font-semibold">Correlation</th>
                    <th className="py-3 px-4 text-start font-semibold">{t.common.date}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {auditLogs.map((log) => (
                    <React.Fragment key={log.id}>
                      <tr
                        onClick={() =>
                          setExpandedAuditId(expandedAuditId === log.id ? null : log.id)
                        }
                        className="cursor-pointer hover:bg-[#FAFBFD]"
                      >
                        <td className="py-3 px-4 font-mono font-bold text-nile-800">
                          {log.action_type}
                        </td>
                        <td className="py-3 px-4 font-mono text-[11px] text-[#344054]">
                          {log.actor_role}
                        </td>
                        <td className="py-3 px-4 text-[#1D2939]">{log.reason}</td>
                        <td className="py-3 px-4 font-mono text-[10px] text-[#667085]">
                          {log.correlation_id?.slice(0, 14) || '—'}
                        </td>
                        <td className="py-3 px-4 text-[#667085] tabular-num">
                          {new Date(log.created_at).toLocaleString()}
                        </td>
                      </tr>
                      {expandedAuditId === log.id && (
                        <tr className="bg-[#F8FAFC]">
                          <td colSpan={5} className="p-4">
                            <div className="grid md:grid-cols-2 gap-3 text-[11px] font-mono">
                              <div className="rounded-lg border border-[#E4E8EE] bg-white p-3">
                                <div className="font-bold text-[#667085] mb-1">before_state</div>
                                <pre className="overflow-x-auto text-[#344054]">
                                  {JSON.stringify(log.before_state, null, 2)}
                                </pre>
                              </div>
                              <div className="rounded-lg border border-nile-200 bg-nile-50/40 p-3">
                                <div className="font-bold text-nile-800 mb-1">after_state</div>
                                <pre className="overflow-x-auto text-[#0A1628]">
                                  {JSON.stringify(log.after_state, null, 2)}
                                </pre>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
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
