import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  CreditCard,
  Droplets,
  Flag,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Wifi,
  X,
  Zap,
} from 'lucide-react';
import {
  api,
  ApiError,
  BillerItem,
  generateIdempotencyKey,
  InquiryResponse,
  LedgerTransaction,
  PaymentListItem,
  PaymentReceipt,
  WalletView,
} from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { KycBadge, PaymentStatusBadge, ProtocolBadge } from '../components/StatusBadges';

function billerIcon(cat: string) {
  switch (cat.toUpperCase()) {
    case 'ELECTRICITY':
      return <Zap className="h-4 w-4 text-brass-600" />;
    case 'WATER':
      return <Droplets className="h-4 w-4 text-[#0284C7]" />;
    case 'MOBILE':
      return <Smartphone className="h-4 w-4 text-nile-600" />;
    case 'INTERNET':
      return <Wifi className="h-4 w-4 text-[#4F46E5]" />;
    default:
      return <CreditCard className="h-4 w-4 text-[#475467]" />;
  }
}

export const CustomerWorkspacePage: React.FC = () => {
  const { session } = useAuth();
  const { t } = useI18n();

  const [wallet, setWallet] = useState<WalletView | null>(null);
  const [billers, setBillers] = useState<BillerItem[]>([]);
  const [payments, setPayments] = useState<PaymentListItem[]>([]);
  const [ledger, setLedger] = useState<LedgerTransaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'payments' | 'ledger'>('payments');

  // Payment Studio state
  const [selectedCode, setSelectedCode] = useState<string>('ELECTROCO');
  const [inputs, setInputs] = useState<Record<string, string>>({ meter_number: '12345678' });
  const [billAmount, setBillAmount] = useState<string>('200.00');
  const [idemKey, setIdemKey] = useState<string>(() => generateIdempotencyKey('PAY'));
  const [quote, setQuote] = useState<InquiryResponse | null>(null);
  const [receipt, setReceipt] = useState<PaymentReceipt | null>(null);
  const [replayNotice, setReplayNotice] = useState<string | null>(null);
  const [studioBusy, setStudioBusy] = useState(false);
  const [studioError, setStudioError] = useState<string | null>(null);

  // Dispute modal/panel
  const [disputeOpen, setDisputeOpen] = useState(false);
  const [disputeReason, setDisputeReason] = useState('');
  const [disputeMsg, setDisputeMsg] = useState<string | null>(null);

  // Top-up modal
  const [topUpOpen, setTopUpOpen] = useState(false);
  const [topUpAmount, setTopUpAmount] = useState('1000.00');
  const [topUpBusy, setTopUpBusy] = useState(false);
  const [topUpError, setTopUpError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    try {
      const [bRes, pRes, wRes, lRes] = await Promise.all([
        api.listBillers(session.accessToken),
        api.listPayments(session.accessToken, 50),
        session.walletId ? api.getWallet(session.accessToken, session.walletId) : Promise.resolve(null),
        session.walletId
          ? api.getWalletTransactions(session.accessToken, session.walletId, 60)
          : Promise.resolve(null),
      ]);
      setBillers(bRes.billers);
      setPayments(pRes.payments);
      if (wRes) setWallet(wRes);
      if (lRes) setLedger(lRes.transactions);
    } catch {
      // surfaced via API trace drawer
    } finally {
      setLoading(false);
    }
  }, [session]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const selectedBiller = billers.find((b) => b.code === selectedCode) ?? billers[0];
  const selectedService = selectedBiller?.services[0];

  const selectBillerDefaults = (code: string, presetInputs?: Record<string, string>, presetAmt?: string) => {
    setSelectedCode(code);
    setQuote(null);
    setReceipt(null);
    setReplayNotice(null);
    setStudioError(null);
    setDisputeOpen(false);
    setDisputeMsg(null);
    setIdemKey(generateIdempotencyKey('PAY'));
    if (presetInputs) {
      setInputs(presetInputs);
    } else if (code === 'ELECTROCO') {
      setInputs({ meter_number: '12345678' });
    } else if (code === 'AQUACO') {
      setInputs({ account_number: 'AQ-2026-001' });
    } else if (code === 'TOPUPNET') {
      setInputs({ phone_number: '+201012345678' });
    } else if (code === 'NETCO') {
      setInputs({ subscriber_id: 'NET-CAIRO-99' });
    } else {
      setInputs({});
    }
    if (presetAmt) setBillAmount(presetAmt);
  };

  const handleInquire = async () => {
    if (!session || !selectedBiller) return;
    setStudioError(null);
    setReplayNotice(null);
    setReceipt(null);
    setStudioBusy(true);
    try {
      const res = await api.inquireBill(session.accessToken, {
        biller_code: selectedBiller.code,
        service_code: selectedService?.service_code,
        customer_inputs: inputs,
        quote_amount: billAmount.trim() || undefined,
      });
      setQuote(res);
      setBillAmount(res.bill_amount);
    } catch (err) {
      setStudioError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Inquiry failed.');
    } finally {
      setStudioBusy(false);
    }
  };

  const handlePay = async (isReplay = false) => {
    if (!session || !selectedBiller) return;
    setStudioError(null);
    setReplayNotice(null);
    setStudioBusy(true);
    try {
      const { data } = await api.payBill(
        session.accessToken,
        {
          biller_code: selectedBiller.code,
          service_code: selectedService?.service_code,
          bill_amount: quote?.bill_amount || billAmount,
          customer_inputs: inputs,
        },
        idemKey
      );
      setReceipt(data);
      if (isReplay) {
        setReplayNotice(t.customer.replaySuccess);
      }
      await loadWorkspace();
    } catch (err) {
      setStudioError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Payment failed.');
    } finally {
      setStudioBusy(false);
    }
  };

  const handleTopUp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session?.walletId) return;
    setTopUpBusy(true);
    setTopUpError(null);
    try {
      await api.topUpWallet(
        session.accessToken,
        session.walletId,
        topUpAmount,
        'SIMULATED_CARD',
        generateIdempotencyKey('TOPUP')
      );
      setTopUpOpen(false);
      await loadWorkspace();
    } catch (err) {
      setTopUpError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Top-up failed.');
    } finally {
      setTopUpBusy(false);
    }
  };

  const handleDisputeSubmit = async () => {
    if (!session || !receipt || !disputeReason.trim()) return;
    setStudioBusy(true);
    setStudioError(null);
    try {
      const res = await api.createRefundRequest(
        session.accessToken,
        receipt.payment_id,
        disputeReason.trim()
      );
      setDisputeMsg(`Dispute ${res.refund_request_id.slice(0, 8)}… queued (${res.status}).`);
      setDisputeOpen(false);
      setDisputeReason('');
    } catch (err) {
      setStudioError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Dispute failed.');
    } finally {
      setStudioBusy(false);
    }
  };

  const dailyCap = session?.verificationLevel === 'VERIFIED' ? '30,000.00' : '5,000.00';

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {t.customer.pageTitle}
          </h1>
          <p className="text-sm text-[#556275] mt-0.5">{t.customer.pageSub}</p>
        </div>
        <div className="flex items-center gap-2.5">
          <button onClick={loadWorkspace} className="nile-btn-secondary py-2 px-3.5 text-xs">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.customer.refreshBtn}</span>
          </button>
          <button
            onClick={() => setTopUpOpen(true)}
            data-testid="open-topup-btn"
            className="nile-btn-primary py-2 px-4 text-xs"
          >
            <Plus className="h-4 w-4" />
            <span>{t.customer.topUpBtn}</span>
          </button>
        </div>
      </div>

      {/* Verdict KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="nile-card p-5 border-s-4 border-s-nile-600">
          <div className="text-xs font-semibold text-[#556275]">{t.customer.availableBalance}</div>
          <div className="mt-2 flex items-baseline gap-2">
            <span
              data-testid="wallet-available-balance"
              className="tabular-num text-3xl font-extrabold text-[#0A1628]"
            >
              {wallet?.available_balance ?? '0.00'}
            </span>
            <span className="text-xs font-bold text-[#667085]">{t.common.egp}</span>
          </div>
          <div className="text-[11px] font-mono text-[#667085] mt-2 truncate">
            Wallet: {wallet?.wallet_id?.slice(0, 14) ?? '—'}…
          </div>
        </div>

        <div className="nile-card p-5 border-s-4 border-s-brass-500">
          <div className="text-xs font-semibold text-[#556275]">{t.customer.heldBalance}</div>
          <div className="mt-2 flex items-baseline gap-2">
            <span
              data-testid="wallet-held-balance"
              className="tabular-num text-3xl font-extrabold text-[#9A6E09]"
            >
              {wallet?.held_balance ?? '0.00'}
            </span>
            <span className="text-xs font-bold text-[#667085]">{t.common.egp}</span>
          </div>
          <div className="text-[11px] text-[#556275] mt-2">
            Active holds awaiting biller confirmation / settlement
          </div>
        </div>

        <div className="nile-card p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#556275]">{t.customer.kycTier}</span>
            <KycBadge level={session?.verificationLevel ?? 'BASIC'} />
          </div>
          <div className="mt-3">
            <div className="text-xs text-[#667085]">{t.customer.dailyQuota}</div>
            <div className="tabular-num text-xl font-bold text-[#0A1628] mt-0.5">
              {dailyCap} <span className="text-xs font-medium text-[#667085]">EGP / day</span>
            </div>
          </div>
        </div>
      </div>

      {/* Main 3-Step Utility Bill Payment Studio */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 nile-card p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-4 border-b border-[#EDF1F5]">
            <div>
              <h2 className="text-base font-bold text-[#0A1628]">{t.customer.payStudioTitle}</h2>
              <p className="text-xs text-[#667085] mt-0.5">{t.customer.payStudioSub}</p>
            </div>
          </div>

          {/* Live Hard Case Demo Presets */}
          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-nile-700">
              <Sparkles className="h-3.5 w-3.5" />
              <span>{t.customer.hardCasePresets}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  selectBillerDefaults('ELECTROCO', { meter_number: '12345678' }, '200.00')
                }
                className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] hover:bg-nile-50 hover:border-nile-200 px-2.5 py-1.5 text-[11px] font-semibold text-[#1D2939] transition-colors"
              >
                {t.customer.presetElectroSuccess}
              </button>
              <button
                type="button"
                onClick={() =>
                  selectBillerDefaults('AQUACO', { account_number: 'AQ-OVERPAY-01' }, '9999.00')
                }
                className="rounded-md border border-[#F2DBA1] bg-[#FDF8EA] hover:bg-[#FAF0D1] px-2.5 py-1.5 text-[11px] font-semibold text-[#8A6105] transition-colors"
              >
                {t.customer.presetAquaOverpay}
              </button>
              <button
                type="button"
                onClick={() =>
                  selectBillerDefaults('TOPUPNET', { phone_number: '+201012345678' }, '100.00')
                }
                className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] hover:bg-nile-50 px-2.5 py-1.5 text-[11px] font-semibold text-[#1D2939] transition-colors"
              >
                {t.customer.presetTopupAsync}
              </button>
              <button
                type="button"
                onClick={() =>
                  selectBillerDefaults('NETCO', { subscriber_id: 'NET-CAIRO-99' }, '250.00')
                }
                className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] hover:bg-nile-50 px-2.5 py-1.5 text-[11px] font-semibold text-[#1D2939] transition-colors"
              >
                {t.customer.presetNetcoBatch}
              </button>
            </div>
          </div>

          {/* Biller Selector Grid */}
          <div className="space-y-2">
            <label className="text-xs font-semibold text-[#344054]">
              {t.customer.selectBiller}
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              {billers.map((b) => {
                const active = selectedBiller?.code === b.code;
                return (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() => selectBillerDefaults(b.code)}
                    className={`rounded-xl border p-3 text-start transition-all space-y-2 ${
                      active
                        ? 'border-nile-600 bg-nile-50/70 ring-1 ring-nile-600/30'
                        : 'border-[#E4E8EE] bg-white hover:border-[#BCC7D6]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      {billerIcon(b.category)}
                      <span className="font-mono text-[10px] font-bold text-[#667085]">
                        {b.active_api_version.toUpperCase()}
                      </span>
                    </div>
                    <div className="text-xs font-bold text-[#0A1628] truncate">{b.code}</div>
                    <div className="text-[10px] text-[#667085] truncate">{b.protocol_type}</div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Dynamic Inputs from Biller Catalog */}
          {selectedService && (
            <div className="grid sm:grid-cols-2 gap-4">
              {Object.entries(selectedService.required_input_fields).map(([fieldKey, meta]) => (
                <div key={fieldKey}>
                  <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                    {meta.label || fieldKey}
                  </label>
                  <input
                    type="text"
                    value={inputs[fieldKey] ?? ''}
                    onChange={(e) => {
                      setInputs((prev) => ({ ...prev, [fieldKey]: e.target.value }));
                      setQuote(null);
                    }}
                    className="nile-input tabular-num"
                    dir="ltr"
                  />
                </div>
              ))}

              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {t.customer.billAmountLabel}
                </label>
                <input
                  type="text"
                  value={billAmount}
                  onChange={(e) => {
                    setBillAmount(e.target.value);
                    setQuote(null);
                  }}
                  className="nile-input tabular-num"
                  dir="ltr"
                />
              </div>
            </div>
          )}

          {/* Idempotency-Key Control */}
          <div className="rounded-lg border border-[#E4E8EE] bg-[#F8FAFC] p-3 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#475467]">
                <KeyRound className="h-3.5 w-3.5 text-nile-600" />
                <span>{t.customer.idempotencyLabel}</span>
              </div>
              <div className="font-mono text-xs text-[#0A1628] truncate mt-0.5">{idemKey}</div>
            </div>
            <button
              type="button"
              onClick={() => setIdemKey(generateIdempotencyKey('PAY'))}
              className="shrink-0 nile-btn-secondary py-1.5 px-2.5 text-[11px]"
            >
              <RotateCcw className="h-3 w-3" />
              New Key
            </button>
          </div>

          {studioError && (
            <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3.5 text-xs text-[#B42318] flex items-start gap-2.5">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{studioError}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              disabled={studioBusy || !selectedBiller}
              onClick={handleInquire}
              data-testid="inquire-bill-btn"
              className="nile-btn-secondary"
            >
              {studioBusy && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.customer.inquireBtn}</span>
            </button>

            <button
              type="button"
              disabled={studioBusy || !selectedBiller}
              onClick={() => handlePay(false)}
              data-testid="confirm-pay-btn"
              className="nile-btn-primary"
            >
              {studioBusy && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.customer.payNowBtn}</span>
            </button>
          </div>
        </div>

        {/* Right Column: Live Authoritative Fee Quote OR Settlement Receipt */}
        <div className="lg:col-span-5 space-y-4">
          {quote && (
            <div className="nile-card p-6 space-y-4 border-t-4 border-t-obsidian-900">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-[#0A1628]">{t.customer.quoteCardTitle}</h3>
                {selectedBiller && (
                  <ProtocolBadge
                    protocol={selectedBiller.protocol_type}
                    version={selectedBiller.active_api_version}
                  />
                )}
              </div>

              <div className="space-y-2.5 text-xs">
                <div className="flex justify-between py-1.5 border-b border-[#F1F4F8]">
                  <span className="text-[#667085]">{t.customer.subscriberLabel}</span>
                  <span className="font-semibold text-[#0A1628]">{quote.customer_name}</span>
                </div>
                <div className="flex justify-between py-1.5 border-b border-[#F1F4F8]">
                  <span className="text-[#667085]">{t.customer.billPrincipal}</span>
                  <span className="tabular-num font-semibold text-[#0A1628]">
                    {quote.bill_amount} EGP
                  </span>
                </div>
                <div className="flex justify-between py-1.5 border-b border-[#F1F4F8]">
                  <span className="text-[#667085]">{t.customer.serviceFee}</span>
                  <span className="tabular-num font-semibold text-nile-700">
                    +{quote.service_fee} EGP
                  </span>
                </div>
                <div className="flex justify-between pt-2 text-sm">
                  <span className="font-bold text-[#0A1628]">{t.customer.totalDue}</span>
                  <span className="tabular-num font-extrabold text-[#0A1628]">
                    {quote.total_amount} EGP
                  </span>
                </div>
              </div>
            </div>
          )}

          {receipt ? (
            <div
              data-testid="payment-receipt-card"
              className="nile-card p-6 space-y-4 border-t-4 border-t-nile-600"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold text-[#556275]">
                    {t.customer.receiptTitle}
                  </div>
                  <div className="tabular-num text-base font-extrabold text-[#0A1628] mt-0.5">
                    {receipt.reference_number}
                  </div>
                </div>
                <PaymentStatusBadge status={receipt.status} />
              </div>

              <p className="text-xs text-[#475467] rounded-lg bg-[#F8FAFC] border border-[#E4E8EE] p-3">
                {receipt.message}
              </p>

              {replayNotice && (
                <div className="rounded-lg border border-nile-200 bg-nile-50 p-3 text-xs font-medium text-nile-900 flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-nile-600 shrink-0" />
                  <span>{replayNotice}</span>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 text-xs pt-1">
                <div className="rounded-lg border border-[#EDF1F5] p-2.5">
                  <div className="text-[11px] text-[#667085]">{t.customer.totalDue}</div>
                  <div className="tabular-num font-bold text-[#0A1628] mt-0.5">
                    {receipt.total_amount} EGP
                  </div>
                </div>
                <div className="rounded-lg border border-[#EDF1F5] p-2.5">
                  <div className="text-[11px] text-[#667085]">Biller Ref</div>
                  <div className="font-mono font-semibold text-[#0A1628] mt-0.5 truncate">
                    {receipt.biller_reference || '—'}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 pt-2 border-t border-[#EDF1F5]">
                <button
                  type="button"
                  disabled={studioBusy}
                  onClick={() => handlePay(true)}
                  className="nile-btn-secondary py-2 px-3 text-xs flex-1"
                >
                  <KeyRound className="h-3.5 w-3.5 text-nile-600" />
                  <span>{t.customer.payAgainReplay}</span>
                </button>

                {receipt.status === 'Completed' && (
                  <button
                    type="button"
                    onClick={() => setDisputeOpen((v) => !v)}
                    className="nile-btn-secondary py-2 px-3 text-xs"
                  >
                    <Flag className="h-3.5 w-3.5 text-[#B42318]" />
                    <span>{t.customer.openDisputeBtn}</span>
                  </button>
                )}
              </div>

              {disputeOpen && (
                <div className="rounded-lg border border-[#E4E8EE] bg-[#F8FAFC] p-3.5 space-y-2.5">
                  <textarea
                    rows={2}
                    value={disputeReason}
                    onChange={(e) => setDisputeReason(e.target.value)}
                    placeholder={t.customer.disputeReasonPlaceholder}
                    className="nile-input text-xs"
                  />
                  <button
                    type="button"
                    disabled={studioBusy || !disputeReason.trim()}
                    onClick={handleDisputeSubmit}
                    className="nile-btn-obsidian py-2 px-3 text-xs w-full"
                  >
                    {t.customer.submitDispute}
                  </button>
                </div>
              )}

              {disputeMsg && (
                <div className="text-xs font-semibold text-nile-700 flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4" />
                  <span>{disputeMsg}</span>
                </div>
              )}
            </div>
          ) : (
            !quote && (
              <div className="nile-card p-6 bg-obsidian-900 text-white space-y-3">
                <div className="text-xs font-mono uppercase tracking-wider text-[#E8BD4B]">
                  Zero-Tamper Fee Engine
                </div>
                <p className="text-xs text-[#C7D2E2] leading-relaxed">
                  Service fees are always recomputed server-side using PayLink&apos;s Strategy &amp;
                  Decorator pipeline (Utility 2.50 EGP · Mobile 1.5% min 1.00 EGP · Internet
                  Tiered 2.00/4.00 EGP). Client-side fee manipulation is cryptographically ignored.
                </p>
              </div>
            )
          )}
        </div>
      </div>

      {/* Bottom Tabbed Tables: Recent Payments & Append-Only Ledger */}
      <div className="nile-card overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-[#E4E8EE] bg-[#FAFBFD]">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setActiveTab('payments')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-bold transition-colors ${
                activeTab === 'payments'
                  ? 'bg-obsidian-900 text-white'
                  : 'text-[#556275] hover:bg-[#EEF2F6]'
              }`}
            >
              {t.customer.tabPayments} ({payments.length})
            </button>
            <button
              onClick={() => setActiveTab('ledger')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-bold transition-colors ${
                activeTab === 'ledger'
                  ? 'bg-obsidian-900 text-white'
                  : 'text-[#556275] hover:bg-[#EEF2F6]'
              }`}
            >
              {t.customer.tabLedger} ({ledger.length})
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          {activeTab === 'payments' ? (
            payments.length === 0 ? (
              <div className="p-8 text-center text-xs text-[#667085]">{t.customer.noPayments}</div>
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
                  {payments.map((p) => (
                    <tr
                      key={p.payment_id}
                      onClick={() => {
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
                          message: `Loaded receipt ${p.reference_number} (${p.status}).`,
                          wallet_available_balance: wallet?.available_balance ?? '0.00',
                          wallet_held_balance: wallet?.held_balance ?? '0.00',
                          correlation_id: p.correlation_id,
                          elapsed_ms: 0,
                        });
                        setDisputeOpen(false);
                        setDisputeMsg(null);
                        window.scrollTo({ top: 0, behavior: 'smooth' });
                      }}
                      className="cursor-pointer hover:bg-nile-50/40 transition-colors"
                    >
                      <td className="py-3 px-4 font-mono font-semibold text-nile-700 underline decoration-dotted">
                        {p.reference_number}
                      </td>
                      <td className="py-3 px-4 text-[#344054] font-medium">{p.biller_name}</td>
                      <td className="py-3 px-4">
                        <PaymentStatusBadge status={p.status} />
                      </td>
                      <td className="py-3 px-4 text-end tabular-num text-[#344054]">
                        {p.bill_amount}
                      </td>
                      <td className="py-3 px-4 text-end tabular-num text-[#667085]">
                        {p.service_fee}
                      </td>
                      <td className="py-3 px-4 text-end tabular-num font-bold text-[#0A1628]">
                        {p.total_amount} EGP
                      </td>
                      <td className="py-3 px-4 text-[#667085] tabular-num">
                        {new Date(p.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          ) : ledger.length === 0 ? (
            <div className="p-8 text-center text-xs text-[#667085]">{t.customer.noLedger}</div>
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
                {ledger.map((row) => {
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
          )}
        </div>
      </div>

      {/* Top-Up Modal */}
      {topUpOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="fixed inset-0 bg-obsidian-950/50 backdrop-blur-[1px]"
            onClick={() => setTopUpOpen(false)}
          />
          <div className="relative w-full max-w-md nile-card p-6 space-y-5 shadow-2xl">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-[#0A1628]">{t.customer.topUpModalTitle}</h3>
                <p className="text-xs text-[#667085] mt-1">{t.customer.topUpModalSub}</p>
              </div>
              <button
                onClick={() => setTopUpOpen(false)}
                className="p-1 text-[#667085] hover:text-[#0A1628]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {topUpError && (
              <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3 text-xs text-[#B42318]">
                {topUpError}
              </div>
            )}

            <form onSubmit={handleTopUp} className="space-y-4">
              <div className="flex flex-wrap gap-2">
                {['250.00', '500.00', '1000.00', '2500.00'].map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setTopUpAmount(preset)}
                    className={`rounded-lg border px-3 py-1.5 text-xs tabular-num font-bold ${
                      topUpAmount === preset
                        ? 'border-nile-600 bg-nile-50 text-nile-800'
                        : 'border-[#DCE2EB] bg-white text-[#344054]'
                    }`}
                  >
                    +{preset}
                  </button>
                ))}
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {t.customer.topUpAmount}
                </label>
                <input
                  type="text"
                  required
                  value={topUpAmount}
                  onChange={(e) => setTopUpAmount(e.target.value)}
                  className="nile-input tabular-num"
                  dir="ltr"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setTopUpOpen(false)}
                  className="nile-btn-secondary py-2 text-xs"
                >
                  {t.common.cancel}
                </button>
                <button
                  type="submit"
                  disabled={topUpBusy}
                  data-testid="confirm-topup-btn"
                  className="nile-btn-primary py-2 text-xs"
                >
                  {topUpBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  <span>{t.customer.confirmTopUp}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
