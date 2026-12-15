export function IconoDocumentoSubir({ size = 40 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
      <path
        d="M11 6h12l8 8v20a2 2 0 0 1-2 2H11a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z"
        stroke="#9aa9bc"
        strokeWidth="1.8"
      />
      <path d="M23 6v8h8" stroke="#9aa9bc" strokeWidth="1.8" />
      <path d="M14 19h8M14 24h6" stroke="#9aa9bc" strokeWidth="1.8" strokeLinecap="round" />
      <path
        d="M28 24v9m0 0-3.5-3.5M28 33l3.5-3.5"
        stroke="#f2a93b"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconoEncuadre() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <path d="M3 8V4h4M21 4h4v4M25 20v4h-4M7 24H3v-4" stroke="#f2a93b" strokeWidth="1.8" />
      <rect x="8" y="6" width="12" height="16" rx="1" stroke="#cbd5e1" strokeWidth="1.4" />
    </svg>
  );
}

export function IconoLuz() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <circle cx="14" cy="11" r="4.2" stroke="#f2a93b" strokeWidth="1.7" />
      <path
        d="M14 3.5V5M14 17v1.5M6.5 11H8M20 11h1.5M8.7 5.7l1.1 1.1M18.2 15.2l1.1 1.1M19.3 5.7l-1.1 1.1M9.8 15.2l-1.1 1.1"
        stroke="#f2a93b"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <rect x="7" y="19" width="14" height="5" rx="1" stroke="#cbd5e1" strokeWidth="1.4" />
    </svg>
  );
}

export function IconoParalelo() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <path d="M14 4v9m0 0-3-3m3 3 3-3" stroke="#f2a93b" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M4 19l10-4.5L24 19l-10 4.5L4 19Z" stroke="#cbd5e1" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  );
}

export function IconoCheckVerde({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <circle cx="9" cy="9" r="8" fill="#62c49b" />
      <path
        d="M5.5 9.2 7.8 11.5 12.6 6.7"
        stroke="#13221c"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconoErrorCoral({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <rect x="1" y="1" width="16" height="16" rx="3" fill="#e86b5a" />
      <path
        d="M6 6l6 6M12 6l-6 6"
        stroke="#ffffff"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function IconoAdvertenciaAmbar({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path d="M9 2 16.5 15.5h-15L9 2Z" fill="#f2a93b" />
      <path d="M9 7v4M9 13.3v.5" stroke="#141d28" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function IconoNavSubir({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 7.5A2.5 2.5 0 0 1 6.5 5h2l1.2-1.5h4.6L15.5 5h2A2.5 2.5 0 0 1 20 7.5v10a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5v-10Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="12.5" r="3.4" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}

export function IconoNavRevisar({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M6 4h9l4 4v11a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 19V5.5A1.5 1.5 0 0 1 6.5 4Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M9 13.5 11.2 15.7 15.5 11"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconoNavHistorial({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4.5 7h15M4.5 12h15M4.5 17h10"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function IconoNavMetricas({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M5 19V13M10 19V7M15 19V11M20 19V5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}
