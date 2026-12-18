import React, { useEffect, useState } from 'react';
import { AlertCircle, ShieldCheck, Wifi, X } from 'lucide-react';
import {
  CARD_GRADIENTS,
  CardBrand,
  CardTheme,
  defaultOpeningBalanceForBrand,
  detectCardBrand,
  formatMoney,
  fromPiasters,
  getSavedCards,
  luhnCheck,
  saveCards,
  SavedCard,
  toPiasters,
} from './uiHelpers';

export const CardVisual: React.FC<{
  brand: CardBrand;
  numberDisplay: string;
  holder: string;
  expiry: string;
  theme: CardTheme;
  nickname?: string;
  balancePiasters?: number;
  isDefault?: boolean;
  selected?: boolean;
  compact?: boolean;
}> = ({
  brand,
  numberDisplay,
  holder,
  expiry,
  theme,
  nickname,
  balancePiasters,
  isDefault,
  selected,
  compact = false,
}) => (
  <div
    className={`relative rounded-2xl bg-gradient-to-br ${CARD_GRADIENTS[theme]} text-white ${
      compact ? 'p-4' : 'p-5 sm:p-6'
    } shadow-elevated overflow-hidden transition-all border ${
      selected ? 'border-[#7CE5BE] ring-2 ring-[#7CE5BE]/50' : 'border-white/15'
    }`}
  >
    <div className="pointer-events-none absolute -top-10 -end-10 h-36 w-36 rounded-full bg-white/10 blur-xl" />
    <div className="pointer-events-none absolute -bottom-12 -start-12 h-32 w-32 rounded-full bg-black/20 blur-xl" />

    <div className={`relative z-10 flex flex-col justify-between ${compact ? 'gap-3' : 'gap-4'}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="h-7 w-10 rounded-md bg-gradient-to-br from-[#F4D98C] to-[#C69214] border border-white/30 flex items-center justify-center">
            <div className="h-3.5 w-6 border border-[#7A5607]/50 rounded-[2px]" />
          </div>
          <Wifi className="h-4 w-4 text-white/70 rotate-90" />
        </div>
        <div className="flex items-center gap-1.5">
          {isDefault && (
            <span className="rounded-full bg-white/20 px-2 py-0.5 text-[10px] font-bold tracking-wide">
              DEFAULT
            </span>
          )}
          <span className="font-mono text-xs font-extrabold tracking-widest uppercase text-white/95">
            {brand}
          </span>
        </div>
      </div>

      <div
        className={`tabular-num whitespace-nowrap font-bold tracking-[0.12em] text-white ${
          compact ? 'text-sm' : 'text-[15px]'
        }`}
        dir="ltr"
      >
        {numberDisplay}
      </div>

      {typeof balancePiasters === 'number' && (
        <div className="flex items-baseline justify-between gap-2 pt-0.5 border-t border-white/15">
          <span className="text-[9px] uppercase tracking-widest text-white/65">
            Card Balance
          </span>
          <span className="tabular-num text-sm font-extrabold text-[#9BF0D0]" dir="ltr">
            {formatMoney(fromPiasters(balancePiasters))}{' '}
            <span className="text-[10px] font-semibold text-white/80">EGP</span>
          </span>
        </div>
      )}

      <div className="flex items-end justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[9px] uppercase tracking-widest text-white/65">
            {nickname || 'Card Holder'}
          </div>
          <div className="text-xs font-bold uppercase tracking-wider truncate mt-0.5">
            {holder || 'PAYLINK MEMBER'}
          </div>
        </div>
        <div className="text-end shrink-0">
          <div className="text-[9px] uppercase tracking-widest text-white/65">Expires</div>
          <div className="tabular-num text-xs font-bold mt-0.5">{expiry || '12/29'}</div>
        </div>
      </div>
    </div>
  </div>
);

export const CardBrandPill: React.FC<{ brand: CardBrand; theme: CardTheme }> = ({ brand, theme }) => (
  <span
    className={`inline-flex items-center justify-center rounded-md bg-gradient-to-br ${CARD_GRADIENTS[theme]} text-white font-mono text-[9px] font-extrabold tracking-wider px-2 py-1 uppercase shrink-0 border border-white/15`}
  >
    {brand}
  </span>
);

function isExpiryInFuture(mmYy: string): boolean {
  const match = /^(0[1-9]|1[0-2])\/(\d{2})$/.exec(mmYy);
  if (!match) return false;
  const month = parseInt(match[1], 10);
  const year = 2000 + parseInt(match[2], 10);
  const now = new Date();
  const curYear = now.getFullYear();
  const curMonth = now.getMonth() + 1;
  return year > curYear || (year === curYear && month >= curMonth);
}

interface AddCardModalProps {
  open: boolean;
  userId: string;
  defaultHolderName?: string;
  isAr: boolean;
  cancelLabel: string;
  onClose: () => void;
  onCardAdded: (card: SavedCard) => void;
}

export const AddCardModal: React.FC<AddCardModalProps> = ({
  open,
  userId,
  defaultHolderName,
  isAr,
  cancelLabel,
  onClose,
  onCardAdded,
}) => {
  const [cardNumber, setCardNumber] = useState('');
  const [cardHolder, setCardHolder] = useState('');
  const [cardExpiry, setCardExpiry] = useState('08/29');
  const [cardCvv, setCardCvv] = useState('');
  const [cardNickname, setCardNickname] = useState('');
  const [openingBalance, setOpeningBalance] = useState('2500.00');
  const [cardTheme, setCardTheme] = useState<CardTheme>('emerald');
  const [setAsDefault, setSetAsDefault] = useState(true);
  const [cardError, setCardError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setCardError(null);
      setCardNumber('');
      setCardCvv('');
      setCardNickname('');
      setOpeningBalance('2500.00');
      setCardExpiry('08/29');
      setCardTheme('emerald');
      setCardHolder((defaultHolderName || '').toUpperCase());
      setSetAsDefault(getSavedCards(userId).length === 0);
    }
  }, [open, defaultHolderName, userId]);

  if (!open) return null;

  const formatCardNumberInput = (raw: string) => {
    const digits = raw.replace(/\D/g, '').slice(0, 16);
    return digits.replace(/(\d{4})(?=\d)/g, '$1 ');
  };

  const formatExpiryInput = (raw: string) => {
    const digits = raw.replace(/\D/g, '').slice(0, 4);
    if (digits.length >= 3) return `${digits.slice(0, 2)}/${digits.slice(2)}`;
    return digits;
  };

  const detectedBrand = detectCardBrand(cardNumber);

  const fillTestCard = (kind: 'visa' | 'mc' | 'meeza') => {
    setCardError(null);
    setCardHolder((defaultHolderName || 'KARIM EL-SAYED').toUpperCase());
    setCardExpiry('09/29');
    setCardCvv('842');
    if (kind === 'visa') {
      setCardNumber('4242 4242 4242 4242');
      setCardNickname('CIB Visa Platinum');
      setOpeningBalance(fromPiasters(defaultOpeningBalanceForBrand('VISA')));
      setCardTheme('obsidian');
    } else if (kind === 'mc') {
      setCardNumber('5555 5555 5555 4444');
      setCardNickname('QNB Mastercard');
      setOpeningBalance(fromPiasters(defaultOpeningBalanceForBrand('MASTERCARD')));
      setCardTheme('brass');
    } else {
      setCardNumber('5078 0300 0000 0011');
      setCardNickname('NBE Meeza Prepaid');
      setOpeningBalance(fromPiasters(defaultOpeningBalanceForBrand('MEEZA')));
      setCardTheme('emerald');
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setCardError(null);
    const digits = cardNumber.replace(/\D/g, '');
    if (digits.length !== 16 || !luhnCheck(digits)) {
      setCardError(
        isAr
          ? 'رقم البطاقة غير صالح (يجب أن يكون 16 رقماً ويجتاز فحص Luhn — جرب أزرار البطاقات التجريبية).'
          : 'Invalid card number (must be 16 digits passing Luhn check — use a quick test preset below).'
      );
      return;
    }
    if (!isExpiryInFuture(cardExpiry)) {
      setCardError(
        isAr
          ? 'تاريخ الانتهاء يجب أن يكون بصيغة MM/YY وغير منتهي الصلاحية.'
          : 'Expiry must be MM/YY and not expired.'
      );
      return;
    }
    if (!/^\d{3,4}$/.test(cardCvv)) {
      setCardError(isAr ? 'رمز CVV يجب أن يكون 3 أو 4 أرقام.' : 'CVV must be 3 or 4 digits.');
      return;
    }
    const cleanBalance = openingBalance.trim().replace(/,/g, '');
    if (!/^\d+(\.\d{1,2})?$/.test(cleanBalance)) {
      setCardError(
        isAr
          ? 'يرجى إدخال رصيد بطاقة صحيح (مثال: 2500.00).'
          : 'Please enter a valid initial card balance in EGP (e.g. 2500.00).'
      );
      return;
    }
    const balancePiasters = toPiasters(cleanBalance);
    const existing = getSavedCards(userId);
    const last4 = digits.slice(-4);
    if (
      existing.some(
        (c) => c.brand === detectedBrand && c.last4 === last4 && c.expiry === cardExpiry
      )
    ) {
      setCardError(
        isAr
          ? `بطاقة ${detectedBrand} المنتهية بـ ${last4} (${cardExpiry}) محفوظة بالفعل في حسابك.`
          : `${detectedBrand} ending in ${last4} (${cardExpiry}) is already saved on your account.`
      );
      return;
    }
    const makeDefault = setAsDefault || existing.length === 0;
    const newCard: SavedCard = {
      id: `card-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      brand: detectedBrand,
      last4,
      holderName: cardHolder.trim().toUpperCase() || (defaultHolderName || 'PAYLINK MEMBER').toUpperCase(),
      expiry: cardExpiry,
      nickname: cardNickname.trim() || `${detectedBrand} Card`,
      theme: cardTheme,
      isDefault: makeDefault,
      addedAt: new Date().toISOString(),
      balancePiasters,
    };
    const next = [
      newCard,
      ...existing.map((c) => (makeDefault ? { ...c, isDefault: false } : c)),
    ];
    saveCards(userId, next);
    setCardNumber('');
    setCardCvv('');
    setCardNickname('');
    onCardAdded(newCard);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        className="fixed inset-0 bg-obsidian-950/60 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div
        data-testid="add-card-modal"
        className="relative w-full max-w-lg nile-card p-5 space-y-3.5 shadow-2xl max-h-[88vh] overflow-y-auto"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-[#0A1628]">
              {isAr ? 'إضافة بطاقة بنكية (تجريبية)' : 'Add New Payment Card (Sandbox)'}
            </h3>
            <p className="text-xs text-[#667085] mt-0.5">
              {isAr
                ? 'تُحفظ آخر 4 أرقام فقط وتظهر تلقائياً في ملفك الشخصي وصفحة دفع الفواتير.'
                : 'Only brand & last 4 digits are saved (PAN & CVV discarded). Instantly recalled on Profile, Cards & Pay Bills.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-[#667085] hover:text-[#0A1628]"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <CardVisual
          brand={detectedBrand}
          numberDisplay={cardNumber || '•••• •••• •••• ••••'}
          holder={cardHolder}
          expiry={cardExpiry}
          theme={cardTheme}
          nickname={cardNickname}
          compact
        />

        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="font-semibold text-[#556275]">
            {isAr ? 'ملء سريع:' : 'Test Presets:'}
          </span>
          <button
            type="button"
            onClick={() => fillTestCard('meeza')}
            data-testid="fill-test-meeza"
            className="rounded-md border border-nile-200 bg-nile-50 px-2.5 py-1 font-bold text-nile-800 hover:bg-nile-100"
          >
            Meeza (NBE)
          </button>
          <button
            type="button"
            onClick={() => fillTestCard('visa')}
            data-testid="fill-test-visa"
            className="rounded-md border border-[#DCE3EC] bg-[#F8FAFC] px-2.5 py-1 font-bold text-[#1D2939] hover:bg-[#EEF2F6]"
          >
            Visa •••• 4242
          </button>
          <button
            type="button"
            onClick={() => fillTestCard('mc')}
            data-testid="fill-test-mc"
            className="rounded-md border border-[#F2DBA1] bg-[#FDF8EA] px-2.5 py-1 font-bold text-[#8A6105]"
          >
            Mastercard •••• 4444
          </button>
        </div>

        {cardError && (
          <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3 text-xs text-[#B42318] flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{cardError}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3" autoComplete="off">
          <div>
            <label className="block text-xs font-semibold text-[#344054] mb-1">
              {isAr ? 'رقم البطاقة (16 رقم)' : 'Card Number (16 digits)'}
            </label>
            <input
              type="text"
              required
              autoComplete="off"
              value={cardNumber}
              onChange={(e) => setCardNumber(formatCardNumberInput(e.target.value))}
              placeholder="4242 4242 4242 4242"
              className="nile-input tabular-num"
              dir="ltr"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#344054] mb-1">
              {isAr ? 'الاسم على البطاقة' : 'Cardholder Name'}
            </label>
            <input
              type="text"
              required
              autoComplete="off"
              value={cardHolder}
              onChange={(e) => setCardHolder(e.target.value.toUpperCase())}
              placeholder="KARIM EL-SAYED"
              className="nile-input uppercase"
            />
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1">
                {isAr ? 'الانتهاء' : 'Expiry'}
              </label>
              <input
                type="text"
                required
                autoComplete="off"
                value={cardExpiry}
                onChange={(e) => setCardExpiry(formatExpiryInput(e.target.value))}
                placeholder="08/29"
                className="nile-input tabular-num"
                dir="ltr"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1">CVV</label>
              <input
                type="password"
                required
                autoComplete="off"
                maxLength={4}
                value={cardCvv}
                onChange={(e) => setCardCvv(e.target.value.replace(/\D/g, '').slice(0, 4))}
                placeholder="•••"
                className="nile-input tabular-num"
                dir="ltr"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1">
                {isAr ? 'اللون' : 'Style'}
              </label>
              <div className="flex items-center gap-2 pt-2">
                {(['emerald', 'obsidian', 'brass'] as CardTheme[]).map((th) => (
                  <button
                    key={th}
                    type="button"
                    onClick={() => setCardTheme(th)}
                    className={`h-6 w-6 rounded-full bg-gradient-to-br ${CARD_GRADIENTS[th]} ${
                      cardTheme === th ? 'ring-2 ring-nile-600 ring-offset-2' : ''
                    }`}
                    aria-label={th}
                  />
                ))}
              </div>
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1">
                {isAr ? 'رصيد البطاقة الافتتاحي (ج.م)' : 'Opening Card Balance (EGP)'}
              </label>
              <input
                type="text"
                required
                value={openingBalance}
                onChange={(e) => setOpeningBalance(e.target.value)}
                data-testid="card-opening-balance-input"
                placeholder="2500.00"
                className="nile-input tabular-num font-bold"
                dir="ltr"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1">
                {isAr ? 'اسم مختصر (اختياري)' : 'Nickname (Optional)'}
              </label>
              <input
                type="text"
                value={cardNickname}
                onChange={(e) => setCardNickname(e.target.value)}
                placeholder={isAr ? 'مثلاً: كارت البنك الأهلي' : 'e.g. NBE Meeza Prepaid'}
                className="nile-input"
              />
            </div>
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-semibold text-[#344054] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={setAsDefault}
              onChange={(e) => setSetAsDefault(e.target.checked)}
              className="h-4 w-4 rounded border-[#CBD4E1] accent-nile-600"
            />
            <span>{isAr ? 'اجعلها افتراضية' : 'Set as default'}</span>
          </label>

          <div className="flex gap-2 pt-1.5">
            <button
              type="submit"
              data-testid="save-card-submit"
              className="nile-btn-primary py-2.5 flex-1 text-xs"
            >
              <ShieldCheck className="h-4 w-4" />
              <span>{isAr ? 'حفظ البطاقة بأمان' : 'Save Card Securely'}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="nile-btn-secondary py-2.5 px-4 text-xs"
            >
              {cancelLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
