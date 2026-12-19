const P = { fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round" };

const ICONS = {
  pile: (
    <>
      <rect x="4" y="12" width="16" height="9" rx="2" {...P} />
      <rect x="7" y="5" width="10" height="7" rx="2" {...P} />
      <path d="M12 5v16" {...P} />
    </>
  ),
  add: (
    <>
      <circle cx="12" cy="12" r="9" {...P} />
      <path d="M12 8v8M8 12h8" {...P} />
    </>
  ),
  calendar: (
    <>
      <rect x="4" y="5" width="16" height="15" rx="2" {...P} />
      <path d="M4 10h16M9 3v4M15 3v4" {...P} />
    </>
  ),
  didi: (
    <>
      <path d="M5 17V7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H9l-4 3z" {...P} />
      <path d="M12 8v4M10 10.5a2 2 0 0 0 4 0" {...P} />
    </>
  ),
  ghar: (
    <>
      <path d="M4 11l8-6 8 6v9H4z" {...P} />
      <path d="M10 20v-5h4v5" {...P} />
    </>
  ),
  mic: (
    <>
      <rect x="9" y="3" width="6" height="11" rx="3" {...P} />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" {...P} />
    </>
  ),
  stop: <rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor" />,
  send: <path d="M4 12l16-8-6 16-3-6z" {...P} />,
  camera: (
    <>
      <path d="M4 8h3l2-3h6l2 3h3v11H4z" {...P} />
      <circle cx="12" cy="13" r="3.5" {...P} />
    </>
  ),
  upload: (
    <>
      <path d="M12 15V4M7 9l5-5 5 5" {...P} />
      <path d="M4 15v5h16v-5" {...P} />
    </>
  ),
  check: <path d="M5 12l4 4 10-10" {...P} />,
  speaker: (
    <>
      <path d="M5 9h3l5-4v14l-5-4H5z" {...P} />
      <path d="M16 9a4 4 0 0 1 0 6" {...P} />
    </>
  ),
  back: <path d="M15 5l-7 7 7 7" {...P} />,
  logout: (
    <>
      <path d="M10 5H5v14h5" {...P} />
      <path d="M14 8l4 4-4 4M18 12H9" {...P} />
    </>
  ),
  pin: (
    <>
      <path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z" {...P} />
      <circle cx="12" cy="10" r="2.5" {...P} />
    </>
  ),
  trash: <path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13" {...P} />,
};

export default function Icon({ name, size = 22, className = "" }) {
  return (
    <svg className={`icon ${className}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      {ICONS[name]}
    </svg>
  );
}
