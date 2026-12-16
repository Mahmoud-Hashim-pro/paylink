import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Download, RefreshCw, Search, ShieldCheck } from 'lucide-react';
import {
  api,
  LedgerTransaction,
  PaymentListItem,
  PaymentReceipt,
  RefundRequestItem,
  WalletView,
} from '../api/client';
import { ReceiptDrawer } from '../components/ReceiptDrawer';
import { PaymentStatusBadge } from '../components/StatusBadges';
import { exportRowsToCsv, formatMoney } from '../components/uiHelpers';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

export const TransactionsPage: React.FC = () => {
  const { session } = useAuth();
  const { locale, t } = useI18n();
  const isAr = locale === 'ar';

  const [tab, setTab] = useState<'payments' | 'ledger' | 'disputes'>('payments');
  const [wallet, setWallet] = useState<WalletView | null>(null);
  const [payments, setPayments] = useState<PaymentListItem[]>([]);
  const [ledger, setLedger] = useState<LedgerTransaction[]>([]);
  const [disputes, setDisputes] = useState<RefundRequestItem[]>([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [billerFilter, setBillerFilter] = useState('ALL');
  const [bucketFilter, setBucketFilter] = useState('ALL');
  const [receipt, setReceipt] = useState<PaymentReceipt | null>(null);

  const loadAll = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    try {
      const [pRes, wRes, lRes, dRes] = await Promise.all([
        api.listPayments(session.accessToken, 100),
        session.walletId ? api.getWallet(session.accessToken, session.walletId) : Promise.resolve(null),
        session.walletId
          ? api.getWalletTransactions(session.accessToken, session.walletId, 150)
          : Promise.resolve({ wallet_id: '', count: 0, transactions: [] }),
        api.listMyRefundRequests(session.accessToken).catch(() => ({ count: 0, refund_requests: [] })),
      ]);
      setPayments(pRes.payments);
      if (wRes) setWallet(wRes);
      setLedger(lRes.transactions);
      setDisputes(dRes.refund_requests);
    } finally {
      setLoading(false);
    }
  }, [session]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const filteredPayments = useMemo(() => {
    const q = search.trim().toLowerCase();
    return payments.filter((p) => {
      if (statusFilter !== 'ALL' && p.status !== statusFilter) return false;
      if (billerFilter !== 'ALL' && p.biller_code !== billerFilter) return false;
      if (!q) return true;
      return (
        p.reference_number.toLowerCase().includes(q) ||
        p.biller_name.toLowerCase().includes(q) ||
        (p.biller_reference || '').toLowerCase().includes(q)
      );
    });
  }, [payments, search, statusFilter, billerFilter]);

  const filteredLedger = useMemo(() => {
    const q = search.trim().toLowerCase();
    return ledger.filter((tx) => {
      if (bucketFilter !== 'ALL' && tx.ledger_bucket !== bucketFilter) return false;
      if (!q) return true;
      return (
        tx.reference_id.toLowerCase().includes(q) ||
        tx.entry_type.toLowerCase().includes(q)
      );
    });
  }, [ledger, search, bucketFilter]);

  const billerCodes = useMemo(
    () => Array.from(new Set(payments.map((p) => p.biller_code))).sort(),
    [payments]
  );

  const openReceipt = async (p: PaymentListItem) => {
    if (!session) return;
    try {
      const full = await api.getPaymentReceipt(session.accessToken, p.reference_number);
      setReceipt({
        ...full,
        biller_code: full.biller_code || p.biller_code || p.biller_name,
        biller_reference: full.biller_reference ?? p.biller_reference,
        message: full.message || `${p.biller_name} — ${full.status || p.status}`,
      });
    } catch {
      setReceipt({
        payment_id: p.payment_id,
        reference_number: p.reference_number,
        status: p.status,
        biller_code: p.biller_code,
        biller_reference: p.biller_reference,
        bill_amount: p.bill_amount,
        service_fee: p.service_fee,
        total_amount: p.total_amount,
        agent_commission: p.agent_commission,
        failure_reason: p.failure_reason,
        message: `${p.biller_name} — ${p.status}`,
        wallet_available_balance: wallet?.available_balance ?? '0.00',
        wallet_held_balance: wallet?.held_balance ?? '0.00',
        correlation_id: p.correlation_id,
        elapsed_ms: 0,
      });
    }
  };

  const handleExport = () => {
    if (tab === 'payments') {
      exportRowsToCsv(
        'paylink-payments.csv',
        ['Reference', 'Biller', 'Status', 'Bill EGP', 'Fee EGP', 'Total EGP', 'Biller Ref', 'Date'],
        filteredPayments.map((p) => [
          p.reference_number,
          p.biller_code,
          p.status,
          p.bill_amount,
          p.service_fee,
          p.total_amount,
          p.biller_reference || '',
          p.created_at,
        ])
      );
    } else if (tab === 'ledger') {
      exportRowsToCsv(
        'paylink-ledger.csv',
        ['Bucket', 'Entry Type', 'Reference', 'Amount EGP', 'Correlation ID', 'Date'],
        filteredLedger.map((r) => [
          r.ledger_bucket,
          r.entry_type,
          r.reference_id,
          r.amount,
          r.correlation_id,
          r.created_at,
        ])
      );
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {isAr ? 'المعاملات والدفتر المحاسبي والنزاعات' : 'Transactions, Ledger & Disputes'}
          </h1>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'ابحث في إيصالاتك، راجع قيود الدفتر المزدوج غير القابل للتعديل، وتابع طلبات الاسترداد (US-03 / US-05 / US-27).'
              : 'Search receipts, inspect immutable double-bucket ledger postings, and track refund disputes (US-03 / US-05 / US-27).'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {tab !== 'disputes' && (
            <button onClick={handleExport} className="nile-btn-secondary py-2 px-3.5 text-xs">
              <Download className="h-3.5 w-3.5" />
              <span>{isAr ? 'تصدير CSV' : 'Export CSV'}</span>
            </button>
          )}
          <button onClick={loadAll} className="nile-btn-secondary py-2 px-3.5 text-xs">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.customer.refreshBtn}</span>
          </button>
        </div>
      </div>

      {/* Tabs + Filters */}
      <div className="nile-card p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {[
            { key: 'payments' as const, label: `${t.customer.tabPayments} (${payments.length})` },
            { key: 'ledger' as const, label: `${t.customer.tabLedger} (${ledger.length})` },
            {
              key: 'disputes' as const,
              label: `${isAr ? 'طلبات الاسترداد' : 'My Disputes'} (${disputes.length})`,
            },
          ].map((tb) => (
            <button
              key={tb.key}
              onClick={() => setTab(tb.key)}
              className={`rounded-lg px-3.5 py-2 text-xs font-bold transition-colors ${
                tab === tb.key
                  ? 'bg-obsidian-900 text-white'
                  : 'bg-[#F4F6F9] text-[#475467] hover:bg-[#E4E8EE]'
              }`}
            >
              {tb.label}
            </button>
          ))}
        </div>

        {tab !== 'disputes' && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-[#8A96A8] absolute top-2.5 start-3" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={isAr ? 'بحث بالمرجع PAY-...' : 'Search ref PAY-...'}
                className="nile-input py-1.5 ps-8 text-xs w-44 sm:w-52 font-mono"
              />
            </div>
            {tab === 'payments' ? (
              <>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="nile-input py-1.5 text-xs w-auto"
                >
                  <option value="ALL">{isAr ? 'كل الحالات' : 'All Statuses'}</option>
                  {['Completed', 'Refunded', 'Unknown', 'SentToBiller', 'Failed', 'Rejected'].map(
                    (s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    )
                  )}
                </select>
                <select
                  value={billerFilter}
                  onChange={(e) => setBillerFilter(e.target.value)}
                  className="nile-input py-1.5 text-xs w-auto"
                >
                  <option value="ALL">{isAr ? 'كل الشركات' : 'All Billers'}</option>
                  {billerCodes.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </>
            ) : (
              <select
                value={bucketFilter}
                onChange={(e) => setBucketFilter(e.target.value)}
                className="nile-input py-1.5 text-xs w-auto"
              >
                <option value="ALL">{isAr ? 'كل الخانات' : 'All Buckets'}</option>
                <option value="AVAILABLE">AVAILABLE</option>
                <option value="HELD">HELD</option>
                <option value="REVENUE">REVENUE</option>
              </select>
            )}
          </div>
        )}
      </div>

      {/* Table Card */}
      <div className="nile-card overflow-hidden">
        <div className="overflow-x-auto">
          {tab === 'payments' &&
            (filteredPayments.length === 0 ? (
              <div className="p-10 text-center text-xs text-[#667085]">{t.customer.noPayments}</div>
            ) : (
              <table className="w-full text-xs text-start">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-3 px-4 font-semibold text-start">{t.common.reference}</th>
                    <th className="py-3 px-4 font-semibold text-start">{t.common.biller}</th>
                    <th className="py-3 px-4 font-semibold text-start">{t.common.status}</th>
                    <th className="py-3 px-4 font-semibold text-end">{t.common.amount}</th>
                    <th className="py-3 px-4 font-semibold text-end">{t.common.fee}</th>
                    <th className="py-3 px-4 font-semibold text-end">{t.common.total}</th>
                    <th className="py-3 px-4 font-semibold text-start">{t.common.date}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {filteredPayments.map((p) => (
                    <tr
                      key={p.payment_id}
                      onClick={() => openReceipt(p)}
                      className="cursor-pointer hover:bg-nile-50/40 transition-colors"
                    >
                      <td className="py-3 px-4 font-mono font-semibold text-nile-700 underline decoration-dotted">
                        {p.reference_number}
                      </td>
                      <td className="py-3 px-4 text-[#344054] font-medium">{p.biller_name}</td>
                      <td className="py-3 px-4">
                        <PaymentStatusBadge status={p.status} />
                      </td>
                      <td className="py-3 px-4 text-end tabular-num">{formatMoney(p.bill_amount)}</td>
                      <td className="py-3 px-4 text-end tabular-num text-[#667085]">
                        {formatMoney(p.service_fee)}
                      </td>
                      <td className="py-3 px-4 text-end tabular-num font-bold text-[#0A1628]">
                        {formatMoney(p.total_amount)} EGP
                      </td>
                      <td className="py-3 px-4 text-[#667085] tabular-num">
                        {new Date(p.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}

          {tab === 'ledger' &&
            (filteredLedger.length === 0 ? (
              <div className="p-10 text-center text-xs text-[#667085]">{t.customer.noLedger}</div>
            ) : (
              <table className="w-full text-xs text-start">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-3 px-4 font-semibold text-start">Bucket</th>
                    <th className="py-3 px-4 font-semibold text-start">Entry Type</th>
                    <th className="py-3 px-4 font-semibold text-start">{t.common.reference}</th>
                    <th className="py-3 px-4 font-semibold text-end">{t.common.amount}</th>
                    <th className="py-3 px-4 font-semibold text-start">{t.common.date}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {filteredLedger.map((row) => {
                    const isNeg = row.amount.startsWith('-');
                    return (
                      <tr key={row.id} className="hover:bg-[#FAFBFD]">
                        <td className="py-3 px-4">
                          <span
                            className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold ${
                              row.ledger_bucket === 'AVAILABLE'
                                ? 'bg-nile-50 text-nile-800'
                                : 'bg-brass-50 text-brass-600'
                            }`}
                          >
                            {row.ledger_bucket}
                          </span>
                        </td>
                        <td className="py-3 px-4 font-mono font-medium text-[#1D2939]">
                          {row.entry_type}
                        </td>
                        <td className="py-3 px-4 font-mono text-[#475467]">{row.reference_id}</td>
                        <td
                          className={`py-3 px-4 text-end tabular-num font-bold ${
                            isNeg ? 'text-[#B42318]' : 'text-nile-700'
                          }`}
                        >
                          {isNeg ? row.amount : `+${row.amount}`} EGP
                        </td>
                        <td className="py-3 px-4 text-[#667085] tabular-num">
                          {new Date(row.created_at).toLocaleString()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ))}

          {tab === 'disputes' &&
            (disputes.length === 0 ? (
              <div className="p-10 text-center space-y-2 text-xs text-[#667085]">
                <ShieldCheck className="h-6 w-6 mx-auto text-nile-600 opacity-50" />
                <p>
                  {isAr
                    ? 'لا توجد طلبات استرداد مفتوحة. اضغط على أي إيصال مكتمل لفتح نزاع.'
                    : 'No dispute refund requests filed. Click any Completed payment to open a dispute.'}
                </p>
              </div>
            ) : (
              <table className="w-full text-xs">
                <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                  <tr>
                    <th className="py-3 px-4 text-start font-semibold">{t.common.reference}</th>
                    <th className="py-3 px-4 text-start font-semibold">Reason</th>
                    <th className="py-3 px-4 text-end font-semibold">{t.common.amount}</th>
                    <th className="py-3 px-4 text-start font-semibold">{t.common.status}</th>
                    <th className="py-3 px-4 text-start font-semibold">{t.common.date}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EDF1F5]">
                  {disputes.map((d) => (
                    <tr key={d.id} className="hover:bg-[#FAFBFD]">
                      <td className="py-3 px-4 font-mono font-semibold text-[#0A1628]">
                        {d.payment_reference}
                      </td>
                      <td className="py-3 px-4 text-[#344054]">{d.reason}</td>
                      <td className="py-3 px-4 text-end tabular-num font-bold">
                        {formatMoney(d.total_amount)} EGP
                      </td>
                      <td className="py-3 px-4">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                            d.status === 'APPROVED'
                              ? 'bg-nile-50 text-nile-800 border border-nile-200'
                              : 'bg-brass-50 text-[#8A6105] border border-[#F2DBA1]'
                          }`}
                        >
                          {d.status}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-[#667085] tabular-num">
                        {new Date(d.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
        </div>
      </div>

      <ReceiptDrawer
        receipt={receipt}
        onClose={() => setReceipt(null)}
        onDisputeCreated={loadAll}
      />
    </div>
  );
};
