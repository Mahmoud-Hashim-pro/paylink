import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Banknote,
  CheckCircle2,
  Coins,
  Download,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Store,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  api,
  AgentCommissionsResponse,
  ApiError,
  BillerItem,
  generateIdempotencyKey,
  InquiryResponse,
  PaymentListItem,
  PaymentReceipt,
  WalletView,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { PaymentStatusBadge } from '../components/StatusBadges';
import { cleanDisplayName, exportRowsToCsv } from '../components/uiHelpers';

interface AgentPosPageProps {
  section?: 'assisted' | 'cash' | 'commissions';
}

export const AgentPosPage: React.FC<AgentPosPageProps> = ({ section }) => {
  const { session, profile } = useAuth();
  const { locale, t } = useI18n();
  const welcomeName = cleanDisplayName(profile?.full_name || session?.displayName);

  const [tab, setTab] = useState<'assisted' | 'cash' | 'commissions'>(section ?? 'assisted');
  useEffect(() => {
    if (section) setTab(section);
  }, [section]);
  const [wallet, setWallet] = useState<WalletView | null>(null);
  const [billers, setBillers] = useState<BillerItem[]>([]);
  const [commissions, setCommissions] = useState<AgentCommissionsResponse | null>(null);
  const [payments, setPayments] = useState<PaymentListItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Assisted bill pay state
  const [billerCode, setBillerCode] = useState('ELECTROCO');
  const [inputVal, setInputVal] = useState('123456789');
  const [billAmt, setBillAmt] = useState('350.00');
  const [onBehalfCustomerId, setOnBehalfCustomerId] = useState('');
  const [quote, setQuote] = useState<InquiryResponse | null>(null);
  const [payReceipt, setPayReceipt] = useState<PaymentReceipt | null>(null);

  // Cash deposit state
  const [targetWalletId, setTargetWalletId] = useState('');
  const [cashAmount, setCashAmount] = useState('500.00');
  const [cashSuccess, setCashSuccess] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    try {
      const [bRes, pRes, wRes, cRes] = await Promise.all([
        api.listBillers(session.accessToken),
        api.listPayments(session.accessToken, 40),
        session.walletId ? api.getWallet(session.accessToken, session.walletId) : Promise.resolve(null),
        api.getAgentCommissions(session.accessToken, session.userId).catch(() => null),
      ]);
      setBillers(bRes.billers);
      setPayments(pRes.payments);
      if (wRes) setWallet(wRes);
      if (cRes) setCommissions(cRes);
    } finally {
      setLoading(false);
    }
  }, [session]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const inputFieldKey = (code: string) => {
    if (code === 'AQUACO') return 'account_number';
    if (code === 'TOPUPNET') return 'phone_number';
    if (code === 'NETCO') return 'subscriber_id';
    return 'meter_number';
  };

  const handleSelectBiller = (code: string) => {
    setBillerCode(code);
    setPayReceipt(null);
    setQuote(null);
    if (code === 'ELECTROCO') setInputVal('123456789');
    else if (code === 'AQUACO') setInputVal('WATER-001');
    else if (code === 'TOPUPNET') setInputVal('+201012345678');
    else if (code === 'NETCO') setInputVal('NET-POS-442');
  };

  const handleInquire = async () => {
    if (!session) return;
    setBusy(true);
    setError(null);
    setQuote(null);
    try {
      const res = await api.inquireBill(session.accessToken, {
        biller_code: billerCode,
        customer_inputs: { [inputFieldKey(billerCode)]: inputVal },
        quote_amount: billAmt.trim() || undefined,
      });
      setQuote(res);
      setBillAmt(res.bill_amount);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Inquiry failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleReplenishFloat = async () => {
    if (!session?.walletId) return;
    setBusy(true);
    setError(null);
    try {
      await api.topUpWallet(
        session.accessToken,
        session.walletId,
        '5000.00',
        'SIMULATED_CARD',
        generateIdempotencyKey('AGENT-FLOAT')
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Float top-up failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleAssistedPay = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setBusy(true);
    setError(null);
    setPayReceipt(null);
    try {
      const { data } = await api.payBill(
        session.accessToken,
        {
          biller_code: billerCode,
          bill_amount: billAmt,
          customer_inputs: { [inputFieldKey(billerCode)]: inputVal },
          customer_id: onBehalfCustomerId.trim() || undefined,
        },
        generateIdempotencyKey('POS-PAY')
      );
      setPayReceipt(data);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Assisted payment failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleCashDeposit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !targetWalletId.trim()) return;
    setBusy(true);
    setError(null);
    setCashSuccess(null);
    try {
      const { data } = await api.topUpWallet(
        session.accessToken,
        targetWalletId.trim(),
        cashAmount,
        'AGENT_CASH',
        generateIdempotencyKey('CASH-DEP')
      );
      setCashSuccess(
        `Credited ${data.amount} EGP (Ref: ${data.reference_id}). Customer balance: ${data.available_balance} EGP.`
      );
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Cash deposit failed.');
    } finally {
      setBusy(false);
    }
  };

  const chartData = (commissions?.commissions ?? [])
    .slice(0, 12)
    .reverse()
    .map((c, idx) => ({
      label: c.reference_id.slice(-6) || `#${idx + 1}`,
      egp: parseFloat(c.amount) || 0,
    }));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          {welcomeName && (
            <div className="inline-flex items-center gap-1.5 text-xs font-bold text-nile-700 mb-1">
              <Store className="h-3.5 w-3.5" />
              <span>{locale === 'ar' ? `أهلاً بك، ${welcomeName}` : `Welcome, ${welcomeName}`}</span>
            </div>
          )}
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {t.agent.pageTitle}
          </h1>
          <p className="text-sm text-[#556275] mt-0.5">{t.agent.pageSub}</p>
        </div>
        <div className="flex items-center gap-2.5">
          <button onClick={loadData} className="nile-btn-secondary py-2 px-3 text-xs">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={handleReplenishFloat}
            disabled={busy}
            className="nile-btn-primary py-2 px-4 text-xs"
          >
            <Plus className="h-4 w-4" />
            <span>{t.agent.selfTopupFloat}</span>
          </button>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="nile-card p-5 bg-obsidian-900 text-white">
          <div className="flex items-center justify-between text-xs text-[#98A6BA]">
            <span>{t.agent.terminalId}</span>
            <Store className="h-4 w-4 text-[#E8BD4B]" />
          </div>
          <div className="tabular-num text-xl font-extrabold mt-2">
            {session?.terminalId || 'TERM-CAIRO-001'}
          </div>
          <div className="text-[11px] text-[#9BF0D0] mt-1">Al-Nour PayLink POS · Active</div>
        </div>

        <div className="nile-card p-5 border-s-4 border-s-nile-600">
          <div className="text-xs font-semibold text-[#556275]">{t.agent.walletFloat}</div>
          <div className="tabular-num text-2xl font-extrabold text-[#0A1628] mt-2">
            {wallet?.available_balance ?? '0.00'}{' '}
            <span className="text-xs font-medium text-[#667085]">{t.common.egp}</span>
          </div>
        </div>

        <div className="nile-card p-5 border-s-4 border-s-brass-500">
          <div className="flex items-center justify-between text-xs font-semibold text-[#556275]">
            <span>{t.agent.totalCommissions}</span>
            <Coins className="h-4 w-4 text-brass-600" />
          </div>
          <div className="tabular-num text-2xl font-extrabold text-nile-700 mt-2">
            {commissions?.total_commissions_egp ?? '0.00'}{' '}
            <span className="text-xs font-medium text-[#667085]">{t.common.egp}</span>
          </div>
        </div>

        <div className="nile-card p-5">
          <div className="flex items-center justify-between text-xs font-semibold text-[#556275]">
            <span>{t.agent.completedAssisted}</span>
            <TrendingUp className="h-4 w-4 text-nile-600" />
          </div>
          <div className="tabular-num text-2xl font-extrabold text-[#0A1628] mt-2">
            {payments.length}
          </div>
        </div>
      </div>

      {/* Tabs (shown only when used standalone without sidebar section prop) */}
      {!section && (
      <div className="flex flex-wrap gap-2 border-b border-[#E4E8EE] pb-3">
        {[
          { key: 'assisted' as const, label: t.agent.tabAssistedPay },
          { key: 'cash' as const, label: t.agent.tabCashTopup },
          { key: 'commissions' as const, label: t.agent.tabCommissions },
        ].map((tb) => (
          <button
            key={tb.key}
            onClick={() => {
              setTab(tb.key);
              setError(null);
            }}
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

      {error && (
        <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3.5 text-xs text-[#B42318] flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {tab === 'assisted' && (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          <form onSubmit={handleAssistedPay} className="lg:col-span-7 nile-card p-6 space-y-4">
            <p className="text-xs text-[#556275]">{t.agent.assistedDesc}</p>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {billers.map((b) => (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => handleSelectBiller(b.code)}
                  className={`rounded-lg border p-2.5 text-xs font-bold transition-all ${
                    billerCode === b.code
                      ? 'border-nile-600 bg-nile-50 text-nile-900'
                      : 'border-[#E4E8EE] bg-white text-[#344054]'
                  }`}
                >
                  {b.code}
                </button>
              ))}
            </div>

            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {inputFieldKey(billerCode)
                    .split('_')
                    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
                    .join(' ')}
                </label>
                <input
                  type="text"
                  required
                  value={inputVal}
                  onChange={(e) => setInputVal(e.target.value)}
                  className="nile-input tabular-num"
                  dir="ltr"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {t.customer.billAmountLabel}
                </label>
                <input
                  type="text"
                  required
                  value={billAmt}
                  onChange={(e) => setBillAmt(e.target.value)}
                  className="nile-input tabular-num"
                  dir="ltr"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                On Behalf of Customer UUID (Optional — US-17)
              </label>
              <input
                type="text"
                value={onBehalfCustomerId}
                onChange={(e) => setOnBehalfCustomerId(e.target.value)}
                placeholder="Leave blank for anonymous walk-in customer"
                className="nile-input font-mono text-xs"
                dir="ltr"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {billerCode !== 'NETCO' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleInquire}
                  className="nile-btn-secondary"
                >
                  <Search className="h-4 w-4" />
                  <span>{t.customer.inquireBtn}</span>
                </button>
              )}
              <button type="submit" disabled={busy} className="nile-btn-primary">
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{t.customer.payNowBtn}</span>
              </button>
            </div>
          </form>

          <div className="lg:col-span-5 space-y-4">
            {quote && (
              <div className="nile-card p-5 space-y-2.5 text-xs border-t-4 border-t-obsidian-900">
                <div className="font-bold text-sm text-[#0A1628]">Live Quote (UC-13)</div>
                <div className="flex justify-between">
                  <span className="text-[#667085]">Subscriber</span>
                  <span className="font-semibold text-[#0A1628]">{quote.customer_name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#667085]">Bill + Fee</span>
                  <span className="tabular-num font-bold text-[#0A1628]">
                    {quote.bill_amount} + {quote.service_fee} = {quote.total_amount} EGP
                  </span>
                </div>
                <div className="flex justify-between text-nile-700 font-bold">
                  <span>Est. 40% Commission</span>
                  <span className="tabular-num">
                    +{(parseFloat(quote.service_fee) * 0.4).toFixed(2)} EGP
                  </span>
                </div>
              </div>
            )}
            {payReceipt ? (
              <div className="nile-card p-6 space-y-4 border-t-4 border-t-nile-600">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm font-bold text-[#0A1628]">
                    {payReceipt.reference_number}
                  </span>
                  <PaymentStatusBadge status={payReceipt.status} />
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-[#F8FAFC] p-3 border border-[#E4E8EE]">
                    <div className="text-[#667085]">Total Charged</div>
                    <div className="tabular-num font-bold text-[#0A1628] mt-0.5">
                      {payReceipt.total_amount} EGP
                    </div>
                  </div>
                  <div className="rounded-lg bg-nile-50 p-3 border border-nile-200">
                    <div className="text-nile-800 font-medium">Agent Commission (40%)</div>
                    <div className="tabular-num font-extrabold text-nile-700 mt-0.5">
                      +{payReceipt.agent_commission} EGP
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="nile-card p-6 bg-[#FAFBFD] text-xs text-[#556275] space-y-2">
                <div className="font-bold text-[#0A1628]">40% Commission Settlement Rule</div>
                <p>
                  Commission is credited to the agent&apos;s AVAILABLE ledger bucket strictly upon
                  biller confirmation (`Completed`). Failed or refunded bills accrue 0.00 EGP
                  commission.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'cash' && (
        <form onSubmit={handleCashDeposit} className="nile-card p-6 max-w-xl space-y-4">
          <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
            <Banknote className="h-4 w-4 text-nile-600" />
            <span>{t.agent.tabCashTopup}</span>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#344054] mb-1.5">
              {t.agent.customerWalletId}
            </label>
            <input
              type="text"
              required
              value={targetWalletId}
              onChange={(e) => setTargetWalletId(e.target.value)}
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              className="nile-input font-mono text-xs"
              dir="ltr"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#344054] mb-1.5">
              {t.agent.cashAmount}
            </label>
            <input
              type="text"
              required
              value={cashAmount}
              onChange={(e) => setCashAmount(e.target.value)}
              className="nile-input tabular-num"
              dir="ltr"
            />
          </div>

          <button type="submit" disabled={busy} className="nile-btn-primary">
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            <span>{t.agent.depositCashBtn}</span>
          </button>

          {cashSuccess && (
            <div className="rounded-lg border border-nile-200 bg-nile-50 p-3 text-xs text-nile-900 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-nile-600 shrink-0" />
              <span>{cashSuccess}</span>
            </div>
          )}
        </form>
      )}

      {tab === 'commissions' && (
        <div className="space-y-6">
          <div className="nile-card p-6">
            <h3 className="text-sm font-bold text-[#0A1628] mb-4">
              {t.agent.commissionChartTitle}
            </h3>
            {chartData.length === 0 ? (
              <div className="py-10 text-center text-xs text-[#667085]">
                {t.agent.noCommissions}
              </div>
            ) : (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E4E8EE" />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#667085' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#667085' }} />
                    <Tooltip />
                    <Bar dataKey="egp" name="Commission (EGP)" fill="#0B6E4F" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="nile-card overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#E4E8EE] bg-[#FAFBFD]">
              <span className="text-xs font-bold text-[#0A1628]">
                Itemized 40% Commission Statement ({commissions?.count ?? 0})
              </span>
              <button
                type="button"
                onClick={() =>
                  exportRowsToCsv(
                    'paylink-agent-commissions.csv',
                    ['Reference', 'Commission EGP', 'Date'],
                    (commissions?.commissions ?? []).map((c) => [c.reference_id, c.amount, c.created_at])
                  )
                }
                className="nile-btn-secondary py-1 px-2.5 text-[11px]"
              >
                <Download className="h-3 w-3" />
                <span>Export CSV</span>
              </button>
            </div>
            <table className="w-full text-xs text-start">
              <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                <tr>
                  <th className="py-3 px-4 text-start font-semibold">{t.common.reference}</th>
                  <th className="py-3 px-4 text-end font-semibold">{t.common.amount}</th>
                  <th className="py-3 px-4 text-start font-semibold">{t.common.date}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDF1F5]">
                {(commissions?.commissions ?? []).map((c) => (
                  <tr key={c.id} className="hover:bg-[#FAFBFD]">
                    <td className="py-3 px-4 font-mono font-semibold text-[#0A1628]">
                      {c.reference_id}
                    </td>
                    <td className="py-3 px-4 text-end tabular-num font-bold text-nile-700">
                      +{c.amount} EGP
                    </td>
                    <td className="py-3 px-4 text-[#667085] tabular-num">
                      {new Date(c.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
