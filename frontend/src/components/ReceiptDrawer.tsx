import React, { useState } from 'react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  Flag,
  KeyRound,
  Loader2,
  Printer,
  ShieldCheck,
  X,
} from 'lucide-react';
import { api, ApiError, PaymentReceipt } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { NileLogoMark, PaymentStatusBadge } from './StatusBadges';
import { formatMoney } from './uiHelpers';

interface ReceiptDrawerProps {
  receipt: PaymentReceipt | null;
  onClose: () => void;
  onReplay?: () => Promise<void>;
  replayNotice?: string | null;
  onDisputeCreated?: () => void;
  canReplay?: boolean;
}

export const ReceiptDrawer: React.FC<ReceiptDrawerProps> = ({
  receipt,
  onClose,
  onReplay,
  replayNotice,
  onDisputeCreated,
  canReplay = false,
}) => {
  const { session } = useAuth();
  const { locale, t } = useI18n();
  const [copied, setCopied] = useState<string | null>(null);
  const [disputeOpen, setDisputeOpen] = useState(false);
  const [disputeReason, setDisputeReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [disputeMsg, setDisputeMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!receipt) return null;

  const copyText = (key: string, val: string) => {
    navigator.clipboard?.writeText(val);
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };

  const handleDispute = async () => {
    if (!session || !disputeReason.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.createRefundRequest(
        session.accessToken,
        receipt.payment_id,
        disputeReason.trim()
      );
      setDisputeMsg(
        locale === 'ar'
          ? `تم فتح طلب الاسترداد (${res.refund_request_id.slice(0, 8)}…) بحالة ${res.status}.`
          : `Dispute ${res.refund_request_id.slice(0, 8)}… submitted (${res.status}). Payment stays Completed.`
      );
      setDisputeOpen(false);
      setDisputeReason('');
      onDisputeCreated?.();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Dispute failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleReplayClick = async () => {
    if (!onReplay) return;
    setBusy(true);
    setError(null);
    try {
      await onReplay();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-obsidian-950/50 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div
        data-testid="payment-receipt-drawer"
        className="relative w-full max-w-md bg-white h-full shadow-2xl border-s border-[#E4E8EE] flex flex-col overflow-hidden"
      >
        <div className="flex items-center justify-between px-5 py-4 bg-obsidian-900 text-white border-b border-white/10">
          <div className="flex items-center gap-2.5">
            <NileLogoMark className="h-7 w-7" />
            <div>
              <h3 className="text-sm font-bold">{t.customer.receiptTitle}</h3>
              <p className="text-[11px] font-mono text-[#98A6BA]">{receipt.reference_number}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-[#B5C1D2] hover:bg-white/10"
            aria-label="Close receipt"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5 bg-[#F7F8FA]">
          {/* Verdict Banner */}
          <div className="nile-card p-5 text-center space-y-3 border-t-4 border-t-nile-600">
            <div className="flex justify-center">
              <PaymentStatusBadge status={receipt.status} />
            </div>
            <div>
              <div className="text-xs text-[#667085]">{t.customer.totalDue}</div>
              <div className="tabular-num text-3xl font-extrabold text-[#0A1628] mt-1">
                {formatMoney(receipt.total_amount)}{' '}
                <span className="text-sm font-semibold text-[#667085]">EGP</span>
              </div>
            </div>
            {receipt.message && (
              <p className="text-xs text-[#475467] rounded-lg bg-[#F8FAFC] border border-[#E4E8EE] p-3">
                {receipt.message}
              </p>
            )}
          </div>

          {replayNotice && (
            <div className="rounded-xl border border-nile-200 bg-nile-50 p-3.5 text-xs font-medium text-nile-900 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-nile-600 shrink-0" />
              <span>{replayNotice}</span>
            </div>
          )}

          {/* Breakdown */}
          <div className="nile-card p-5 space-y-3 text-xs">
            {[
              {
                label: t.common.reference,
                value: receipt.reference_number,
                mono: true,
                copyKey: 'ref',
              },
              { label: t.common.biller, value: receipt.biller_code, mono: true },
              {
                label: locale === 'ar' ? 'مرجع الشركة' : 'Biller Reference',
                value: receipt.biller_reference || '—',
                mono: true,
              },
              {
                label: t.customer.billPrincipal,
                value: `${formatMoney(receipt.bill_amount)} EGP`,
                mono: true,
              },
              {
                label: t.customer.serviceFee,
                value: `+${formatMoney(receipt.service_fee)} EGP`,
                mono: true,
              },
              ...(parseFloat(receipt.agent_commission || '0') > 0
                ? [
                    {
                      label: locale === 'ar' ? 'عمولة الوكيل (40%)' : 'Agent Commission (40%)',
                      value: `+${formatMoney(receipt.agent_commission)} EGP`,
                      mono: true,
                    },
                  ]
                : []),
              ...(receipt.failure_reason
                ? [
                    {
                      label: locale === 'ar' ? 'سبب الرفض' : 'Failure Reason',
                      value: receipt.failure_reason,
                      mono: false,
                    },
                  ]
                : []),
            ].map((row) => (
              <div
                key={row.label}
                className="flex items-center justify-between gap-3 py-1.5 border-b border-[#EDF1F5] last:border-b-0"
              >
                <span className="text-[#667085]">{row.label}</span>
                <div className="flex items-center gap-1.5 min-w-0">
                  <span
                    className={`truncate font-semibold text-[#0A1628] ${
                      row.mono ? 'tabular-num font-mono' : ''
                    }`}
                  >
                    {row.value}
                  </span>
                  {row.copyKey && (
                    <button
                      type="button"
                      onClick={() => copyText(row.copyKey!, row.value)}
                      className="text-[#667085] hover:text-nile-600"
                    >
                      {copied === row.copyKey ? (
                        <Check className="h-3.5 w-3.5 text-nile-600" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                    </button>
                  )}
                </div>
              </div>
            ))}

            {receipt.correlation_id && (
              <div className="pt-2 flex items-center justify-between gap-2 text-[11px] font-mono text-[#667085]">
                <span className="truncate">Trace: {receipt.correlation_id}</span>
                <button
                  type="button"
                  onClick={() => copyText('cid', receipt.correlation_id)}
                  className="hover:text-nile-600 shrink-0"
                >
                  {copied === 'cid' ? (
                    <Check className="h-3 w-3 text-nile-600" />
                  ) : (
                    <Copy className="h-3 w-3" />
                  )}
                </button>
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3 text-xs text-[#B42318] flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {disputeMsg && (
            <div className="rounded-lg border border-nile-200 bg-nile-50 p-3 text-xs text-nile-900 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-nile-600 shrink-0" />
              <span>{disputeMsg}</span>
            </div>
          )}

          {disputeOpen && (
            <div className="nile-card p-4 space-y-3">
              <div className="text-xs font-bold text-[#0A1628]">
                {locale === 'ar'
                  ? 'فتح طلب استرداد بعد الإتمام (US-27)'
                  : 'Post-Completion Dispute Refund (US-27)'}
              </div>
              <textarea
                rows={3}
                value={disputeReason}
                onChange={(e) => setDisputeReason(e.target.value)}
                placeholder={t.customer.disputeReasonPlaceholder}
                className="nile-input text-xs"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy || !disputeReason.trim()}
                  onClick={handleDispute}
                  className="nile-btn-obsidian py-2 px-3 text-xs flex-1"
                >
                  {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  {t.customer.submitDispute}
                </button>
                <button
                  type="button"
                  onClick={() => setDisputeOpen(false)}
                  className="nile-btn-secondary py-2 px-3 text-xs"
                >
                  {locale === 'ar' ? 'إلغاء' : 'Cancel'}
                </button>
              </div>
            </div>
          )}
        </div>

        <div className="p-4 border-t border-[#E4E8EE] bg-white flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => window.print()}
            className="nile-btn-secondary py-2 px-3 text-xs flex-1"
          >
            <Printer className="h-3.5 w-3.5" />
            <span>{locale === 'ar' ? 'طباعة' : 'Print'}</span>
          </button>
          {canReplay && onReplay && (
            <button
              type="button"
              disabled={busy}
              onClick={handleReplayClick}
              className="nile-btn-secondary py-2 px-3 text-xs flex-1"
            >
              <KeyRound className="h-3.5 w-3.5 text-nile-600" />
              <span>{t.customer.payAgainReplay}</span>
            </button>
          )}
          {receipt.status === 'Completed' &&
            (session?.role === 'CUSTOMER' || session?.role === 'ADMIN') && (
              <button
                type="button"
                onClick={() => setDisputeOpen((v) => !v)}
                className="nile-btn-secondary py-2 px-3 text-xs flex-1"
              >
                <Flag className="h-3.5 w-3.5 text-[#B42318]" />
                <span>{t.customer.openDisputeBtn}</span>
              </button>
            )}
        </div>
      </div>
    </div>
  );
};
