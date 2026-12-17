import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Clock,
  MessageSquare,
  RefreshCw,
  Smartphone,
} from 'lucide-react';
import { api, NotificationItem } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

export const NotificationsPage: React.FC = () => {
  const { session } = useAuth();
  const { locale, t } = useI18n();
  const isAr = locale === 'ar';
  const isStaff = session?.role === 'SUPPORT' || session?.role === 'ADMIN';

  const [items, setItems] = useState<NotificationItem[]>([]);
  const [channel, setChannel] = useState<string>('');
  const [status, setStatus] = useState<string>('');
  const [scope, setScope] = useState<'me' | 'all'>(isStaff ? 'all' : 'me');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listNotifications(session.accessToken, {
        channel: channel || undefined,
        status: status || undefined,
        scope,
        limit: 100,
      });
      setItems(res.notifications);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load notifications.');
    } finally {
      setLoading(false);
    }
  }, [session, channel, status, scope]);

  useEffect(() => {
    load();
  }, [load]);

  const sentCount = items.filter((i) => i.delivery_status === 'SENT').length;
  const undeliveredCount = items.filter((i) => i.delivery_status === 'UNDELIVERED').length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
            {isAr ? 'مركز الإشعارات وإيصالات SMS / Push' : 'Notifications & Receipt Outbox'}
          </h1>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'إشعارات ثنائية اللغة تُرسل عبر Observer و Redis Streams مع سياسة 3 محاولات إعادة قبل UNDELIVERED (US-22 / US-23 / US-40).'
              : 'Bilingual SMS & Push receipts dispatched via Observer & Redis Streams with 3-retry resilience (US-22 / US-23 / US-40).'}
          </p>
        </div>
        <button onClick={load} className="nile-btn-secondary py-2 px-3.5 text-xs">
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>{t.customer.refreshBtn}</span>
        </button>
      </div>

      {/* KPI Summary */}
      <div className="grid grid-cols-3 gap-4">
        <div className="nile-card p-4">
          <div className="text-xs text-[#667085]">{isAr ? 'إجمالي السجلات' : 'Total Logged'}</div>
          <div className="tabular-num text-2xl font-extrabold text-[#0A1628] mt-1">
            {items.length}
          </div>
        </div>
        <div className="nile-card p-4 border-s-4 border-s-nile-600">
          <div className="text-xs text-[#667085]">SENT</div>
          <div className="tabular-num text-2xl font-extrabold text-nile-700 mt-1">{sentCount}</div>
        </div>
        <div className="nile-card p-4 border-s-4 border-s-[#D92D20]">
          <div className="text-xs text-[#667085]">UNDELIVERED (HC #5)</div>
          <div className="tabular-num text-2xl font-extrabold text-[#B42318] mt-1">
            {undeliveredCount}
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="nile-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {['', 'SMS', 'PUSH', 'EMAIL'].map((ch) => (
            <button
              key={ch || 'ALL'}
              onClick={() => setChannel(ch)}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-bold ${
                channel === ch
                  ? 'bg-obsidian-900 text-white'
                  : 'bg-[#F4F6F9] text-[#475467] hover:bg-[#E4E8EE]'
              }`}
            >
              {ch || (isAr ? 'كل القنوات' : 'All Channels')}
            </button>
          ))}
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="nile-input py-1.5 text-xs w-auto"
          >
            <option value="">{isAr ? 'كل الحالات' : 'All Statuses'}</option>
            <option value="SENT">SENT</option>
            <option value="UNDELIVERED">UNDELIVERED</option>
            <option value="PENDING">PENDING</option>
          </select>
        </div>

        {isStaff && (
          <div className="inline-flex rounded-lg border border-[#E4E8EE] bg-[#F4F6F9] p-0.5 text-xs">
            <button
              onClick={() => setScope('me')}
              className={`rounded-md px-3 py-1 font-bold ${
                scope === 'me' ? 'bg-white text-[#0A1628]' : 'text-[#667085]'
              }`}
            >
              {isAr ? 'إشعاراتي' : 'My Alerts'}
            </button>
            <button
              onClick={() => setScope('all')}
              className={`rounded-md px-3 py-1 font-bold ${
                scope === 'all' ? 'bg-white text-[#0A1628]' : 'text-[#667085]'
              }`}
            >
              {isAr ? 'كل المنصة' : 'All Platform'}
            </button>
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="nile-card p-4 border-s-4 border-s-[#D92D20] text-xs font-semibold text-[#B42318] flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Feed */}
      {items.length === 0 ? (
        <div className="nile-card p-12 text-center space-y-2 text-xs text-[#667085]">
          <Bell className="h-7 w-7 mx-auto opacity-40" />
          <p>
            {channel === 'EMAIL'
              ? isAr
                ? 'فلتر البريد الإلكتروني جاهز كـ extension point (لم يُفعَّل EmailNotificationObserver بعد). يتم إرسال إشعارات SMS و Push فعلياً حالياً.'
                : 'No email notifications logged yet — the EMAIL filter is ready as an Observer extension point; SMS & Push are currently dispatched live.'
              : isAr
                ? 'لا توجد إشعارات مسجلة بعد. ادفع فاتورة ليصلك إشعار SMS و Push تلقائياً.'
                : 'No notifications recorded yet. Complete or attempt a payment to generate SMS & Push receipts.'}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((n) => {
            const isSent = n.delivery_status === 'SENT';
            const isFail = n.delivery_status === 'UNDELIVERED';
            return (
              <div
                key={n.id}
                className="nile-card p-5 flex flex-col sm:flex-row sm:items-start justify-between gap-4"
              >
                <div className="flex items-start gap-3.5 min-w-0">
                  <div
                    className={`h-10 w-10 rounded-xl border flex items-center justify-center shrink-0 ${
                      n.channel === 'SMS'
                        ? 'bg-nile-50 border-nile-200 text-nile-700'
                        : 'bg-[#F0F7FF] border-[#BAE0FD] text-[#0369A1]'
                    }`}
                  >
                    {n.channel === 'SMS' ? (
                      <MessageSquare className="h-4 w-4" />
                    ) : (
                      <Smartphone className="h-4 w-4" />
                    )}
                  </div>
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-extrabold text-[#0A1628]">
                        {n.channel}
                      </span>
                      <span className="font-mono text-[11px] text-[#667085]">{n.template_code}</span>
                      {n.payment_reference && (
                        <span className="rounded bg-[#F3F5F8] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#344054]">
                          {n.payment_reference}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[#1D2939] leading-relaxed">{n.rendered_message}</p>
                    <div className="text-[11px] font-mono text-[#667085]">
                      To: {n.recipient_address} · {new Date(n.created_at).toLocaleString()}
                    </div>
                    {n.last_error && (
                      <div className="text-[11px] text-[#B42318] font-mono mt-1">
                        Error: {n.last_error}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-bold ${
                      isSent
                        ? 'bg-[#ECF7F3] border-[#B8E5D4] text-[#08573E]'
                        : isFail
                          ? 'bg-[#FEF3F2] border-[#FECDCA] text-[#B42318]'
                          : 'bg-[#FDF8EA] border-[#F2DBA1] text-[#9A6E09]'
                    }`}
                  >
                    {isSent ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : isFail ? (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    ) : (
                      <Clock className="h-3.5 w-3.5" />
                    )}
                    {n.delivery_status} (×{n.attempt_count})
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
