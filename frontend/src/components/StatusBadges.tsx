import React from 'react';
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  XCircle,
  RotateCcw,
  ShieldCheck,
  ShieldAlert,
  Lock,
  Send,
} from 'lucide-react';

const PAYMENT_STATUS_STYLES: Record<
  string,
  { bg: string; text: string; border: string; icon: React.ReactNode }
> = {
  Completed: {
    bg: 'bg-[#ECF7F3]',
    text: 'text-[#08573E]',
    border: 'border-[#B8E5D4]',
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  Refunded: {
    bg: 'bg-[#EEF4FF]',
    text: 'text-[#1D4ED8]',
    border: 'border-[#C7DBFF]',
    icon: <RotateCcw className="h-3.5 w-3.5" />,
  },
  Unknown: {
    bg: 'bg-[#FDF8EA]',
    text: 'text-[#9A6E09]',
    border: 'border-[#F2DBA1]',
    icon: <Clock className="h-3.5 w-3.5" />,
  },
  SentToBiller: {
    bg: 'bg-[#F0F7FF]',
    text: 'text-[#0369A1]',
    border: 'border-[#BAE0FD]',
    icon: <Send className="h-3.5 w-3.5" />,
  },
  FundsHeld: {
    bg: 'bg-[#F5F3FF]',
    text: 'text-[#5B21B6]',
    border: 'border-[#DDD6FE]',
    icon: <Lock className="h-3.5 w-3.5" />,
  },
  Failed: {
    bg: 'bg-[#FEF3F2]',
    text: 'text-[#B42318]',
    border: 'border-[#FECDCA]',
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
  Rejected: {
    bg: 'bg-[#FEF3F2]',
    text: 'text-[#912018]',
    border: 'border-[#FECDCA]',
    icon: <AlertTriangle className="h-3.5 w-3.5" />,
  },
  Initiated: {
    bg: 'bg-[#F3F5F8]',
    text: 'text-[#475467]',
    border: 'border-[#D7DEE8]',
    icon: <Clock className="h-3.5 w-3.5" />,
  },
};

export const PaymentStatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const cfg = PAYMENT_STATUS_STYLES[status] ?? {
    bg: 'bg-[#F3F5F8]',
    text: 'text-[#475467]',
    border: 'border-[#D7DEE8]',
    icon: <Clock className="h-3.5 w-3.5" />,
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-tight ${cfg.bg} ${cfg.text} ${cfg.border}`}
    >
      {cfg.icon}
      <span>{status}</span>
    </span>
  );
};

export const KycBadge: React.FC<{ level: string }> = ({ level }) => {
  const verified = level === 'VERIFIED';
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        verified
          ? 'border-[#B8E5D4] bg-[#ECF7F3] text-[#08573E]'
          : 'border-[#F2DBA1] bg-[#FDF8EA] text-[#9A6E09]'
      }`}
    >
      {verified ? <ShieldCheck className="h-3.5 w-3.5" /> : <ShieldAlert className="h-3.5 w-3.5" />}
      {level}
    </span>
  );
};

export const AccountStatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const active = status === 'ACTIVE';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        active
          ? 'border-[#B8E5D4] bg-[#ECF7F3] text-[#08573E]'
          : 'border-[#FECDCA] bg-[#FEF3F2] text-[#B42318]'
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${active ? 'bg-nile-600' : 'bg-[#D92D20]'}`} />
      {status}
    </span>
  );
};

export const ProtocolBadge: React.FC<{ protocol: string; version?: string }> = ({
  protocol,
  version,
}) => {
  const isV2 = version?.toLowerCase() === 'v2';
  return (
    <div className="inline-flex items-center gap-1.5">
      <span className="rounded-md border border-[#DCE2EB] bg-[#F5F7FA] px-2 py-0.5 font-mono text-[11px] font-medium text-[#344054]">
        {protocol}
      </span>
      {version && (
        <span
          className={`rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold ${
            isV2
              ? 'border-[#E6C56B] bg-[#FDF8EA] text-[#8A6105]'
              : 'border-[#D0D5DD] bg-white text-[#475467]'
          }`}
        >
          {version.toUpperCase()}
        </span>
      )}
    </div>
  );
};

export const NileLogoMark: React.FC<{ className?: string }> = ({ className = 'h-8 w-8' }) => (
  <svg
    viewBox="0 0 36 36"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    <rect width="36" height="36" rx="9" fill="#0B6E4F" />
    <path
      d="M10 24V12H18.5C21.5376 12 24 14.2386 24 17C24 19.7614 21.5376 22 18.5 22H14.5"
      stroke="#FFFFFF"
      strokeWidth="2.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <path
      d="M16 17H26"
      stroke="#E8BD4B"
      strokeWidth="2.4"
      strokeLinecap="round"
    />
    <circle cx="25.5" cy="24" r="2.2" fill="#E8BD4B" />
  </svg>
);
