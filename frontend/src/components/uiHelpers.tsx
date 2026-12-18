import { CreditCard, Droplets, Flame, Layers, Smartphone, Wifi, Zap } from 'lucide-react';
import { PaymentListItem } from '../api/client';

export function billerIcon(cat: string, className = 'h-4 w-4') {
  switch (cat.toUpperCase()) {
    case 'ELECTRICITY':
      return <Zap className={`${className} text-brass-600`} />;
    case 'WATER':
      return <Droplets className={`${className} text-[#0284C7]`} />;
    case 'MOBILE':
      return <Smartphone className={`${className} text-nile-600`} />;
    case 'INTERNET':
      return <Wifi className={`${className} text-[#4F46E5]`} />;
    case 'GAS':
      return <Flame className={`${className} text-[#EA580C]`} />;
    default:
      return <CreditCard className={`${className} text-[#475467]`} />;
  }
}

export function billerCategoryFallbackIcon(className = 'h-4 w-4') {
  return <Layers className={`${className} text-[#475467]`} />;
}

export function billerDefaultInput(code: string): {
  inputs: Record<string, string>;
  amount: string;
} {
  switch (code.toUpperCase()) {
    case 'ELECTROCO':
      return { inputs: { meter_number: '123456789' }, amount: '350.00' };
    case 'AQUACO':
      return { inputs: { account_number: 'WATER-001' }, amount: '120.00' };
    case 'TOPUPNET':
      return { inputs: { phone_number: '+201012345678' }, amount: '100.00' };
    case 'NETCO':
      return { inputs: { subscriber_id: 'NET-CAIRO-99' }, amount: '200.00' };
    default:
      return { inputs: {}, amount: '100.00' };
  }
}

export function billerFeeHint(category: string, locale: 'en' | 'ar'): string {
  switch (category.toUpperCase()) {
    case 'ELECTRICITY':
    case 'WATER':
      return locale === 'ar' ? 'رسوم ثابتة 2.50 ج.م' : '2.50 EGP flat fee';
    case 'MOBILE':
      return locale === 'ar' ? '1.5% (بحد أدنى 1.00 ج.م)' : '1.5% (min 1.00 EGP)';
    case 'INTERNET':
      return locale === 'ar' ? '2.00 ج.م (≤200) / 4.00 ج.م (>200)' : '2.00 EGP (≤200) / 4.00 (>200)';
    default:
      return locale === 'ar' ? 'تحسب تلقائياً من الخادم' : 'Server-calculated Decimal fee';
  }
}

export function formatFieldLabel(key: string): string {
  return key
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

export function cleanDisplayName(name?: string, fallback = ''): string {
  if (!name) return fallback;
  const cleaned = name.replace(/\([^)]*\)/g, '').trim();
  return cleaned || fallback;
}

export function getInitials(name?: string, fallback = 'PL'): string {
  if (!name) return fallback;
  const cleaned = name.replace(/\([^)]*\)/g, '').trim();
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length === 0) return fallback;
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function formatMoney(val: string | number | undefined): string {
  const num = typeof val === 'number' ? val : parseFloat(val ?? '0');
  if (!Number.isFinite(num)) return '0.00';
  return num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Exact integer-piaster conversion to avoid IEEE-754 drift in UI shortfall math. */
export function toPiasters(val: string | number | undefined): number {
  const raw = String(val ?? '0').trim().replace(/,/g, '');
  if (!/^-?\d+(\.\d+)?$/.test(raw)) return 0;
  const neg = raw.startsWith('-');
  const [whole, frac = ''] = (neg ? raw.slice(1) : raw).split('.');
  const cents = parseInt(frac.padEnd(2, '0').slice(0, 2), 10) || 0;
  const third = frac.length > 2 && parseInt(frac[2], 10) >= 5 ? 1 : 0;
  const total = (parseInt(whole, 10) || 0) * 100 + cents + third;
  return neg ? -total : total;
}

export function fromPiasters(piasters: number): string {
  const safe = Math.max(0, Math.round(piasters));
  const whole = Math.floor(safe / 100);
  const cents = String(safe % 100).padStart(2, '0');
  return `${whole}.${cents}`;
}

/** Client-side estimate mirroring default Section 2.6 rules (server remains authoritative). */
export function estimateServiceFeePiasters(category: string, billPiasters: number): number {
  if (billPiasters <= 0) return 0;
  switch (category.toUpperCase()) {
    case 'ELECTRICITY':
    case 'WATER':
      return 250;
    case 'MOBILE': {
      // 1.5% ROUND_HALF_UP, minimum 1.00 EGP
      const pct = Math.floor((billPiasters * 15 + 500) / 1000);
      return Math.max(100, pct);
    }
    case 'INTERNET':
      return billPiasters <= 20000 ? 200 : 400;
    default:
      return 250;
  }
}

export function computeDailyUsedEgp(payments: PaymentListItem[]): number {
  const today = new Date().toISOString().slice(0, 10);
  const counted = new Set(['Completed', 'FundsHeld', 'SentToBiller', 'Unknown']);
  return payments.reduce((sum, p) => {
    if (counted.has(p.status) && p.created_at.slice(0, 10) === today) {
      return sum + (parseFloat(p.bill_amount) || 0);
    }
    return sum;
  }, 0);
}

export function exportRowsToCsv(filename: string, headers: string[], rows: Array<Array<string | number | null | undefined>>) {
  const escape = (v: string | number | null | undefined) => {
    const s = String(v ?? '');
    const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
    return `"${safe.replace(/"/g, '""')}"`;
  };
  const csv = [headers.map(escape).join(','), ...rows.map((r) => r.map(escape).join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

// PCI-Safe Tokenized Sandbox Cards (ONLY brand + last 4 digits stored locally — never full PAN or CVV!)
export type CardBrand = 'MEEZA' | 'VISA' | 'MASTERCARD';
export type CardTheme = 'emerald' | 'obsidian' | 'brass';

export const CARD_GRADIENTS: Record<CardTheme, string> = {
  emerald: 'from-[#064230] via-[#0B6E4F] to-[#0E8A63]',
  obsidian: 'from-[#09111E] via-[#15243D] to-[#1F3456]',
  brass: 'from-[#3B2A07] via-[#7A5607] to-[#B47E10]',
};

export const CARDS_UPDATED_EVENT = 'paylink:cards-updated';

export const DEFAULT_CARD_OPENING_BALANCES_PIASTERS: Record<CardBrand, number> = {
  MEEZA: 250000, // 2,500.00 EGP
  VISA: 500000, // 5,000.00 EGP
  MASTERCARD: 150000, // 1,500.00 EGP
};

export function defaultOpeningBalanceForBrand(brand: CardBrand): number {
  return DEFAULT_CARD_OPENING_BALANCES_PIASTERS[brand] ?? 250000;
}

export interface SavedCard {
  id: string;
  brand: CardBrand;
  last4: string;
  holderName: string;
  expiry: string; // MM/YY
  nickname: string;
  theme: CardTheme;
  isDefault: boolean;
  addedAt: string;
  /** Per-card sandbox balance in exact integer piasters (zero floats). */
  balancePiasters: number;
}

export function detectCardBrand(digits: string): CardBrand {
  const clean = digits.replace(/\D/g, '');
  if (/^(507803|507808|507809|507810|5078)/.test(clean)) return 'MEEZA';
  if (/^(5[1-5]|222[1-9]|22[3-9]|2[3-6]|27[01]|2720)/.test(clean)) return 'MASTERCARD';
  return 'VISA';
}

export function luhnCheck(numStr: string): boolean {
  const digits = numStr.replace(/\D/g, '');
  if (digits.length < 13 || digits.length > 19) return false;
  let sum = 0;
  let alt = false;
  for (let i = digits.length - 1; i >= 0; i--) {
    let n = parseInt(digits[i], 10);
    if (alt) {
      n *= 2;
      if (n > 9) n -= 9;
    }
    sum += n;
    alt = !alt;
  }
  return sum % 10 === 0;
}

export function getSavedCards(userId: string): SavedCard[] {
  try {
    const raw = localStorage.getItem(`paylink_cards_${userId}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as Array<Partial<SavedCard> & Record<string, unknown>>;
    if (!Array.isArray(parsed)) return [];
    let migrated = false;
    const normalized: SavedCard[] = parsed.map((c) => {
      const brand: CardBrand =
        c.brand === 'VISA' || c.brand === 'MASTERCARD' || c.brand === 'MEEZA' ? c.brand : 'MEEZA';
      const hasValidBal =
        typeof c.balancePiasters === 'number' &&
        Number.isFinite(c.balancePiasters) &&
        c.balancePiasters >= 0;
      const balancePiasters = hasValidBal
        ? Math.round(c.balancePiasters as number)
        : defaultOpeningBalanceForBrand(brand);
      if (!hasValidBal) migrated = true;
      return {
        id: String(c.id ?? ''),
        brand,
        last4: String(c.last4 ?? '0000'),
        holderName: String(c.holderName ?? 'PAYLINK MEMBER'),
        expiry: String(c.expiry ?? '08/29'),
        nickname: String(c.nickname ?? `${brand} Card`),
        theme:
          c.theme === 'emerald' || c.theme === 'obsidian' || c.theme === 'brass'
            ? c.theme
            : 'emerald',
        isDefault: Boolean(c.isDefault),
        addedAt: String(c.addedAt ?? new Date().toISOString()),
        balancePiasters,
      };
    });
    if (migrated) {
      localStorage.setItem(`paylink_cards_${userId}`, JSON.stringify(normalized));
    }
    return normalized;
  } catch {
    return [];
  }
}

export function saveCards(userId: string, cards: SavedCard[]): void {
  localStorage.setItem(`paylink_cards_${userId}`, JSON.stringify(cards));
  window.dispatchEvent(new CustomEvent(CARDS_UPDATED_EVENT, { detail: { userId } }));
}

export function sumCardsBalancePiasters(cards: SavedCard[]): number {
  return cards.reduce((sum, c) => sum + Math.max(0, Math.round(c.balancePiasters || 0)), 0);
}

export function computeTotalBalancePiasters(
  walletAvailableBalance: string | number | undefined,
  cards: SavedCard[]
): number {
  return Math.max(0, toPiasters(walletAvailableBalance)) + sumCardsBalancePiasters(cards);
}

function readAppliedCardTxKeys(userId: string): string[] {
  try {
    const raw = localStorage.getItem(`paylink_card_tx_${userId}`);
    const parsed = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    return [];
  }
}

function recordAppliedCardTxKey(userId: string, txKey: string): void {
  const keys = readAppliedCardTxKeys(userId);
  if (keys.includes(txKey)) return;
  const next = [...keys.slice(-249), txKey];
  localStorage.setItem(`paylink_card_tx_${userId}`, JSON.stringify(next));
}

export function debitCardBalance(
  userId: string,
  cardId: string,
  amountPiasters: number,
  txKey?: string
): { ok: boolean; reason?: 'NOT_FOUND' | 'INSUFFICIENT_FUNDS'; cards: SavedCard[]; debited: boolean } {
  const cards = getSavedCards(userId);
  const idx = cards.findIndex((c) => c.id === cardId);
  if (idx < 0) return { ok: false, reason: 'NOT_FOUND', cards, debited: false };

  const cleanAmount = Math.max(0, Math.round(amountPiasters));
  if (txKey && readAppliedCardTxKeys(userId).includes(txKey)) {
    return { ok: true, cards, debited: false };
  }
  if (cleanAmount <= 0) {
    return { ok: true, cards, debited: false };
  }
  if (cards[idx].balancePiasters < cleanAmount) {
    return { ok: false, reason: 'INSUFFICIENT_FUNDS', cards, debited: false };
  }

  const next = cards.map((c, i) =>
    i === idx ? { ...c, balancePiasters: c.balancePiasters - cleanAmount } : c
  );
  if (txKey) recordAppliedCardTxKey(userId, txKey);
  saveCards(userId, next);
  return { ok: true, cards: next, debited: true };
}

export function creditCardBalance(
  userId: string,
  cardId: string,
  amountPiasters: number,
  txKey?: string
): { ok: boolean; cards: SavedCard[]; credited: boolean } {
  const cards = getSavedCards(userId);
  const idx = cards.findIndex((c) => c.id === cardId);
  if (idx < 0) return { ok: false, cards, credited: false };

  const cleanAmount = Math.max(0, Math.round(amountPiasters));
  if (txKey && readAppliedCardTxKeys(userId).includes(txKey)) {
    return { ok: true, cards, credited: false };
  }
  if (cleanAmount <= 0) {
    return { ok: true, cards, credited: false };
  }

  const next = cards.map((c, i) =>
    i === idx ? { ...c, balancePiasters: c.balancePiasters + cleanAmount } : c
  );
  if (txKey) recordAppliedCardTxKey(userId, txKey);
  saveCards(userId, next);
  return { ok: true, cards: next, credited: true };
}

export function subscribeSavedCards(onChange: () => void): () => void {
  const handleCustom = () => onChange();
  const handleStorage = (e: StorageEvent) => {
    if (!e.key || e.key.startsWith('paylink_cards_')) onChange();
  };
  window.addEventListener(CARDS_UPDATED_EVENT, handleCustom);
  window.addEventListener('storage', handleStorage);
  return () => {
    window.removeEventListener(CARDS_UPDATED_EVENT, handleCustom);
    window.removeEventListener('storage', handleStorage);
  };
}

// Saved favorite utility meters/accounts per user
export interface SavedMeter {
  id: string;
  label: string;
  billerCode: string;
  inputs: Record<string, string>;
}

export function getSavedMeters(userId: string): SavedMeter[] {
  try {
    const raw = localStorage.getItem(`paylink_meters_${userId}`);
    return raw ? (JSON.parse(raw) as SavedMeter[]) : [];
  } catch {
    return [];
  }
}

export function saveMeters(userId: string, meters: SavedMeter[]): void {
  localStorage.setItem(`paylink_meters_${userId}`, JSON.stringify(meters));
}
