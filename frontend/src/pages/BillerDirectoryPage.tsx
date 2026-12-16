import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  ExternalLink,
  RefreshCw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { api, BillerItem } from '../api/client';
import { RouteKey } from '../components/AppShell';
import { ProtocolBadge } from '../components/StatusBadges';
import { billerFeeHint, billerIcon, formatFieldLabel } from '../components/uiHelpers';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

interface BillerDirectoryPageProps {
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
}

const CATEGORIES = ['ALL', 'ELECTRICITY', 'WATER', 'MOBILE', 'INTERNET', 'GAS'];

export const BillerDirectoryPage: React.FC<BillerDirectoryPageProps> = ({ onNavigate }) => {
  const { session } = useAuth();
  const { locale, dir } = useI18n();
  const isAr = locale === 'ar';
  const ArrowIcon = dir === 'rtl' ? ArrowLeft : ArrowRight;

  const [billers, setBillers] = useState<BillerItem[]>([]);
  const [health, setHealth] = useState<Record<string, string>>({});
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('ALL');
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [cat, bh] = await Promise.all([
        session
          ? api.listBillers(session.accessToken).catch(() => api.publicCatalog())
          : api.publicCatalog(),
        api.billersHealth().catch(() => ({ app: 'unknown', billers: {} })),
      ]);
      setBillers(cat.billers ?? []);
      setHealth(bh.billers ?? {});
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.accessToken]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return billers.filter((b) => {
      if (category !== 'ALL' && b.category.toUpperCase() !== category) return false;
      if (!q) return true;
      return (
        b.name.toLowerCase().includes(q) ||
        b.code.toLowerCase().includes(q) ||
        b.category.toLowerCase().includes(q) ||
        b.protocol_type.toLowerCase().includes(q)
      );
    });
  }, [billers, search, category]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {isAr ? 'دليل شركات المرافق والخدمات' : 'Utility Biller Directory'}
          </h1>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'استعرض الشركات النشطة، الحقول المطلوبة، الرسوم، وحالة الاتصال الحية قبل الدفع (US-07 / US-39).'
              : 'Browse active billers, required input schemas, fee rules, and live reachability before paying (US-07 / US-39).'}
          </p>
        </div>
        <button onClick={load} className="nile-btn-secondary py-2 px-3.5 text-xs">
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>{isAr ? 'تحديث الحالة' : 'Refresh Health'}</span>
        </button>
      </div>

      {/* Search & Category Filter */}
      <div className="nile-card p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="h-4 w-4 text-[#8A96A8] absolute top-3 start-3.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={
              isAr ? 'ابحث باسم الشركة (ElectroCo, AquaCo...)' : 'Search biller by name, code, or protocol...'
            }
            className="nile-input ps-10 text-xs"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategory(cat)}
              className={`rounded-lg px-3 py-1.5 text-[11px] font-bold transition-colors ${
                category === cat
                  ? 'bg-obsidian-900 text-white'
                  : 'bg-[#F4F6F9] text-[#475467] hover:bg-[#E4E8EE]'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Biller Cards */}
      {loading ? (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="nile-card h-64 animate-pulse" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="nile-card p-12 text-center space-y-2 text-xs text-[#667085]">
          <Building2 className="h-8 w-8 mx-auto opacity-40" />
          <p>{isAr ? 'لا توجد شركات مطابقة لبحثك.' : 'No billers match your filter.'}</p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filtered.map((b) => {
            const svc = b.services[0];
            const st = health[b.code] || 'up';
            const isUp = st === 'up' || st === 'batch_ready';
            const fields = Object.entries(svc?.required_input_fields ?? {});
            return (
              <div
                key={b.id}
                className="nile-card-interactive p-6 flex flex-col justify-between gap-5"
              >
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="h-11 w-11 rounded-xl border border-[#E4E8EE] bg-[#F7F8FA] flex items-center justify-center">
                      {billerIcon(b.category, 'h-5 w-5')}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                          isUp
                            ? 'bg-nile-50 text-nile-700 border border-nile-200'
                            : 'bg-[#FEF3F2] text-[#B42318] border border-[#FECDCA]'
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            isUp ? 'bg-nile-600' : 'bg-[#D92D20]'
                          }`}
                        />
                        {st}
                      </span>
                    </div>
                  </div>

                  <div>
                    <h2 className="text-base font-bold text-[#0A1628]">{b.name}</h2>
                    <div className="text-xs text-[#667085] mt-0.5">
                      {svc?.display_name ?? b.category} ·{' '}
                      <span className="font-mono">{b.code}</span>
                    </div>
                  </div>

                  <ProtocolBadge protocol={b.protocol_type} version={b.active_api_version} />

                  <div className="space-y-2 rounded-xl bg-[#FAFBFD] border border-[#EDF1F5] p-3.5 text-xs">
                    <div className="flex justify-between">
                      <span className="text-[#667085]">{isAr ? 'الرسوم' : 'Fee Rule'}</span>
                      <span className="font-semibold text-nile-700">
                        {billerFeeHint(b.category, locale)}
                      </span>
                    </div>
                    {svc && (
                      <div className="flex justify-between">
                        <span className="text-[#667085]">{isAr ? 'الحد المسموح' : 'Amount Range'}</span>
                        <span className="tabular-num font-semibold text-[#0A1628]">
                          {svc.min_amount} – {svc.max_amount} EGP
                        </span>
                      </div>
                    )}
                    <div className="flex justify-between gap-2">
                      <span className="text-[#667085]">{isAr ? 'الحقل المطلوب' : 'Required Input'}</span>
                      <span className="font-mono text-[11px] font-semibold text-[#0A1628] truncate">
                        {fields.map(([k, m]) => m.label || formatFieldLabel(k)).join(', ') || '—'}
                      </span>
                    </div>
                  </div>
                </div>

                <button
                  onClick={() =>
                    session
                      ? onNavigate(session.role === 'AGENT' ? 'agent' : 'pay', { biller: b.code })
                      : onNavigate('auth', { next: 'pay' })
                  }
                  className="w-full nile-btn-primary py-2.5 text-xs"
                >
                  <span>{isAr ? `دفع فاتورة ${b.code}` : `Pay ${b.code} Now`}</span>
                  <ArrowIcon className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      )}

      {/* Fee Schedule + SEO Discovery (US-16 / US-39) */}
      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 nile-card p-6 space-y-3">
          <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
            <ShieldCheck className="h-4 w-4 text-nile-600" />
            <span>
              {isAr ? 'جدول الرسوم الرسمي (Section 2.6)' : 'Official Fee Schedule (Section 2.6)'}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b border-[#E4E8EE] text-[#556275]">
                <tr>
                  <th className="py-2 text-start font-semibold">{isAr ? 'الفئة' : 'Category'}</th>
                  <th className="py-2 text-start font-semibold">{isAr ? 'الاستراتيجية' : 'Strategy Pattern'}</th>
                  <th className="py-2 text-end font-semibold">{isAr ? 'القيمة' : 'Rate'}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDF1F5]">
                <tr>
                  <td className="py-2.5 font-semibold text-[#0A1628]">Electricity &amp; Water</td>
                  <td className="py-2.5 font-mono text-[11px] text-[#556275]">FixedFeeStrategy</td>
                  <td className="py-2.5 text-end tabular-num font-bold text-nile-700">2.50 EGP</td>
                </tr>
                <tr>
                  <td className="py-2.5 font-semibold text-[#0A1628]">Mobile Top-Up</td>
                  <td className="py-2.5 font-mono text-[11px] text-[#556275]">PercentageMinFeeStrategy</td>
                  <td className="py-2.5 text-end tabular-num font-bold text-nile-700">
                    1.5% (min 1.00 EGP)
                  </td>
                </tr>
                <tr>
                  <td className="py-2.5 font-semibold text-[#0A1628]">Home Internet</td>
                  <td className="py-2.5 font-mono text-[11px] text-[#556275]">TieredFeeStrategy</td>
                  <td className="py-2.5 text-end tabular-num font-bold text-nile-700">
                    2.00 (≤200) / 4.00 (&gt;200)
                  </td>
                </tr>
                <tr>
                  <td className="py-2.5 font-semibold text-[#0A1628]">Active Promo Window</td>
                  <td className="py-2.5 font-mono text-[11px] text-[#556275]">
                    PromotionalZeroFeeDecorator
                  </td>
                  <td className="py-2.5 text-end tabular-num font-bold text-brass-600">0.00 EGP</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div className="lg:col-span-5 nile-card p-6 bg-[#FAFBFD] space-y-3">
          <div className="text-sm font-bold text-[#0A1628]">
            {isAr ? 'روابط الاكتشاف العام و SEO (US-39)' : 'Semantic SEO & API Discovery (US-39)'}
          </div>
          <p className="text-xs text-[#556275] leading-relaxed">
            {isAr
              ? 'الكتالوج العام يدعم JSON-LD (schema.org/PaymentService) مع ETag، بينما جميع مسارات /api/v1/* الخاصة تحمل X-Robots-Tag: noindex, nofollow.'
              : 'Public catalog serves schema.org/PaymentService JSON-LD with ETag caching while all private /api/v1/* routes emit X-Robots-Tag: noindex, nofollow.'}
          </p>
          <div className="grid grid-cols-2 gap-2 pt-1 text-xs font-mono">
            {[
              { href: '/catalog', label: '/catalog' },
              { href: '/sitemap.xml', label: '/sitemap.xml' },
              { href: '/robots.txt', label: '/robots.txt' },
              { href: '/docs', label: '/docs (OpenAPI)' },
            ].map((lnk) => (
              <a
                key={lnk.href}
                href={lnk.href}
                target="_blank"
                rel="noreferrer"
                className="nile-btn-secondary py-2 px-3 text-[11px] justify-between"
              >
                <span>{lnk.label}</span>
                <ExternalLink className="h-3 w-3 opacity-60" />
              </a>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
