import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Banknote,
  Check,
  CheckCircle2,
  Copy,
  CreditCard,
  KeyRound,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  ShieldCheck,
  Star,
  Trash2,
} from 'lucide-react';
import {
  api,
  ApiError,
  generateIdempotencyKey,
  LedgerTransaction,
  WalletView,
} from '../api/client';
import { RouteKey } from '../components/AppShell';
import { AddCardModal, CardVisual } from '../components/CardComponents';
import {
  computeTotalBalancePiasters,
  creditCardBalance,
  debitCardBalance,
  formatMoney,
  fromPiasters,
  getSavedCards,
  saveCards,
  SavedCard,
  subscribeSavedCards,
  sumCardsBalancePiasters,
  toPiasters,
} from '../components/uiHelpers';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

const QUICK_AMOUNTS = ['100.00', '250.00', '500.00', '1000.00', '2500.00', '5000.00'];

interface CardsWalletPageProps {
  onNavigate?: (route: RouteKey) => void;
  returnTo?: RouteKey;
}

export const CardsWalletPage: React.FC<CardsWalletPageProps> = ({ onNavigate, returnTo }) => {
  const { session, profile, refreshProfile } = useAuth();
  const { locale, dir, t } = useI18n();
  const isAr = locale === 'ar';
  const BackIcon = dir === 'rtl' ? ArrowRight : ArrowLeft;

  const [wallet, setWallet] = useState<WalletView | null>(null);
  const [topups, setTopups] = useState<LedgerTransaction[]>([]);
  const [cards, setCards] = useState<SavedCard[]>([]);
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);

  // Top-up state
  const [amount, setAmount] = useState('500.00');
  const [idemKey, setIdemKey] = useState(() => generateIdempotencyKey('TOPUP'));
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; msg: string } | null>(null);
  const [copiedWallet, setCopiedWallet] = useState(false);

  const syncCards = useCallback(() => {
    if (!session) return;
    const stored = getSavedCards(session.userId);
    setCards(stored);
    setSelectedCardId((prev) => {
      if (prev && stored.some((c) => c.id === prev)) return prev;
      return stored.find((c) => c.isDefault)?.id ?? stored[0]?.id ?? null;
    });
  }, [session]);

  const loadWallet = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    try {
      syncCards();
      if (session.walletId) {
        const [wRes, lRes] = await Promise.all([
          api.getWallet(session.accessToken, session.walletId),
          api.getWalletTransactions(session.accessToken, session.walletId, 50),
          refreshProfile(),
        ]);
        setWallet(wRes);
        setTopups(lRes.transactions.filter((tx) => tx.entry_type === 'TOPUP'));
      }
    } finally {
      setLoading(false);
    }
  }, [session, refreshProfile, syncCards]);

  useEffect(() => {
    loadWallet();
    return subscribeSavedCards(syncCards);
  }, [loadWallet, syncCards]);

  const handleCardAdded = (newCard: SavedCard) => {
    syncCards();
    setSelectedCardId(newCard.id);
    setBanner({
      type: 'ok',
      msg: isAr
        ? `تم حفظ بطاقة ${newCard.brand} المنتهية بـ ${newCard.last4} برصيد افتتاحي ${formatMoney(fromPiasters(newCard.balancePiasters))} ج.م. يمكنك استخدامها فوراً في دفع الفواتير.`
        : `Saved ${newCard.brand} •••• ${newCard.last4} with ${formatMoney(fromPiasters(newCard.balancePiasters))} EGP balance. Ready for direct bill settlement.`,
    });
  };

  const handleReloadCard = (card: SavedCard) => {
    if (!session) return;
    creditCardBalance(session.userId, card.id, 100000);
    syncCards();
    setBanner({
      type: 'ok',
      msg: isAr
        ? `تم تزويد رصيد بطاقة ${card.brand} •••• ${card.last4} بمبلغ 1,000.00 ج.م تجريبي.`
        : `Added 1,000.00 EGP sandbox bank funds to ${card.brand} •••• ${card.last4}.`,
    });
  };

  const handleSetDefault = (id: string) => {
    if (!session) return;
    const next = cards.map((c) => ({ ...c, isDefault: c.id === id }));
    saveCards(session.userId, next);
    setCards(next);
    setSelectedCardId(id);
  };

  const handleDeleteCard = (id: string) => {
    if (!session) return;
    let next = cards.filter((c) => c.id !== id);
    if (next.length > 0 && !next.some((c) => c.isDefault)) {
      next = next.map((c, i) => (i === 0 ? { ...c, isDefault: true } : c));
    }
    saveCards(session.userId, next);
    setCards(next);
    if (selectedCardId === id) {
      setSelectedCardId(next[0]?.id ?? null);
    }
  };

  const handleTopUp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session?.walletId) return;
    const cleanAmt = amount.trim().replace(/,/g, '');
    const topUpPiasters = toPiasters(cleanAmt);
    const card = cards.find((c) => c.id === selectedCardId) ?? null;
    if (topUpPiasters <= 0) {
      setBanner({
        type: 'err',
        msg: isAr ? 'يرجى إدخال مبلغ صحيح أكبر من صفر.' : 'Please enter a valid positive amount.',
      });
      return;
    }
    if (card && card.balancePiasters < topUpPiasters) {
      setBanner({
        type: 'err',
        msg: isAr
          ? `رصيد البطاقة ${card.brand} •••• ${card.last4} (${formatMoney(fromPiasters(card.balancePiasters))} ج.م) غير كافٍ لتحويل ${formatMoney(cleanAmt)} ج.م إلى المحفظة.`
          : `Insufficient balance on ${card.brand} •••• ${card.last4} (${formatMoney(fromPiasters(card.balancePiasters))} EGP) to transfer ${formatMoney(cleanAmt)} EGP.`,
      });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      const { status, data } = await api.topUpWallet(
        session.accessToken,
        session.walletId,
        cleanAmt,
        'SIMULATED_CARD',
        idemKey
      );
      if (card && status === 201) {
        debitCardBalance(session.userId, card.id, topUpPiasters, idemKey);
        syncCards();
      }
      setBanner({
        type: 'ok',
        msg: isAr
          ? `تم تحويل ${formatMoney(data.amount)} ج.م إلى محفظتك${card ? ` مع الخصم من بطاقة ${card.brand} •••• ${card.last4}` : ''}. رصيد المحفظة المتاح: ${formatMoney(data.available_balance)} ج.م (مرجع: ${data.reference_id}).`
          : `Transferred ${formatMoney(data.amount)} EGP to your PayLink Wallet${card ? ` (debited from ${card.brand} •••• ${card.last4})` : ''}. Wallet balance: ${formatMoney(data.available_balance)} EGP (Ref: ${data.reference_id}).`,
      });
      setIdemKey(generateIdempotencyKey('TOPUP'));
      await loadWallet();
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Top-up failed.',
      });
    } finally {
      setBusy(false);
    }
  };

  const copyWalletId = () => {
    if (!session?.walletId) return;
    navigator.clipboard?.writeText(session.walletId);
    setCopiedWallet(true);
    setTimeout(() => setCopiedWallet(false), 1800);
  };

  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {isAr ? 'المحفظة والبطاقات البنكية' : 'Wallet & Linked Cards'}
          </h1>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'أضف بطاقات ميزة أو فيزا أو ماستركارد تجريبية واشحن محفظتك فوراً بقيد دفتر محاسبي (US-04).'
              : 'Add simulated Meeza, Visa, or Mastercard cards and top up your EGP wallet atomically (US-04).'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {returnTo && onNavigate && (
            <button
              type="button"
              onClick={() => onNavigate(returnTo)}
              className="nile-btn-secondary py-2 px-3 text-xs whitespace-nowrap"
            >
              <BackIcon className="h-3.5 w-3.5 text-nile-600" />
              <span>
                {returnTo === 'pay'
                  ? isAr
                    ? 'العودة لدفع الفواتير'
                    : 'Back to Pay Bills'
                  : isAr
                    ? 'رجوع'
                    : 'Back'}
              </span>
            </button>
          )}
          <button onClick={loadWallet} className="nile-btn-secondary py-2 px-3 text-xs whitespace-nowrap">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.customer.refreshBtn}</span>
          </button>
          <button
            onClick={() => setAddOpen(true)}
            data-testid="open-add-card-btn"
            className="nile-btn-primary py-2 px-4 text-xs whitespace-nowrap"
          >
            <Plus className="h-4 w-4" />
            <span>{isAr ? 'إضافة بطاقة جديدة' : 'Add New Card'}</span>
          </button>
        </div>
      </div>

      {/* Balance KPI Row */}
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="nile-card p-5 border-s-4 border-s-nile-600 bg-nile-50/40">
          <div className="text-xs font-semibold text-[#556275]">
            {isAr ? 'الرصيد الكلي (البطاقات + المحفظة)' : 'Total Available Balance'}
          </div>
          <div
            data-testid="cards-total-combined-balance"
            className="tabular-num text-2xl sm:text-3xl font-extrabold text-[#0A1628] mt-1.5"
          >
            {formatMoney(fromPiasters(computeTotalBalancePiasters(wallet?.available_balance, cards)))}{' '}
            <span className="text-xs font-semibold text-[#667085]">EGP</span>
          </div>
        </div>
        <div className="nile-card p-5">
          <div className="text-xs font-semibold text-[#556275]">
            {isAr ? 'أرصدة البطاقات المجمعة' : `Linked Cards (${cards.length})`}
          </div>
          <div
            data-testid="cards-only-total-balance"
            className="tabular-num text-2xl sm:text-3xl font-extrabold text-nile-700 mt-1.5"
          >
            {formatMoney(fromPiasters(sumCardsBalancePiasters(cards)))}{' '}
            <span className="text-xs font-semibold text-[#667085]">EGP</span>
          </div>
        </div>
        <div className="nile-card p-5">
          <div className="text-xs font-semibold text-[#556275]">{t.customer.availableBalance}</div>
          <div className="tabular-num text-2xl sm:text-3xl font-extrabold text-[#0A1628] mt-1.5">
            {formatMoney(wallet?.available_balance)}{' '}
            <span className="text-xs font-semibold text-[#667085]">EGP</span>
          </div>
        </div>
        <div className="nile-card p-5 border-s-4 border-s-brass-500">
          <div className="text-xs font-semibold text-[#556275]">{t.customer.heldBalance}</div>
          <div className="tabular-num text-2xl sm:text-3xl font-extrabold text-[#9A6E09] mt-1.5">
            {formatMoney(wallet?.held_balance)}{' '}
            <span className="text-xs font-semibold text-[#667085]">EGP</span>
          </div>
        </div>
      </div>

      {banner && (
        <div
          className={`rounded-xl border p-3.5 text-xs flex flex-wrap items-center justify-between gap-3 ${
            banner.type === 'ok'
              ? 'border-nile-200 bg-nile-50 text-nile-900'
              : 'border-[#FECDCA] bg-[#FEF3F2] text-[#B42318]'
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            {banner.type === 'ok' ? (
              <CheckCircle2 className="h-4 w-4 text-nile-600 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 shrink-0" />
            )}
            <span>{banner.msg}</span>
          </div>
          {banner.type === 'ok' && returnTo === 'pay' && onNavigate && (
            <button
              type="button"
              onClick={() => onNavigate('pay')}
              className="nile-btn-primary py-1.5 px-3 text-[11px] shrink-0"
            >
              {isAr ? 'متابعة دفع الفاتورة ←' : 'Continue to Pay Bills →'}
            </button>
          )}
        </div>
      )}

      {/* Main Grid: Saved Cards Vault + Instant Top-Up */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#0A1628]">
              {isAr ? 'بطاقاتك المحفوظة' : 'Your Saved Cards'}
            </h2>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-nile-700">
              <ShieldCheck className="h-3.5 w-3.5" />
              {isAr ? 'حفظ رمزي آمن (آخر 4 أرقام فقط)' : 'PCI-Safe Token Vault (last 4 only)'}
            </span>
          </div>

          {cards.length === 0 ? (
            <div className="nile-card p-8 text-center space-y-4 border-dashed border-2 border-[#CBD4E1]">
              <div className="h-12 w-12 rounded-2xl bg-nile-50 border border-nile-200 flex items-center justify-center mx-auto">
                <CreditCard className="h-6 w-6 text-nile-600" />
              </div>
              <div className="space-y-1 max-w-sm mx-auto">
                <div className="text-sm font-bold text-[#0A1628]">
                  {isAr ? 'لا توجد بطاقات مضافة بعد' : 'No cards linked yet'}
                </div>
                <p className="text-xs text-[#667085]">
                  {isAr
                    ? 'أضف بطاقة ميزة أو فيزا أو ماستركارد تجريبية لشحن محفظتك بضغطة واحدة.'
                    : 'Add a simulated Meeza, Visa, or Mastercard to fund your EGP wallet in one click.'}
                </p>
              </div>
              <button
                onClick={() => setAddOpen(true)}
                className="nile-btn-primary py-2 px-4 text-xs mx-auto"
              >
                <Plus className="h-4 w-4" />
                <span>{isAr ? 'إضافة أول بطاقة' : 'Add Your First Card'}</span>
              </button>
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 gap-4">
              {cards.map((c) => {
                const isSel = c.id === selectedCardId;
                return (
                  <div key={c.id} className="space-y-2">
                    <button
                      type="button"
                      onClick={() => setSelectedCardId(c.id)}
                      className="w-full text-start focus:outline-none"
                    >
                      <CardVisual
                        brand={c.brand}
                        numberDisplay={`•••• •••• •••• ${c.last4}`}
                        holder={c.holderName}
                        expiry={c.expiry}
                        theme={c.theme}
                        nickname={c.nickname}
                        balancePiasters={c.balancePiasters}
                        isDefault={c.isDefault}
                        selected={isSel}
                      />
                    </button>
                    <div className="flex items-center justify-between px-1 text-[11px] gap-2">
                      <span className="font-semibold text-[#556275] truncate">{c.nickname}</span>
                      <div className="flex items-center gap-2.5 shrink-0">
                        <button
                          type="button"
                          data-testid={`reload-card-${c.last4}`}
                          onClick={() => handleReloadCard(c)}
                          className="inline-flex items-center gap-0.5 font-semibold text-nile-700 hover:underline tabular-num"
                        >
                          <Plus className="h-3 w-3" />
                          <span>1,000 EGP</span>
                        </button>
                        {!c.isDefault && (
                          <button
                            type="button"
                            onClick={() => handleSetDefault(c.id)}
                            className="inline-flex items-center gap-1 font-semibold text-nile-700 hover:underline"
                          >
                            <Star className="h-3 w-3" />
                            {isAr ? 'افتراضية' : 'Set Default'}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleDeleteCard(c.id)}
                          className="inline-flex items-center gap-1 font-semibold text-[#B42318] hover:underline"
                        >
                          <Trash2 className="h-3 w-3" />
                          {isAr ? 'حذف' : 'Remove'}
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Receive Agent Cash Deposit Card (US-04) */}
          <div className="nile-card p-5 space-y-3 bg-[#FAFBFD]">
            <div className="flex items-center gap-2 text-xs font-bold text-[#0A1628]">
              <Banknote className="h-4 w-4 text-nile-600" />
              <span>
                {isAr
                  ? 'الشحن النقدي عبر وكيل PayLink (AGENT_CASH)'
                  : 'Deposit Cash via Retail Agent Terminal (AGENT_CASH)'}
              </span>
            </div>
            <p className="text-xs text-[#556275]">
              {isAr
                ? 'أعطِ معرف محفظتك لأي وكيل تجزئة معتمد ليقوم بإيداع المبلغ نقداً في رصيدك فوراً.'
                : 'Share your Wallet ID below with any authorized PayLink retail agent to deposit cash directly into your wallet.'}
            </p>
            <div className="flex items-center justify-between gap-2 rounded-lg border border-[#E4E8EE] bg-white px-3.5 py-2.5">
              <span className="font-mono text-xs text-[#0A1628] truncate">
                {session?.walletId || '—'}
              </span>
              <button
                type="button"
                onClick={copyWalletId}
                className="nile-btn-secondary py-1 px-2.5 text-[11px] shrink-0"
              >
                {copiedWallet ? (
                  <>
                    <Check className="h-3 w-3 text-nile-600" />
                    <span>{t.common.copied}</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" />
                    <span>{t.common.copy}</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>

        {/* Right: Instant Top-Up Panel */}
        <form
          onSubmit={handleTopUp}
          className="lg:col-span-5 nile-card p-6 space-y-5 border-t-4 border-t-nile-600"
        >
          <div>
            <h2 className="text-base font-bold text-[#0A1628]">
              {isAr ? 'تحويل من البطاقة إلى المحفظة' : 'Transfer Card → PayLink Wallet'}
            </h2>
            <p className="text-xs text-[#667085] mt-0.5">
              {selectedCard
                ? isAr
                  ? `البطاقة: ${selectedCard.brand} •••• ${selectedCard.last4} — الرصيد المتاح بالبطاقة: ${formatMoney(fromPiasters(selectedCard.balancePiasters))} ج.م`
                  : `Source: ${selectedCard.brand} •••• ${selectedCard.last4} · Card Balance: ${formatMoney(fromPiasters(selectedCard.balancePiasters))} EGP`
                : isAr
                  ? 'يمكنك الشحن مباشرة أو إضافة بطاقة أولاً.'
                  : 'Select a saved card on the left, or fund directly via SIMULATED_CARD.'}
            </p>
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-[#344054]">
              {isAr ? 'اختر مبلغ سريع (EGP)' : 'Quick Amount (EGP)'}
            </label>
            <div className="grid grid-cols-3 gap-2">
              {QUICK_AMOUNTS.map((val) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setAmount(val)}
                  className={`rounded-lg border py-2 text-xs font-bold tabular-num transition-all ${
                    amount === val
                      ? 'border-nile-600 bg-nile-50 text-nile-900'
                      : 'border-[#E4E8EE] bg-white text-[#344054] hover:bg-[#F3F5F8]'
                  }`}
                >
                  +{formatMoney(val).replace('.00', '')}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#344054] mb-1.5">
              {isAr ? 'أو أدخل مبلغاً مخصصاً (EGP)' : 'Custom Amount (EGP)'}
            </label>
            <input
              type="text"
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              data-testid="topup-amount-input"
              className="nile-input tabular-num text-base font-bold"
              dir="ltr"
            />
          </div>

          <div className="rounded-lg border border-[#E4E8EE] bg-[#F8FAFC] p-3 flex items-center justify-between gap-2 text-[11px]">
            <div className="flex items-center gap-1.5 min-w-0 font-mono text-[#475467]">
              <KeyRound className="h-3.5 w-3.5 text-nile-600 shrink-0" />
              <span className="truncate">{idemKey}</span>
            </div>
            <button
              type="button"
              onClick={() => setIdemKey(generateIdempotencyKey('TOPUP'))}
              className="font-semibold text-nile-700 hover:underline shrink-0"
            >
              {isAr ? 'تحديث' : 'Rotate'}
            </button>
          </div>

          <button
            type="submit"
            disabled={busy || !session?.walletId}
            data-testid="confirm-topup-btn"
            className="w-full nile-btn-primary py-3 text-sm"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            <span>
              {isAr ? `شحن ${formatMoney(amount)} ج.م الآن` : `Top Up ${formatMoney(amount)} EGP`}
            </span>
          </button>
          <p className="text-[11px] text-[#667085] flex items-center gap-1.5 justify-center">
            <Lock className="h-3 w-3 text-nile-600" />
            <span>
              {isAr
                ? 'محمي بمفتاح Idempotency وقفل PostgreSQL SELECT FOR UPDATE.'
                : 'Protected by Idempotency-Key & PostgreSQL SELECT FOR UPDATE.'}
            </span>
          </p>
        </form>
      </div>

      {/* Recent Top-Up History */}
      <div className="nile-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#E4E8EE] bg-[#FAFBFD] text-xs font-bold text-[#0A1628]">
          {isAr ? `سجل عمليات الشحن (${topups.length})` : `Top-Up Ledger History (${topups.length})`}
        </div>
        {topups.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#667085]">
            {isAr ? 'لا توجد عمليات شحن بعد.' : 'No wallet top-ups recorded yet.'}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-[#F8FAFC] text-[#556275] border-b border-[#E4E8EE]">
                <tr>
                  <th className="py-2.5 px-4 text-start font-semibold">{t.common.reference}</th>
                  <th className="py-2.5 px-4 text-start font-semibold">Bucket</th>
                  <th className="py-2.5 px-4 text-end font-semibold">{t.common.amount}</th>
                  <th className="py-2.5 px-4 text-start font-semibold">{t.common.date}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDF1F5]">
                {topups.slice(0, 10).map((tx) => (
                  <tr key={tx.id} className="hover:bg-[#FAFBFD]">
                    <td className="py-2.5 px-4 font-mono font-semibold text-[#0A1628]">
                      {tx.reference_id}
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[11px] text-nile-700 font-bold">
                      {tx.ledger_bucket}
                    </td>
                    <td className="py-2.5 px-4 text-end tabular-num font-bold text-nile-700">
                      +{formatMoney(tx.amount)} EGP
                    </td>
                    <td className="py-2.5 px-4 text-[#667085] tabular-num">
                      {new Date(tx.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {session && (
        <AddCardModal
          open={addOpen}
          userId={session.userId}
          defaultHolderName={profile?.full_name || session.displayName}
          isAr={isAr}
          cancelLabel={t.common.cancel}
          onClose={() => setAddOpen(false)}
          onCardAdded={handleCardAdded}
        />
      )}
    </div>
  );
};
