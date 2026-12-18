import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  BookmarkPlus,
  CheckCircle2,
  Clock,
  CreditCard,
  Flag,
  KeyRound,
  Loader2,
  Plus,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Trash2,
  Wallet,
} from 'lucide-react';
import {
  api,
  ApiError,
  BillerItem,
  generateIdempotencyKey,
  InquiryResponse,
  PaymentReceipt,
  WalletView,
} from '../api/client';
import { RouteKey } from '../components/AppShell';
import { AddCardModal, CardBrandPill } from '../components/CardComponents';
import { ReceiptDrawer } from '../components/ReceiptDrawer';
import { PaymentStatusBadge, ProtocolBadge } from '../components/StatusBadges';
import {
  billerDefaultInput,
  billerFeeHint,
  billerIcon,
  computeTotalBalancePiasters,
  debitCardBalance,
  estimateServiceFeePiasters,
  formatFieldLabel,
  formatMoney,
  fromPiasters,
  getSavedCards,
  getSavedMeters,
  SavedCard,
  saveMeters,
  SavedMeter,
  subscribeSavedCards,
  sumCardsBalancePiasters,
  toPiasters,
} from '../components/uiHelpers';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

interface PayBillsPageProps {
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
  initialBiller?: string;
  initialPreset?: string;
  initialMeterId?: string;
}

export const PayBillsPage: React.FC<PayBillsPageProps> = ({
  onNavigate,
  initialBiller,
  initialPreset,
  initialMeterId,
}) => {
  const { session, profile } = useAuth();
  const { locale, t } = useI18n();
  const isAr = locale === 'ar';

  const [wallet, setWallet] = useState<WalletView | null>(null);
  const [billers, setBillers] = useState<BillerItem[]>([]);
  const [savedMeters, setSavedMeters] = useState<SavedMeter[]>([]);
  const [savedCards, setSavedCards] = useState<SavedCard[]>([]);
  const [fundingSource, setFundingSource] = useState<'WALLET' | 'CARD'>('WALLET');
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  const [cardFundMode, setCardFundMode] = useState<'shortfall' | 'full'>('full');
  const [addCardOpen, setAddCardOpen] = useState(false);
  const [fundingNote, setFundingNote] = useState<string | null>(null);
  const [statusLabel, setStatusLabel] = useState<string | null>(null);
  const autoSelectedSourceRef = useRef(false);
  const [saveLabel, setSaveLabel] = useState('');
  const [showSaveMeter, setShowSaveMeter] = useState(false);

  const [selectedCode, setSelectedCode] = useState<string>('ELECTROCO');
  const [inputs, setInputs] = useState<Record<string, string>>({ meter_number: '123456789' });
  const [billAmount, setBillAmount] = useState<string>('350.00');
  const [idemKey, setIdemKey] = useState<string>(() => generateIdempotencyKey('PAY'));
  const [quote, setQuote] = useState<InquiryResponse | null>(null);
  const [receipt, setReceipt] = useState<PaymentReceipt | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [replayNotice, setReplayNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  const syncCards = useCallback(() => {
    if (!session) return;
    const stored = getSavedCards(session.userId);
    setSavedCards(stored);
    if (stored.length === 0) setFundingSource('WALLET');
    setSelectedCardId((prev) => {
      if (prev && stored.some((c) => c.id === prev)) return prev;
      return stored.find((c) => c.isDefault)?.id ?? stored[0]?.id ?? null;
    });
  }, [session]);

  const loadBase = useCallback(async () => {
    if (!session) return;
    setSavedMeters(getSavedMeters(session.userId));
    syncCards();
    const [bRes, wRes] = await Promise.all([
      api.listBillers(session.accessToken),
      session.walletId ? api.getWallet(session.accessToken, session.walletId) : Promise.resolve(null),
    ]);
    setBillers(bRes.billers);
    if (wRes) {
      setWallet(wRes);
      if (!autoSelectedSourceRef.current) {
        autoSelectedSourceRef.current = true;
        const stored = getSavedCards(session.userId);
        if (toPiasters(wRes.available_balance) === 0 && stored.length > 0) {
          setFundingSource('CARD');
        }
      }
    }
  }, [session, syncCards]);

  useEffect(() => {
    loadBase();
    return subscribeSavedCards(syncCards);
  }, [loadBase, syncCards]);

  const selectBiller = useCallback(
    (code: string, presetInputs?: Record<string, string>, presetAmt?: string) => {
      setSelectedCode(code);
      setQuote(null);
      setReceipt(null);
      setReplayNotice(null);
      setFundingNote(null);
      setError(null);
      setIdemKey(generateIdempotencyKey('PAY'));
      if (presetInputs) {
        setInputs(presetInputs);
      } else {
        const def = billerDefaultInput(code);
        setInputs(def.inputs);
        if (!presetAmt) setBillAmount(def.amount);
      }
      if (presetAmt) setBillAmount(presetAmt);
    },
    []
  );

  // Apply URL query intents (?biller=, ?preset=, ?meter=)
  useEffect(() => {
    if (!session) return;
    if (initialPreset === 'hc2') {
      selectBiller('ELECTROCO', { meter_number: '999999999' }, '150.00');
      return;
    }
    if (initialPreset === 'hc3') {
      selectBiller('AQUACO', { account_number: 'WATER-001' }, '500.00');
      return;
    }
    if (initialPreset === 'hc6') {
      selectBiller('TOPUPNET', { phone_number: '+201012345678' }, '100.00');
      return;
    }
    if (initialPreset === 'netco') {
      selectBiller('NETCO', { subscriber_id: 'NET-CAIRO-99' }, '250.00');
      return;
    }
    if (initialMeterId) {
      const m = getSavedMeters(session.userId).find((x) => x.id === initialMeterId);
      if (m) {
        selectBiller(m.billerCode, m.inputs);
        return;
      }
    }
    if (initialBiller) {
      selectBiller(initialBiller.toUpperCase());
    }
  }, [initialBiller, initialPreset, initialMeterId, session, selectBiller]);

  const startTimer = () => {
    setElapsedSec(0);
    if (timerRef.current) window.clearInterval(timerRef.current);
    timerRef.current = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
  };
  const stopTimer = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };
  useEffect(() => stopTimer, []);

  const selectedBiller = billers.find((b) => b.code === selectedCode) ?? billers[0];
  const selectedService = selectedBiller?.services[0];
  const currentStep = receipt ? 3 : quote ? 2 : 1;
  const canPayRole = session?.role === 'CUSTOMER' || session?.role === 'AGENT';

  // Exact integer-piaster math for live funding source preview (no float drift)
  const billPiasters = toPiasters(billAmount);
  const quoteMatchesAmount = Boolean(quote && billAmount.trim() === quote.bill_amount);
  const feePiasters = quoteMatchesAmount && quote
    ? toPiasters(quote.service_fee)
    : selectedBiller
      ? estimateServiceFeePiasters(selectedBiller.category, billPiasters)
      : 0;
  const totalPiasters = billPiasters + feePiasters;
  const walletPiasters = toPiasters(wallet?.available_balance);
  const shortfallPiasters = Math.max(0, totalPiasters - walletPiasters);
  const selectedCard = savedCards.find((c) => c.id === selectedCardId) ?? null;
  const effectiveCardChargePiasters =
    fundingSource === 'CARD' && selectedCard
      ? cardFundMode === 'shortfall' && walletPiasters > 0 && shortfallPiasters > 0
        ? shortfallPiasters
        : totalPiasters
      : 0;
  const walletUsedWithCardPiasters =
    fundingSource === 'CARD' && selectedCard
      ? Math.max(0, totalPiasters - effectiveCardChargePiasters)
      : totalPiasters;

  const handleInquire = async () => {
    if (!session || !selectedBiller) return;
    setError(null);
    setReplayNotice(null);
    setReceipt(null);
    setBusy(true);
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
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Inquiry failed.');
    } finally {
      setBusy(false);
    }
  };

  const handlePay = async (mode: 'normal' | 'replay' | 'mismatch' = 'normal') => {
    if (!session || !selectedBiller) return;
    setError(null);
    setReplayNotice(null);
    setFundingNote(null);
    setStatusLabel(null);
    setBusy(true);
    startTimer();
    const amtToSend =
      mode === 'mismatch'
        ? ((parseFloat(billAmount) || 100) + 1).toFixed(2)
        : billAmount.trim();
    let toppedUpAmountStr: string | null = null;
    let toppedUpCardLabel: string | null = null;
    try {
      // Optional saved-card auto top-up into the wallet ledger before atomic bill settlement.
      // Skipped on replay/mismatch so HC #1 idempotency tests never trigger extra charges.
      if (
        mode === 'normal' &&
        fundingSource === 'CARD' &&
        selectedCard &&
        session.walletId &&
        effectiveCardChargePiasters > 0
      ) {
        // Pre-validate account status, bill amount & required inputs before charging the saved card
        if (profile?.status === 'BLOCKED') {
          setError(
            isAr
              ? 'لم يتم خصم أي مبلغ من بطاقتك: حسابك موقوف حالياً. تواصل مع الدعم لإعادة التفعيل.'
              : 'Card not charged: your account is currently BLOCKED. Contact support to reactivate.'
          );
          return;
        }
        if (profile?.blocked_until && new Date(profile.blocked_until) > new Date()) {
          setError(
            isAr
              ? `لم يتم خصم أي مبلغ من بطاقتك: الحساب مقيد مؤقتاً بسبب حماية السرعة حتى ${new Date(profile.blocked_until).toLocaleTimeString()}.`
              : `Card not charged: temporary velocity freeze active until ${new Date(profile.blocked_until).toLocaleTimeString()}.`
          );
          return;
        }
        const minP = selectedService ? toPiasters(selectedService.min_amount) : 500;
        const maxP = selectedService ? toPiasters(selectedService.max_amount) : 1000000;
        if (billPiasters < minP || billPiasters > maxP) {
          setError(
            isAr
              ? `لم يتم خصم أي مبلغ من بطاقتك: قيمة الفاتورة يجب أن تكون بين ${selectedService?.min_amount ?? '5.00'} و ${selectedService?.max_amount ?? '10000.00'} ج.م.`
              : `Card not charged: bill amount must be between ${selectedService?.min_amount ?? '5.00'} and ${selectedService?.max_amount ?? '10000.00'} EGP.`
          );
          return;
        }
        if (selectedService) {
          for (const [k, meta] of Object.entries(selectedService.required_input_fields)) {
            const val = (inputs[k] ?? '').trim();
            if (!val || (meta.regex && !new RegExp(meta.regex).test(val))) {
              setError(
                isAr
                  ? `لم يتم خصم أي مبلغ من بطاقتك: يرجى التأكد من صحة حقل ${meta.label || formatFieldLabel(k)}.`
                  : `Card not charged: please enter a valid ${meta.label || formatFieldLabel(k)} first.`
              );
              return;
            }
          }
        }
        const chargeStr = fromPiasters(effectiveCardChargePiasters);
        if (selectedCard.balancePiasters < effectiveCardChargePiasters) {
          setError(
            isAr
              ? `رصيد البطاقة •••• ${selectedCard.last4} (${formatMoney(fromPiasters(selectedCard.balancePiasters))} ج.م) غير كافٍ لسداد ${chargeStr} ج.م. اختر بطاقة أخرى أو قم بتزويد رصيدها.`
              : `Insufficient balance on card •••• ${selectedCard.last4} (${formatMoney(fromPiasters(selectedCard.balancePiasters))} EGP) to pay ${chargeStr} EGP.`
          );
          return;
        }
        const cardLabel = `${selectedCard.brand} •••• ${selectedCard.last4}`;
        const topUpKey = `${idemKey}-TOPUP-${effectiveCardChargePiasters}`;
        setStatusLabel(
          isAr
            ? `خصم ${chargeStr} ج.م من بطاقة ${cardLabel}...`
            : `Debiting ${chargeStr} EGP from ${cardLabel}...`
        );
        const { status: topUpStatus } = await api.topUpWallet(
          session.accessToken,
          session.walletId,
          chargeStr,
          'SIMULATED_CARD',
          topUpKey
        );
        if (topUpStatus === 201) {
          debitCardBalance(session.userId, selectedCard.id, effectiveCardChargePiasters, topUpKey);
          syncCards();
        }
        toppedUpAmountStr = chargeStr;
        toppedUpCardLabel = cardLabel;
        setStatusLabel(
          isAr
            ? `تسوية الفاتورة لدى ${selectedBiller.code}...`
            : `Settling bill with ${selectedBiller.code}...`
        );
      }

      const { data } = await api.payBill(
        session.accessToken,
        {
          biller_code: selectedBiller.code,
          service_code: selectedService?.service_code,
          bill_amount: amtToSend,
          customer_inputs: inputs,
        },
        idemKey
      );
      setReceipt(data);
      if (toppedUpAmountStr && toppedUpCardLabel) {
        if (data.status === 'Refunded' || data.status === 'Failed') {
          setFundingNote(
            isAr
              ? `تم خصم ${toppedUpAmountStr} ج.م من بطاقتك (${toppedUpCardLabel})، وبسبب رفض المفوتر تم استرداد المبلغ تلقائياً إلى رصيد محفظة PayLink (الرصيد الكلي محفوظ بالكامل).`
              : `Debited ${toppedUpAmountStr} EGP from ${toppedUpCardLabel}; on biller refusal the funds were automatically refunded to your PayLink Wallet (Total Balance preserved).`
          );
        } else {
          setFundingNote(
            isAr
              ? `تم خصم ${toppedUpAmountStr} ج.م مباشرة من بطاقتك (${toppedUpCardLabel}) وتحديث رصيد البطاقة والرصيد الكلي بنجاح.`
              : `Debited ${toppedUpAmountStr} EGP directly from your saved card (${toppedUpCardLabel}) — card balance and Total Balance updated.`
          );
        }
      }
      if (mode === 'replay') {
        setReplayNotice(t.customer.replaySuccess);
      }
      await loadBase();
    } catch (err) {
      if (toppedUpAmountStr) {
        // Wallet already received the card top-up — switch source to WALLET so user isn't charged twice.
        setFundingSource('WALLET');
        await loadBase();
      }
      if (err instanceof ApiError) {
        if (err.status === 409 && mode === 'mismatch') {
          setReplayNotice(
            isAr
              ? `نجح اختبار الحماية! رفض السيرفر إعادة استخدام نفس مفتاح Idempotency بمبلغ مختلف (HTTP 409: ${err.code}).`
              : `Idempotency guard verified! Server rejected reused key with altered amount (HTTP 409: ${err.code}).`
          );
        } else if (toppedUpAmountStr) {
          setError(
            isAr
              ? `تم خصم ${toppedUpAmountStr} ج.م من البطاقة وحُفظ المبلغ بأمان في رصيد محفظتك لأن تسوية الفاتورة لم تكتمل (الرصيد الكلي محفوظ ولن يُخصم مرتين). رد السيرفر — ${err.code}: ${err.message}`
              : `Charged ${toppedUpAmountStr} EGP from card into your PayLink Wallet because settlement did not finish (Total Balance preserved; switched to Wallet to prevent double charge). Bill response — ${err.code}: ${err.message}`
          );
        } else {
          setError(`${err.code}: ${err.message}`);
        }
      } else {
        setError('Payment failed.');
      }
    } finally {
      setStatusLabel(null);
      stopTimer();
      setBusy(false);
    }
  };

  const handleSaveFavoriteMeter = () => {
    if (!session || !selectedBiller || !saveLabel.trim()) return;
    const item: SavedMeter = {
      id: `m-${Date.now()}`,
      label: saveLabel.trim(),
      billerCode: selectedBiller.code,
      inputs: { ...inputs },
    };
    const next = [item, ...savedMeters];
    saveMeters(session.userId, next);
    setSavedMeters(next);
    setSaveLabel('');
    setShowSaveMeter(false);
  };

  const handleRemoveMeter = (id: string) => {
    if (!session) return;
    const next = savedMeters.filter((m) => m.id !== id);
    saveMeters(session.userId, next);
    setSavedMeters(next);
  };

  return (
    <div className="space-y-6">
      {/* Header with Live Balance Pill */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {isAr ? 'دفع فواتير المرافق' : 'Pay Utility Bills'}
          </h1>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'استعلام فوري عن الفاتورة، حساب الرسوم من الخادم بدقة Decimal، ودفع محمي بمفتاح منع التكرار.'
              : 'Live bill inquiry, server-authoritative Decimal fee calculation, and atomic idempotent settlement.'}
          </p>
        </div>
        <div className="flex items-center gap-2.5 shrink-0">
          <div className="rounded-xl border border-[#E4E8EE] bg-white px-4 py-2 text-xs whitespace-nowrap shrink-0">
            <span className="text-[#667085]">{isAr ? 'المتاح:' : 'Available:'}</span>{' '}
            <span className="tabular-num font-extrabold text-nile-700">
              {formatMoney(wallet?.available_balance)} EGP
            </span>
          </div>
          <button
            onClick={() => onNavigate('cards', { return: 'pay' })}
            className="nile-btn-secondary py-2 px-3.5 text-xs whitespace-nowrap"
          >
            <Plus className="h-3.5 w-3.5 text-nile-600" />
            <span>{isAr ? 'شحن / بطاقات' : 'Cards & Top Up'}</span>
          </button>
        </div>
      </div>

      {session?.role !== 'CUSTOMER' && session?.role !== 'AGENT' && (
        <div className="rounded-xl border border-[#F2DBA1] bg-[#FDF8EA] p-4 text-xs text-[#7A5607] flex items-center gap-2.5">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>
            {isAr
              ? `أنت مسجل حالياً بدور ${session?.role}. يمكنك الاستعلام عن الفواتير، بينما تنفيذ الدفع مسموح لدور CUSTOMER أو AGENT فقط (RBAC US-32).`
              : `You are signed in as ${session?.role}. You can run bill inquiries, while executing POST /api/v1/payments requires CUSTOMER or AGENT role (RBAC US-32).`}
          </span>
        </div>
      )}

      {/* 3-Step Visual Stepper */}
      <div className="grid grid-cols-3 gap-3">
        {[
          { num: 1, title: isAr ? '1. الشركة والعداد' : '1. Biller & Account' },
          { num: 2, title: isAr ? '2. الاستعلام والرسوم' : '2. Live Fee Quote' },
          { num: 3, title: isAr ? '3. الدفع والإيصال' : '3. Receipt & Proof' },
        ].map((st) => {
          const done = currentStep > st.num;
          const active = currentStep === st.num;
          return (
            <div
              key={st.num}
              className={`rounded-xl border px-4 py-3 text-xs font-bold flex items-center gap-2 transition-colors ${
                active
                  ? 'border-nile-600 bg-nile-50 text-nile-900'
                  : done
                    ? 'border-[#B8E5D4] bg-[#ECF7F3] text-[#08573E]'
                    : 'border-[#E4E8EE] bg-white text-[#667085]'
              }`}
            >
              {done ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-nile-600" />
              ) : (
                <span className="tabular-num">{st.num}</span>
              )}
              <span className="truncate">{st.title.replace(/^\d+\.\s*/, '')}</span>
            </div>
          );
        })}
      </div>

      {/* Saved Favorite Meters */}
      {savedMeters.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1 text-[11px] font-bold text-[#556275] me-1">
            <Star className="h-3.5 w-3.5 text-brass-600 fill-brass-500" />
            {isAr ? 'المحفوظة:' : 'Saved:'}
          </span>
          {savedMeters.map((m) => (
            <div
              key={m.id}
              className="inline-flex items-center rounded-lg border border-[#E4E8EE] bg-white text-xs overflow-hidden"
            >
              <button
                type="button"
                onClick={() => selectBiller(m.billerCode, m.inputs)}
                className="px-3 py-1.5 hover:bg-[#F3F5F8] font-semibold text-[#0A1628] inline-flex items-center gap-1.5"
              >
                <span>{m.label}</span>
                <span className="font-mono text-[10px] text-[#667085]">({m.billerCode})</span>
              </button>
              <button
                type="button"
                onClick={() => handleRemoveMeter(m.id)}
                className="px-2 py-1.5 text-[#8A96A8] hover:text-[#B42318] border-s border-[#E4E8EE]"
                aria-label="Remove saved meter"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Main Studio Grid */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 nile-card p-6 space-y-5">
          {/* Hard Case Quick Presets (incl. HC #2 12s Timeout & HC #3 AquaCo SOAP!) */}
          <div className="space-y-2 pb-4 border-b border-[#EDF1F5]">
            <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-nile-700">
              <Sparkles className="h-3.5 w-3.5" />
              <span>{t.customer.hardCasePresets}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => selectBiller('ELECTROCO', { meter_number: '123456789' }, '350.00')}
                className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] hover:bg-nile-50 px-2.5 py-1.5 text-[11px] font-semibold text-[#1D2939]"
              >
                ⚡ ElectroCo Paid (350)
              </button>
              <button
                type="button"
                onClick={() => selectBiller('ELECTROCO', { meter_number: '999999999' }, '150.00')}
                className="rounded-md border border-[#F2DBA1] bg-[#FDF8EA] hover:bg-[#FAF0D1] px-2.5 py-1.5 text-[11px] font-semibold text-[#8A6105]"
              >
                ⏱ HC #2: ElectroCo 12s Timeout (Unknown)
              </button>
              <button
                type="button"
                onClick={() => selectBiller('AQUACO', { account_number: 'WATER-001' }, '500.00')}
                className="rounded-md border border-[#FECDCA] bg-[#FEF3F2] px-2.5 py-1.5 text-[11px] font-semibold text-[#B42318]"
              >
                💧 HC #3: AquaCo Overpay Refusal (Auto-Refund)
              </button>
              <button
                type="button"
                onClick={() => selectBiller('TOPUPNET', { phone_number: '+201012345678' }, '100.00')}
                className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] hover:bg-nile-50 px-2.5 py-1.5 text-[11px] font-semibold text-[#1D2939]"
              >
                📱 HC #6: TopUpNet Async
              </button>
              <button
                type="button"
                onClick={() => selectBiller('NETCO', { subscriber_id: 'NET-CAIRO-99' }, '250.00')}
                className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] hover:bg-nile-50 px-2.5 py-1.5 text-[11px] font-semibold text-[#1D2939]"
              >
                🌐 NetCo Batch CSV
              </button>
            </div>
          </div>

          {/* Biller Selector */}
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
                    onClick={() => selectBiller(b.code)}
                    className={`rounded-xl border p-3 text-start transition-all space-y-1.5 ${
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
                    <div className="text-[10px] text-[#667085] whitespace-nowrap">
                      {b.protocol_type
                        .replace('ASYNC_WEBHOOK', 'ASYNC')
                        .replace('REST_JSON', 'REST')
                        .replace('SOAP_XML', 'SOAP')
                        .replace('BATCH_CSV', 'BATCH CSV')}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Dynamic Inputs */}
          {selectedService && (
            <div className="space-y-3">
              <div className="grid sm:grid-cols-2 gap-4">
                {Object.entries(selectedService.required_input_fields).map(([fieldKey, meta]) => (
                  <div key={fieldKey}>
                    <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                      {meta.label || formatFieldLabel(fieldKey)}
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
                    {t.customer.billAmountLabel}{' '}
                    <span className="text-[10px] font-normal text-[#667085]">
                      ({selectedService.min_amount}–{selectedService.max_amount})
                    </span>
                  </label>
                  <input
                    type="text"
                    value={billAmount}
                    onChange={(e) => setBillAmount(e.target.value)}
                    className="nile-input tabular-num font-bold"
                    dir="ltr"
                  />
                </div>
              </div>

              {/* Save favorite meter */}
              {!showSaveMeter ? (
                <button
                  type="button"
                  onClick={() => setShowSaveMeter(true)}
                  className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-nile-700 hover:underline"
                >
                  <BookmarkPlus className="h-3.5 w-3.5" />
                  <span>{isAr ? 'حفظ هذا العداد للدفع السريع' : 'Save this meter for quick pay'}</span>
                </button>
              ) : (
                <div className="flex items-center gap-2 rounded-lg border border-[#E4E8EE] bg-[#FAFBFD] p-2.5">
                  <input
                    type="text"
                    value={saveLabel}
                    onChange={(e) => setSaveLabel(e.target.value)}
                    placeholder={isAr ? 'مثلاً: كهرباء الشقة' : 'e.g. Home Electricity'}
                    className="nile-input py-1.5 text-xs flex-1"
                  />
                  <button
                    type="button"
                    onClick={handleSaveFavoriteMeter}
                    className="nile-btn-primary py-1.5 px-3 text-xs"
                  >
                    {isAr ? 'حفظ' : 'Save'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowSaveMeter(false)}
                    className="nile-btn-secondary py-1.5 px-2.5 text-xs"
                  >
                    {t.common.cancel}
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Payment Funding Source Selector (Wallet or Saved Card Auto Top-Up & Pay) */}
          {canPayRole && (
            <div
              data-testid="funding-source-panel"
              className="rounded-xl border border-[#E4E8EE] bg-[#FAFBFD] p-4 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold text-[#0A1628] inline-flex items-center gap-1.5">
                    <CreditCard className="h-3.5 w-3.5 text-nile-600" />
                    <span>{isAr ? 'مصدر الدفع (البطاقة أو المحفظة)' : 'Payment Funding Source'}</span>
                  </span>
                  <span
                    data-testid="pay-total-combined-balance"
                    className="rounded-full bg-nile-50 border border-nile-200 px-2.5 py-0.5 text-[10px] font-bold text-nile-800 tabular-num"
                  >
                    {isAr ? 'الرصيد الكلي:' : 'Total:'}{' '}
                    {formatMoney(
                      fromPiasters(computeTotalBalancePiasters(wallet?.available_balance, savedCards))
                    )}{' '}
                    EGP
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setAddCardOpen(true)}
                  data-testid="pay-add-card-btn"
                  className="inline-flex items-center gap-1 text-[11px] font-bold text-nile-700 hover:underline"
                >
                  <Plus className="h-3 w-3" />
                  <span>{isAr ? 'إضافة بطاقة جديدة' : 'Add New Card'}</span>
                </button>
              </div>

              <div className="grid sm:grid-cols-2 gap-2.5">
                <button
                  type="button"
                  data-testid="funding-wallet-option"
                  onClick={() => setFundingSource('WALLET')}
                  className={`rounded-xl border p-3 text-start transition-colors flex items-start gap-2.5 ${
                    fundingSource === 'WALLET'
                      ? 'border-nile-600 bg-nile-50/70 ring-1 ring-nile-600/30'
                      : 'border-[#E4E8EE] bg-white hover:border-[#BCC7D6]'
                  }`}
                >
                  <Wallet className="h-4 w-4 text-nile-600 shrink-0 mt-0.5" />
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-[#0A1628]">
                      {isAr ? 'محفظة PayLink' : 'PayLink Wallet'}
                    </div>
                    <div className="text-[11px] tabular-num text-[#556275] mt-0.5">
                      {isAr ? 'المتاح:' : 'Available:'}{' '}
                      <strong className="text-[#0A1628]">
                        {formatMoney(wallet?.available_balance)} EGP
                      </strong>
                    </div>
                    {shortfallPiasters > 0 && billPiasters > 0 ? (
                      <div className="text-[10px] font-semibold text-[#9A6E09] mt-0.5 tabular-num">
                        {isAr
                          ? `ينقصك ${fromPiasters(shortfallPiasters)} ج.م`
                          : `Short by ${fromPiasters(shortfallPiasters)} EGP`}
                      </div>
                    ) : (
                      <div className="text-[10px] font-semibold text-nile-700 mt-0.5">
                        {isAr ? 'يغطي الإجمالي فوراً' : 'Covers full total'}
                      </div>
                    )}
                  </div>
                </button>

                <button
                  type="button"
                  data-testid="funding-card-option"
                  onClick={() => {
                    if (savedCards.length === 0) {
                      setAddCardOpen(true);
                    } else {
                      setFundingSource('CARD');
                    }
                  }}
                  className={`rounded-xl border p-3 text-start transition-colors flex items-start gap-2.5 ${
                    fundingSource === 'CARD'
                      ? 'border-nile-600 bg-nile-50/70 ring-1 ring-nile-600/30'
                      : 'border-[#E4E8EE] bg-white hover:border-[#BCC7D6]'
                  }`}
                >
                  <CreditCard className="h-4 w-4 text-brass-600 shrink-0 mt-0.5" />
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-[#0A1628]">
                      {isAr ? 'بطاقة بنكية محفوظة (خصم مباشر)' : 'Saved Card (Direct Debit)'}
                    </div>
                    <div className="text-[11px] text-[#556275] mt-0.5 truncate tabular-num">
                      {selectedCard
                        ? `${selectedCard.brand} •••• ${selectedCard.last4} · ${formatMoney(fromPiasters(selectedCard.balancePiasters))} EGP`
                        : isAr
                          ? 'اضغط لإضافة بطاقة'
                          : 'Click to link a card'}
                    </div>
                    <div className="text-[10px] font-semibold text-nile-700 mt-0.5 tabular-num">
                      {savedCards.length > 0
                        ? isAr
                          ? `${savedCards.length} بطاقة · المجموع ${formatMoney(fromPiasters(sumCardsBalancePiasters(savedCards)))} ج.م`
                          : `${savedCards.length} saved · ${formatMoney(fromPiasters(sumCardsBalancePiasters(savedCards)))} EGP total`
                        : isAr
                          ? 'ميزة / فيزا / ماستركارد'
                          : 'Meeza · Visa · Mastercard'}
                    </div>
                  </div>
                </button>
              </div>

              {fundingSource === 'WALLET' && shortfallPiasters > 0 && savedCards.length > 0 && (
                <div className="rounded-lg border border-[#F2DBA1] bg-[#FDF8EA] px-3 py-2 text-[11px] text-[#7A5607] flex flex-wrap items-center justify-between gap-2">
                  <span>
                    {isAr
                      ? `رصيد المحفظة أقل من الإجمالي بمقدار ${fromPiasters(shortfallPiasters)} ج.م.`
                      : `Wallet is ${fromPiasters(shortfallPiasters)} EGP short of the ${fromPiasters(totalPiasters)} EGP total.`}
                  </span>
                  <button
                    type="button"
                    onClick={() => setFundingSource('CARD')}
                    className="font-bold underline hover:opacity-80 whitespace-nowrap"
                  >
                    {isAr
                      ? `ادفع ببطاقة •••• ${selectedCard?.last4 || savedCards[0].last4}`
                      : `Use saved •••• ${selectedCard?.last4 || savedCards[0].last4} →`}
                  </button>
                </div>
              )}

              {fundingSource === 'CARD' && savedCards.length > 0 && (
                <div className="space-y-2.5 pt-1">
                  <div className="grid sm:grid-cols-2 gap-2">
                    {savedCards.map((c) => {
                      const active = c.id === selectedCardId;
                      const lowFunds = totalPiasters > 0 && c.balancePiasters < effectiveCardChargePiasters && active;
                      return (
                        <button
                          key={c.id}
                          type="button"
                          data-testid={`pay-select-card-${c.last4}`}
                          onClick={() => setSelectedCardId(c.id)}
                          className={`rounded-lg border px-3 py-2 text-start flex items-center justify-between gap-2 transition-colors ${
                            active
                              ? lowFunds
                                ? 'border-[#F04438] bg-[#FEF3F2] ring-1 ring-[#F04438]/30'
                                : 'border-nile-600 bg-white ring-1 ring-nile-600/30'
                              : 'border-[#E4E8EE] bg-white hover:border-[#BCC7D6]'
                          }`}
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <CardBrandPill brand={c.brand} theme={c.theme} />
                            <div className="min-w-0">
                              <div className="text-[11px] font-bold text-[#0A1628] truncate">
                                {c.nickname}
                              </div>
                              <div className="font-mono text-[10px] text-[#556275] tabular-num whitespace-nowrap" dir="ltr">
                                •••• {c.last4} · {c.expiry}
                              </div>
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <span
                              data-testid={`pay-card-balance-${c.last4}`}
                              className={`text-[11px] font-extrabold tabular-num ${
                                totalPiasters > 0 && c.balancePiasters < totalPiasters
                                  ? 'text-[#B42318]'
                                  : 'text-nile-700'
                              }`}
                            >
                              {formatMoney(fromPiasters(c.balancePiasters))} EGP
                            </span>
                            {active && <CheckCircle2 className="h-4 w-4 text-nile-600 shrink-0" />}
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {walletPiasters > 0 && shortfallPiasters > 0 && (
                    <div className="flex flex-wrap gap-3 text-[11px] text-[#344054]">
                      <label className="inline-flex items-center gap-1.5 cursor-pointer font-semibold">
                        <input
                          type="radio"
                          name="cardFundMode"
                          checked={cardFundMode === 'shortfall'}
                          onChange={() => setCardFundMode('shortfall')}
                          className="accent-nile-600"
                        />
                        <span className="tabular-num">
                          {isAr
                            ? `تغطية الفرق فقط (${fromPiasters(shortfallPiasters)} ج.م من البطاقة + ${fromPiasters(walletPiasters)} ج.م محفظة)`
                            : `Cover shortfall only (${fromPiasters(shortfallPiasters)} card + ${fromPiasters(walletPiasters)} wallet)`}
                        </span>
                      </label>
                      <label className="inline-flex items-center gap-1.5 cursor-pointer font-semibold">
                        <input
                          type="radio"
                          name="cardFundMode"
                          checked={cardFundMode === 'full'}
                          onChange={() => setCardFundMode('full')}
                          className="accent-nile-600"
                        />
                        <span className="tabular-num">
                          {isAr
                            ? `خصم كامل الفاتورة من البطاقة (${fromPiasters(totalPiasters)} ج.م)`
                            : `Charge full total to card (${fromPiasters(totalPiasters)} EGP)`}
                        </span>
                      </label>
                    </div>
                  )}

                  {selectedCard && totalPiasters > 0 && (
                    <div
                      className={`rounded-lg border px-3 py-2 text-[11px] space-y-0.5 tabular-num ${
                        selectedCard.balancePiasters < effectiveCardChargePiasters
                          ? 'border-[#FECDCA] bg-[#FEF3F2] text-[#B42318]'
                          : 'border-nile-200 bg-nile-50/70 text-nile-900'
                      }`}
                    >
                      <div className="font-semibold">
                        {selectedCard.balancePiasters < effectiveCardChargePiasters
                          ? isAr
                            ? `رصيد البطاقة •••• ${selectedCard.last4} غير كافٍ: المتاح ${formatMoney(fromPiasters(selectedCard.balancePiasters))} ج.م والمطلوب ${fromPiasters(effectiveCardChargePiasters)} ج.م.`
                            : `Insufficient card balance on •••• ${selectedCard.last4}: ${formatMoney(fromPiasters(selectedCard.balancePiasters))} EGP available, ${fromPiasters(effectiveCardChargePiasters)} EGP required.`
                          : walletUsedWithCardPiasters > 0
                            ? isAr
                              ? `خصم ${fromPiasters(walletUsedWithCardPiasters)} ج.م من المحفظة + خصم ${fromPiasters(effectiveCardChargePiasters)} ج.م من بطاقة ${selectedCard.brand} •••• ${selectedCard.last4} (المتبقي بالبطاقة: ${formatMoney(fromPiasters(selectedCard.balancePiasters - effectiveCardChargePiasters))} ج.م).`
                              : `Wallet ${fromPiasters(walletUsedWithCardPiasters)} EGP + Card Debit ${fromPiasters(effectiveCardChargePiasters)} EGP from ${selectedCard.brand} •••• ${selectedCard.last4} (${formatMoney(fromPiasters(selectedCard.balancePiasters - effectiveCardChargePiasters))} EGP left on card).`
                            : isAr
                              ? `سيتم خصم ${fromPiasters(effectiveCardChargePiasters)} ج.م مباشرة من رصيد بطاقة ${selectedCard.brand} •••• ${selectedCard.last4} ومن الرصيد الكلي (المتبقي بالبطاقة: ${formatMoney(fromPiasters(selectedCard.balancePiasters - effectiveCardChargePiasters))} ج.م).`
                              : `Will debit ${fromPiasters(effectiveCardChargePiasters)} EGP directly from ${selectedCard.brand} •••• ${selectedCard.last4} and Total Balance (remaining on card: ${formatMoney(fromPiasters(selectedCard.balancePiasters - effectiveCardChargePiasters))} EGP).`}
                      </div>
                      <div className="text-[10px] opacity-85">
                        {quoteMatchesAmount
                          ? isAr
                            ? 'المبلغ مطابق تماماً للاستعلام المباشر من الخادم.'
                            : 'Matches live server-authoritative quote exactly.'
                          : isAr
                            ? `يشمل رسوماً تقديرية (${fromPiasters(feePiasters)} ج.م) — أي فائض يُحفظ في محفظتك.`
                            : `Includes estimated fee (${fromPiasters(feePiasters)} EGP) — server is authoritative; any excess stays in wallet.`}
                      </div>
                    </div>
                  )}
                </div>
              )}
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
              <span>{isAr ? 'مفتاح جديد' : 'New Key'}</span>
            </button>
          </div>

          {busy && statusLabel && (
            <div className="rounded-lg border border-nile-200 bg-nile-50 p-3 text-xs text-nile-900 flex items-center gap-2 font-medium">
              <Loader2 className="h-4 w-4 animate-spin text-nile-600 shrink-0" />
              <span>{statusLabel}</span>
            </div>
          )}

          {busy && elapsedSec >= 2 && (
            <div className="rounded-lg border border-[#F2DBA1] bg-[#FDF8EA] p-3 text-xs text-[#8A6105] flex items-center gap-2">
              <Clock className="h-4 w-4 animate-pulse shrink-0" />
              <span className="tabular-num">
                {isAr
                  ? `جاري انتظار رد شركة ${selectedBiller?.code}... (${elapsedSec} ثانية / المهلة القصوى 10 ثوانٍ)`
                  : `Waiting for ${selectedBiller?.code}... (${elapsedSec}s / 10s strict live timeout)`}
              </span>
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3.5 text-xs text-[#B42318] flex items-start gap-2.5">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            {selectedBiller?.protocol_type !== 'BATCH_CSV' && (
              <button
                type="button"
                disabled={busy || !selectedBiller}
                onClick={handleInquire}
                data-testid="inquire-bill-btn"
                className="nile-btn-secondary"
              >
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{t.customer.inquireBtn}</span>
              </button>
            )}

            <button
              type="button"
              disabled={busy || !selectedBiller || !canPayRole}
              onClick={() => handlePay('normal')}
              data-testid="confirm-pay-btn"
              className="nile-btn-primary"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>
                {fundingSource === 'CARD' && selectedCard && effectiveCardChargePiasters > 0
                  ? isAr
                    ? `دفع ${fromPiasters(effectiveCardChargePiasters)} ج.م ببطاقة •••• ${selectedCard.last4}`
                    : `Pay ${fromPiasters(effectiveCardChargePiasters)} EGP (•••• ${selectedCard.last4})`
                  : t.customer.payNowBtn}
              </span>
            </button>
          </div>
        </div>

        {/* Right Column: Quote + Receipt */}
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
              <div className="space-y-2 text-xs">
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
              {billAmount.trim() !== quote.bill_amount && (
                <p className="text-[11px] text-[#8A6105] bg-[#FDF8EA] border border-[#F2DBA1] rounded-lg p-2.5">
                  {isAr
                    ? `ملاحظة: قمت بتعديل المبلغ إلى ${billAmount} ج.م (مختلف عن الفاتورة المستعلم عنها ${quote.bill_amount} ج.م). سيحسب السيرفر الرسوم تلقائياً.`
                    : `Note: Amount edited to ${billAmount} EGP (differs from inquired ${quote.bill_amount} EGP). Server recomputes fees on submit.`}
                </p>
              )}
            </div>
          )}

          {fundingNote && (
            <div className="rounded-xl border border-nile-200 bg-nile-50 p-3.5 text-xs font-medium text-nile-900 flex items-center gap-2">
              <CreditCard className="h-4 w-4 text-nile-600 shrink-0" />
              <span>{fundingNote}</span>
            </div>
          )}

          {replayNotice && (
            <div className="rounded-xl border border-nile-200 bg-nile-50 p-3.5 text-xs font-medium text-nile-900 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-nile-600 shrink-0" />
              <span>{replayNotice}</span>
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

              <div className="grid grid-cols-2 gap-3 text-xs">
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
                  disabled={busy}
                  onClick={() => handlePay('replay')}
                  className="nile-btn-secondary py-2 px-3 text-[11px] flex-1"
                >
                  <KeyRound className="h-3.5 w-3.5 text-nile-600" />
                  <span>{t.customer.payAgainReplay}</span>
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handlePay('mismatch')}
                  className="nile-btn-secondary py-2 px-3 text-[11px]"
                >
                  <span>409 Mismatch</span>
                </button>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(true)}
                  className="nile-btn-obsidian py-2 px-3 text-[11px] w-full"
                >
                  <Flag className="h-3.5 w-3.5" />
                  <span>
                    {isAr ? 'فتح الإيصال الكامل / الطباعة / النزاع' : 'Full Receipt, Print & Dispute'}
                  </span>
                </button>
              </div>
            </div>
          ) : (
            !quote && (
              <div className="nile-card p-6 bg-obsidian-900 text-white space-y-3">
                <div className="text-xs font-mono uppercase tracking-wider text-[#E8BD4B]">
                  {selectedBiller
                    ? `${selectedBiller.name} · ${billerFeeHint(selectedBiller.category, locale)}`
                    : 'Zero-Tamper Fee Engine'}
                </div>
                <p className="text-xs text-[#C7D2E2] leading-relaxed">
                  {isAr
                    ? 'يتم إعادة حساب رسوم الخدمة دائماً على الخادم باستخدام نمط Strategy و Decorator. أي محاولة لتعديل الرسوم من المتصفح يتم تجاهلها تلقائياً.'
                    : 'Service fees are always recomputed server-side using Strategy & Decorator (Utility 2.50 EGP · Mobile 1.5% min 1.00 EGP · Internet Tiered 2.00/4.00 EGP). Client-side tampering is ignored.'}
                </p>
              </div>
            )
          )}
        </div>
      </div>

      <ReceiptDrawer
        receipt={drawerOpen ? receipt : null}
        onClose={() => setDrawerOpen(false)}
        canReplay
        replayNotice={replayNotice}
        onReplay={() => handlePay('replay')}
        onDisputeCreated={loadBase}
      />

      {session && (
        <AddCardModal
          open={addCardOpen}
          userId={session.userId}
          defaultHolderName={profile?.full_name || session.displayName}
          isAr={isAr}
          cancelLabel={t.common.cancel}
          onClose={() => setAddCardOpen(false)}
          onCardAdded={(card) => {
            syncCards();
            setSelectedCardId(card.id);
            setFundingSource('CARD');
          }}
        />
      )}
    </div>
  );
};
