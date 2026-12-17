import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Bell,
  CheckCircle2,
  Loader2,
  Lock,
  RefreshCw,
  Search,
  ShieldCheck,
  Unlock,
} from 'lucide-react';
import {
  api,
  ApiError,
  DiscrepancyItem,
  PaymentListItem,
  RefundRequestItem,
  SupportAccountItem,
  SupportPaymentForensics,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import {
  AccountStatusBadge,
  KycBadge,
  PaymentStatusBadge,
} from '../components/StatusBadges';
import { cleanDisplayName } from '../components/uiHelpers';

interface SupportConsolePageProps {
  section?: 'forensics' | 'accounts' | 'refunds' | 'discrepancies';
}

export const SupportConsolePage: React.FC<SupportConsolePageProps> = ({ section }) => {
  const { session, profile } = useAuth();
  const { locale, t } = useI18n();
  const welcomeName = cleanDisplayName(profile?.full_name || session?.displayName);

  const [tab, setTab] = useState<'forensics' | 'accounts' | 'refunds' | 'discrepancies'>(
    section ?? 'forensics'
  );
  const [accountQuery, setAccountQuery] = useState('');
  useEffect(() => {
    if (section) setTab(section);
  }, [section]);
  const [recentPayments, setRecentPayments] = useState<PaymentListItem[]>([]);
  const [accounts, setAccounts] = useState<SupportAccountItem[]>([]);
  const [refunds, setRefunds] = useState<RefundRequestItem[]>([]);
  const [discrepancies, setDiscrepancies] = useState<DiscrepancyItem[]>([]);

  const [searchRef, setSearchRef] = useState('');
  const [forensics, setForensics] = useState<SupportPaymentForensics | null>(null);
  const [auditReason, setAuditReason] = useState('Verified compliance documentation');
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; msg: string } | null>(null);

  const loadAll = useCallback(async () => {
    if (!session) return;
    setBusy(true);
    try {
      const [pRes, aRes, rRes, dRes] = await Promise.all([
        api.listPayments(session.accessToken, 40),
        api.listSupportAccounts(session.accessToken),
        api.listRefundRequests(session.accessToken),
        api.listDiscrepancies(session.accessToken),
      ]);
      setRecentPayments(pRes.payments);
      setAccounts(aRes.accounts);
      setRefunds(rRes.refund_requests);
      setDiscrepancies(dRes.discrepancies);
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Failed loading support data.',
      });
    } finally {
      setBusy(false);
    }
  }, [session]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const inspectPayment = async (ref: string, preserveBanner = false) => {
    if (!session || !ref.trim()) return;
    setBusy(true);
    if (!preserveBanner) setBanner(null);
    try {
      const data = await api.supportPaymentForensics(session.accessToken, ref.trim());
      setForensics(data);
      setSearchRef(ref.trim());
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Payment not found.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleRequery = async (ref: string) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      await api.requeryPayment(session.accessToken, ref);
      await inspectPayment(ref, true);
      await loadAll();
      setBanner({ type: 'ok', msg: `Re-queried biller for ${ref}.` });
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Re-query failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyAccount = async (userId: string) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      await api.verifyAccount(session.accessToken, userId, auditReason || 'KYC verified');
      setBanner({ type: 'ok', msg: 'Account upgraded to VERIFIED (30,000 EGP daily cap).' });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Verification failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleBlockToggle = async (acc: SupportAccountItem) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      if (acc.status === 'ACTIVE') {
        await api.blockAccount(
          session.accessToken,
          acc.user_id,
          auditReason || 'Compliance freeze'
        );
        setBanner({ type: 'ok', msg: `Account ${acc.phone_number} frozen and logged.` });
      } else {
        await api.unblockAccount(
          session.accessToken,
          acc.user_id,
          auditReason || 'Cleared by support'
        );
        setBanner({ type: 'ok', msg: `Account ${acc.phone_number} reactivated.` });
      }
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Account action failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleApproveRefund = async (reqId: string) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.approveRefundRequest(
        session.accessToken,
        reqId,
        auditReason || 'Approved by support'
      );
      setBanner({
        type: 'ok',
        msg: `Approved dispute refund (${String(res.credited_amount)} EGP credited; Payment stays ${String(res.payment_status)}).`,
      });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Approval failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleResolveDisc = async (
    discId: string,
    status: 'UNDER_REVIEW' | 'RESOLVED'
  ) => {
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      await api.resolveDiscrepancy(
        session.accessToken,
        discId,
        status,
        auditReason || `Updated to ${status}`
      );
      setBanner({ type: 'ok', msg: `Discrepancy marked ${status}.` });
      await loadAll();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Resolution failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const pendingRefundCount = refunds.filter((r) => r.status === 'PENDING').length;
  const openDiscCount = discrepancies.filter((d) => d.resolution_status !== 'RESOLVED').length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          {welcomeName && (
            <div className="inline-flex items-center gap-1.5 text-xs font-bold text-nile-700 mb-1">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>{locale === 'ar' ? `أهلاً بك، ${welcomeName}` : `Welcome, ${welcomeName}`}</span>
            </div>
          )}
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {t.support.pageTitle}
          </h1>
          <p className="text-sm text-[#556275] mt-0.5">{t.support.pageSub}</p>
        </div>
        <button onClick={loadAll} className="nile-btn-secondary py-2 px-3.5 text-xs">
          <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} />
          <span>{t.customer.refreshBtn}</span>
        </button>
      </div>

      {/* Navigation Tabs (hidden when driven by dedicated sidebar route) */}
      {!section && (
      <div className="flex flex-wrap gap-2 border-b border-[#E4E8EE] pb-3">
        {[
          { key: 'forensics' as const, label: t.support.tabForensics },
          { key: 'accounts' as const, label: `${t.support.tabAccounts} (${accounts.length})` },
          { key: 'refunds' as const, label: `${t.support.tabRefunds} (${pendingRefundCount})` },
          {
            key: 'discrepancies' as const,
            label: `${t.support.tabDiscrepancies} (${openDiscCount})`,
          },
        ].map((tb) => (
          <button
            key={tb.key}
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
      )}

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

      {/* TAB 1: PAYMENT FORENSICS */}
      {tab === 'forensics' && (
        <div className="space-y-6">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              inspectPayment(searchRef);
            }}
            className="nile-card p-4 flex flex-col sm:flex-row gap-3"
          >
            <div className="relative flex-1">
              <Search className="h-4 w-4 text-[#8A96A8] absolute top-3 start-3.5" />
              <input
                type="text"
                value={searchRef}
                onChange={(e) => setSearchRef(e.target.value)}
                placeholder={t.support.searchPlaceholder}
                className="nile-input ps-10 font-mono text-xs"
              />
            </div>
            <button type="submit" disabled={busy} className="nile-btn-primary text-xs">
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>{t.support.searchBtn}</span>
            </button>
          </form>

          {forensics && (
            <div className="grid lg:grid-cols-12 gap-6 items-start">
              {/* Left: Deterministic State Timeline */}
              <div className="lg:col-span-7 nile-card p-6 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#EDF1F5]">
                  <div>
                    <div className="font-mono text-sm font-extrabold text-[#0A1628]">
                      {forensics.payment.reference_number}
                    </div>
                    <div className="text-[11px] font-mono text-[#667085] mt-0.5">
                      X-Correlation-ID: {forensics.payment.correlation_id}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <PaymentStatusBadge status={forensics.payment.status} />
                    {forensics.payment.status === 'Unknown' && (
                      <button
                        onClick={() => handleRequery(forensics.payment.reference_number)}
                        className="nile-btn-obsidian py-1.5 px-3 text-[11px]"
                      >
                        {t.support.requeryBtn}
                      </button>
                    )}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#556275] mb-3">
                    {t.support.timelineTitle}
                  </h3>
                  <div className="space-y-2.5">
                    {forensics.state_transitions.map((tr, i) => (
                      <div
                        key={i}
                        className="rounded-lg border border-[#E4E8EE] bg-[#FAFBFD] p-3 flex flex-wrap items-center justify-between gap-3 text-xs"
                      >
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[11px] font-semibold text-[#667085]">
                            {tr.from_state}
                          </span>
                          <ArrowRight className="h-3.5 w-3.5 text-nile-600" />
                          <PaymentStatusBadge status={tr.to_state} />
                        </div>
                        <div className="flex items-center gap-3 text-[11px] font-mono text-[#556275]">
                          <span>{tr.trigger_event}</span>
                          <span className="rounded bg-white border border-[#E4E8EE] px-1.5 py-0.5 text-[#0A1628]">
                            {tr.latency_ms}ms
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Right: Ledger Postings + Notification Outbox */}
              <div className="lg:col-span-5 space-y-4">
                <div className="nile-card p-5 space-y-3">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#556275]">
                    {t.support.ledgerPostingsTitle}
                  </h3>
                  <div className="space-y-2">
                    {forensics.ledger_entries.map((le) => (
                      <div
                        key={le.id}
                        className="flex items-center justify-between text-xs rounded-lg border border-[#EDF1F5] px-3 py-2"
                      >
                        <div>
                          <span className="font-mono text-[10px] font-bold text-[#667085] me-2">
                            {le.bucket}
                          </span>
                          <span className="font-mono font-medium text-[#0A1628]">
                            {le.entry_type}
                          </span>
                        </div>
                        <span
                          className={`tabular-num font-bold ${
                            le.amount.startsWith('-') ? 'text-[#B42318]' : 'text-nile-700'
                          }`}
                        >
                          {le.amount} EGP
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="nile-card p-5 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#556275]">
                    <Bell className="h-3.5 w-3.5 text-nile-600" />
                    <span>{t.support.notificationsTitle}</span>
                  </div>
                  {forensics.notifications.length === 0 ? (
                    <div className="text-xs text-[#667085]">No notifications emitted yet.</div>
                  ) : (
                    <div className="space-y-2">
                      {forensics.notifications.map((n) => (
                        <div
                          key={n.id}
                          className="rounded-lg border border-[#E4E8EE] bg-[#FAFBFD] p-3 space-y-1 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-[#0A1628]">{n.channel}</span>
                            <span className="rounded-full bg-nile-50 text-nile-800 px-2 py-0.5 text-[10px] font-bold">
                              {n.delivery_status} (×{n.attempt_count})
                            </span>
                          </div>
                          <p className="text-[11px] text-[#556275]">{n.rendered_message}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Clickable Recent Payments Picker */}
          <div className="nile-card overflow-hidden">
            <div className="px-5 py-3.5 border-b border-[#E4E8EE] bg-[#FAFBFD] text-xs font-bold text-[#0A1628]">
              Recent Platform Payments — Click any row to load Forensic Timeline
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-2.5 px-4 text-start font-semibold">{t.common.reference}</th>
                    <th className="py-2.5 px-4 text-start font-semibold">{t.common.biller}</th>
                    <th className="py-2.5 px-4 text-start font-semibold">{t.common.status}</th>
                    <th className="py-2.5 px-4 text-end font-semibold">{t.common.total}</th>
                    <th className="py-2.5 px-4 text-start font-semibold">{t.common.date}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {recentPayments.map((p) => (
                    <tr
                      key={p.payment_id}
                      onClick={() => inspectPayment(p.reference_number)}
                      className="cursor-pointer hover:bg-nile-50/40 transition-colors"
                    >
                      <td className="py-2.5 px-4 font-mono font-semibold text-nile-700 underline decoration-dotted">
                        {p.reference_number}
                      </td>
                      <td className="py-2.5 px-4 text-[#344054]">{p.biller_name}</td>
                      <td className="py-2.5 px-4">
                        <div className="flex items-center gap-2">
                          <PaymentStatusBadge status={p.status} />
                          {p.status === 'Unknown' && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={(e) => {
                                e.stopPropagation();
                                handleRequery(p.reference_number);
                              }}
                              className="nile-btn-obsidian py-1 px-2 text-[10px]"
                            >
                              {t.support.requeryBtn}
                            </button>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-end tabular-num font-bold">
                        {p.total_amount} EGP
                      </td>
                      <td className="py-2.5 px-4 text-[#667085] tabular-num">
                        {new Date(p.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: ACCOUNTS & KYC */}
      {tab === 'accounts' && (
        <div className="space-y-4">
          <div className="nile-card p-4 grid md:grid-cols-2 gap-3">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-[#8A96A8] absolute top-3 start-3" />
              <input
                type="text"
                value={accountQuery}
                onChange={(e) => setAccountQuery(e.target.value)}
                placeholder="Search name, phone, or role..."
                className="nile-input ps-9 text-xs"
              />
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs font-bold text-[#344054] shrink-0">
                {t.support.auditReasonLabel}:
              </label>
              <input
                type="text"
                value={auditReason}
                onChange={(e) => setAuditReason(e.target.value)}
                className="nile-input text-xs"
              />
            </div>
          </div>

          <div className="nile-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-3 px-4 text-start font-semibold">User</th>
                    <th className="py-3 px-4 text-start font-semibold">Role</th>
                    <th className="py-3 px-4 text-start font-semibold">KYC</th>
                    <th className="py-3 px-4 text-start font-semibold">{t.common.status}</th>
                    <th className="py-3 px-4 text-end font-semibold">Available / Held</th>
                    <th className="py-3 px-4 text-end font-semibold">{t.common.actions}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {accounts
                    .filter((a) => {
                      const q = accountQuery.trim().toLowerCase();
                      if (!q) return true;
                      return (
                        a.full_name.toLowerCase().includes(q) ||
                        a.phone_number.toLowerCase().includes(q) ||
                        a.role.toLowerCase().includes(q)
                      );
                    })
                    .map((acc) => (
                    <tr key={acc.user_id} className="hover:bg-[#FAFBFD]">
                      <td className="py-3 px-4">
                        <div className="font-semibold text-[#0A1628]">{acc.full_name}</div>
                        <div className="font-mono text-[11px] text-[#667085]">
                          {acc.phone_number} · NID {acc.national_id_masked}
                        </div>
                      </td>
                      <td className="py-3 px-4 font-mono font-bold text-[#344054]">{acc.role}</td>
                      <td className="py-3 px-4">
                        <KycBadge level={acc.verification_level} />
                      </td>
                      <td className="py-3 px-4">
                        <AccountStatusBadge status={acc.status} />
                      </td>
                      <td className="py-3 px-4 text-end tabular-num">
                        <span className="font-bold text-[#0A1628]">{acc.available_balance}</span>
                        <span className="text-[#98A2B3]"> / {acc.held_balance}</span>
                      </td>
                      <td className="py-3 px-4 text-end">
                        <div className="inline-flex items-center gap-2">
                          {acc.verification_level !== 'VERIFIED' && (
                            <button
                              disabled={busy}
                              onClick={() => handleVerifyAccount(acc.user_id)}
                              className="inline-flex items-center gap-1 rounded-md bg-nile-50 border border-nile-200 px-2.5 py-1 text-[11px] font-bold text-nile-800 hover:bg-nile-100"
                            >
                              <ShieldCheck className="h-3.5 w-3.5" />
                              {t.support.verifyKycBtn}
                            </button>
                          )}
                          {acc.role !== 'ADMIN' && (
                            <button
                              disabled={busy}
                              onClick={() => handleBlockToggle(acc)}
                              className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-[11px] font-bold ${
                                acc.status === 'ACTIVE'
                                  ? 'border-[#FECDCA] bg-[#FEF3F2] text-[#B42318] hover:bg-[#FEE4E2]'
                                  : 'border-nile-200 bg-nile-50 text-nile-800 hover:bg-nile-100'
                              }`}
                            >
                              {acc.status === 'ACTIVE' ? (
                                <>
                                  <Lock className="h-3 w-3" />
                                  {t.support.blockBtn}
                                </>
                              ) : (
                                <>
                                  <Unlock className="h-3 w-3" />
                                  {t.support.unblockBtn}
                                </>
                              )}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: DISPUTE REFUNDS */}
      {tab === 'refunds' && (
        <div className="nile-card overflow-hidden">
          {refunds.length === 0 ? (
            <div className="p-8 text-center text-xs text-[#667085]">{t.support.emptyQueue}</div>
          ) : (
            <table className="w-full text-xs">
              <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                <tr>
                  <th className="py-3 px-4 text-start font-semibold">{t.common.reference}</th>
                  <th className="py-3 px-4 text-start font-semibold">Reason</th>
                  <th className="py-3 px-4 text-end font-semibold">{t.common.amount}</th>
                  <th className="py-3 px-4 text-start font-semibold">{t.common.status}</th>
                  <th className="py-3 px-4 text-end font-semibold">{t.common.actions}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDF1F5]">
                {refunds.map((r) => (
                  <tr key={r.id}>
                    <td className="py-3 px-4 font-mono font-semibold text-[#0A1628]">
                      {r.payment_reference}
                    </td>
                    <td className="py-3 px-4 text-[#344054]">{r.reason}</td>
                    <td className="py-3 px-4 text-end tabular-num font-bold">
                      {r.total_amount} EGP
                    </td>
                    <td className="py-3 px-4">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                          r.status === 'APPROVED'
                            ? 'bg-nile-50 text-nile-800'
                            : 'bg-brass-50 text-brass-600'
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-end">
                      {r.status === 'PENDING' && (
                        <button
                          disabled={busy}
                          onClick={() => handleApproveRefund(r.id)}
                          className="nile-btn-primary py-1.5 px-3 text-[11px]"
                        >
                          {t.support.approveRefundBtn}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* TAB 4: RECONCILIATION DISCREPANCIES */}
      {tab === 'discrepancies' && (
        <div className="nile-card overflow-hidden">
          {discrepancies.length === 0 ? (
            <div className="p-8 text-center text-xs text-[#667085]">{t.support.emptyQueue}</div>
          ) : (
            <table className="w-full text-xs">
              <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                <tr>
                  <th className="py-3 px-4 text-start font-semibold">Biller Ref</th>
                  <th className="py-3 px-4 text-start font-semibold">Type</th>
                  <th className="py-3 px-4 text-end font-semibold">Internal vs Biller</th>
                  <th className="py-3 px-4 text-start font-semibold">{t.common.status}</th>
                  <th className="py-3 px-4 text-end font-semibold">{t.common.actions}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDF1F5]">
                {discrepancies.map((d) => (
                  <tr key={d.id}>
                    <td className="py-3 px-4 font-mono font-semibold text-[#0A1628]">
                      {d.biller_reference}
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] text-[#B42318]">
                      {d.discrepancy_type}
                    </td>
                    <td className="py-3 px-4 text-end tabular-num">
                      {d.internal_amount} / <strong>{d.biller_amount} EGP</strong>
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px] font-bold">
                      {d.resolution_status}
                    </td>
                    <td className="py-3 px-4 text-end space-x-2 rtl:space-x-reverse">
                      {d.resolution_status !== 'RESOLVED' && (
                        <>
                          <button
                            disabled={busy}
                            onClick={() => handleResolveDisc(d.id, 'UNDER_REVIEW')}
                            className="nile-btn-secondary py-1 px-2.5 text-[11px]"
                          >
                            {t.support.underReviewBtn}
                          </button>
                          <button
                            disabled={busy}
                            onClick={() => handleResolveDisc(d.id, 'RESOLVED')}
                            className="nile-btn-primary py-1 px-2.5 text-[11px]"
                          >
                            {t.support.resolveBtn}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
};
