export function GmailIcon({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden>
      <path fill="#4285f4" d="M6 12v24a3 3 0 0 0 3 3h5V20.5L24 28l10-7.5V39h5a3 3 0 0 0 3-3V12l-3-2-15 11.2L9 10z" />
      <path fill="#34a853" d="M6 36V12l3-2 15 11.2V39h-5v-8.5L9 23v13z" opacity=".0" />
      <path fill="#ea4335" d="M6 12l3-2 15 11.2L39 10l3 2-18 13.5z" />
      <path fill="#fbbc04" d="M6 12v24h3V14.2z" />
      <path fill="#34a853" d="M42 12v24h-3V14.2z" />
    </svg>
  );
}

export function OutlookIcon({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden>
      <rect x="22" y="10" width="20" height="28" rx="2" fill="#0a64bc" />
      <rect x="24" y="14" width="16" height="5" fill="#fff" opacity=".85" />
      <rect x="24" y="21" width="16" height="5" fill="#fff" opacity=".7" />
      <rect x="24" y="28" width="16" height="5" fill="#fff" opacity=".55" />
      <rect x="4" y="6" width="26" height="36" rx="5" fill="#0f6cbd" />
      <ellipse cx="17" cy="24" rx="8" ry="9" fill="#fff" />
      <ellipse cx="17" cy="24" rx="4" ry="5" fill="#0f6cbd" />
    </svg>
  );
}

export function Spinner({ size = 22 }) {
  return <span className="spinner" style={{ width: size, height: size }} aria-label="loading" />;
}

export function MailMark({ size = 36 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden>
      <rect x="2" y="4" width="20" height="16" rx="4" fill="url(#g)" />
      <path d="M4 8l8 5 8-5" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <defs>
        <linearGradient id="g" x1="2" y1="4" x2="22" y2="20">
          <stop stopColor="#7c6cff" />
          <stop offset="1" stopColor="#4f8cff" />
        </linearGradient>
      </defs>
    </svg>
  );
}
