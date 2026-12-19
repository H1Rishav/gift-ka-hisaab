// Small hand-drawn gift tokens used in the scroll scene, empty states and
// as placeholders when a gift has no photo.

const T = {
  box: (
    <g>
      <rect x="10" y="24" width="44" height="32" rx="4" fill="#C2185B" />
      <rect x="6" y="16" width="52" height="12" rx="3" fill="#A0144B" />
      <rect x="28" y="16" width="8" height="40" fill="#F2B705" />
      <path d="M32 16c-5-9-16-8-12-1 3 4 9 3 12 1zm0 0c5-9 16-8 12-1-3 4-9 3-12 1z" fill="#F2B705" />
    </g>
  ),
  mixie: (
    <g>
      <rect x="16" y="40" width="32" height="16" rx="4" fill="#17261F" />
      <circle cx="40" cy="48" r="3" fill="#F2B705" />
      <path d="M20 40 L22 14 L42 14 L44 40 Z" fill="#DDEFF0" stroke="#7FA9AD" strokeWidth="2" />
      <rect x="20" y="9" width="24" height="6" rx="2" fill="#17261F" />
      <path d="M44 18 Q54 20 50 32 L44 32" fill="none" stroke="#7FA9AD" strokeWidth="3" />
    </g>
  ),
  cooker: (
    <g>
      <path d="M12 28 H48 V48 Q48 56 40 56 H20 Q12 56 12 48 Z" fill="#C9CED1" stroke="#8C9499" strokeWidth="2" />
      <rect x="10" y="22" width="40" height="8" rx="3" fill="#8C9499" />
      <rect x="48" y="23" width="12" height="5" rx="2" fill="#17261F" />
      <rect x="27" y="12" width="6" height="10" rx="2" fill="#17261F" />
      <circle cx="30" cy="11" r="3" fill="#E8590C" />
    </g>
  ),
  saree: (
    <g>
      <rect x="8" y="38" width="48" height="14" rx="3" fill="#2E6B4F" />
      <rect x="8" y="49" width="48" height="3" fill="#F2B705" />
      <rect x="10" y="26" width="44" height="13" rx="3" fill="#C8102E" />
      <rect x="10" y="36" width="44" height="3" fill="#F2B705" />
      <rect x="12" y="15" width="40" height="12" rx="3" fill="#F2A900" />
      <rect x="12" y="24" width="40" height="3" fill="#C2185B" />
    </g>
  ),
  plates: (
    <g>
      <ellipse cx="32" cy="50" rx="24" ry="7" fill="#E6E1D3" stroke="#B9B2A0" strokeWidth="2" />
      <ellipse cx="32" cy="43" rx="24" ry="7" fill="#FBFAF6" stroke="#B9B2A0" strokeWidth="2" />
      <ellipse cx="32" cy="36" rx="24" ry="7" fill="#FBFAF6" stroke="#B9B2A0" strokeWidth="2" />
      <ellipse cx="32" cy="36" rx="14" ry="3.5" fill="none" stroke="#2E6B4F" strokeWidth="1.5" />
      <path d="M44 14 Q48 26 40 30" fill="none" stroke="#C2185B" strokeWidth="3" strokeLinecap="round" />
    </g>
  ),
  clock: (
    <g>
      <circle cx="32" cy="32" r="22" fill="#FBFAF6" stroke="#D4A017" strokeWidth="5" />
      <line x1="32" y1="32" x2="32" y2="18" stroke="#17261F" strokeWidth="3" strokeLinecap="round" />
      <line x1="32" y1="32" x2="42" y2="36" stroke="#17261F" strokeWidth="3" strokeLinecap="round" />
      <circle cx="32" cy="32" r="2.5" fill="#C2185B" />
    </g>
  ),
  kurti: (
    <g>
      <path d="M22 10 L42 10 L54 20 L48 28 L44 24 L46 56 L18 56 L20 24 L16 28 L10 20 Z" fill="#2B6CB0" />
      <path d="M27 10 Q32 18 37 10" fill="none" stroke="#F2B705" strokeWidth="2" />
      <path d="M19 50 L45 50" stroke="#F2B705" strokeWidth="2" strokeDasharray="2 3" />
    </g>
  ),
  coin: (
    <g>
      <circle cx="32" cy="32" r="22" fill="#D9DDE0" stroke="#9AA3A8" strokeWidth="3" />
      <circle cx="32" cy="32" r="15" fill="none" stroke="#9AA3A8" strokeWidth="1.5" strokeDasharray="2 3" />
      <path d="M26 26 H38 M26 31 H38 M30 26 Q38 31 29 38 L37 44" stroke="#5E676C" strokeWidth="2.4" fill="none" strokeLinecap="round" />
    </g>
  ),
  envelope: (
    <g>
      <rect x="8" y="18" width="48" height="30" rx="4" fill="#F7D774" stroke="#C99A0A" strokeWidth="2" />
      <path d="M8 20 L32 36 L56 20" fill="none" stroke="#C99A0A" strokeWidth="2" />
      <circle cx="32" cy="38" r="5" fill="#C2185B" />
    </g>
  ),
};

const BY_CATEGORY = {
  kitchen_appliance: "mixie",
  cookware: "cooker",
  dinnerware: "plates",
  clothing: "kurti",
  jewellery: "coin",
  decor: "clock",
  cash_voucher: "envelope",
  home_linen: "saree",
};

export function tokenFor(gift) {
  const t = (gift?.itemType || "").toLowerCase();
  if (t.includes("cooker")) return "cooker";
  if (t.includes("mixer") || t.includes("mixie")) return "mixie";
  if (t.includes("saree")) return "saree";
  if (t.includes("dinner") || t.includes("plate")) return "plates";
  if (t.includes("clock")) return "clock";
  if (t.includes("kurti")) return "kurti";
  if (t.includes("coin") || t.includes("silver")) return "coin";
  return BY_CATEGORY[gift?.category] || "box";
}

export function GiftToken({ type = "box", size = 64, className = "", style }) {
  return (
    <svg className={`token ${className}`} style={style} width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      {T[type] || T.box}
    </svg>
  );
}

export function GiftPile({ className = "" }) {
  const items = [
    ["saree", 8, 104, 0],
    ["box", 70, 96, -6],
    ["plates", 132, 104, 4],
    ["cooker", 36, 58, 5],
    ["mixie", 100, 54, -4],
    ["box", 66, 14, 8],
  ];
  return (
    <svg className={`pile ${className}`} viewBox="0 0 200 172" role="img" aria-label="A pile of wedding gifts">
      <ellipse cx="100" cy="166" rx="92" ry="6" fill="#17261F" opacity="0.08" />
      {items.map(([type, x, y, r], i) => (
        <g key={i} className="pile-item" style={{ animationDelay: `${i * 0.12}s` }} transform={`translate(${x} ${y}) rotate(${r} 32 32)`}>
          {T[type]}
        </g>
      ))}
    </svg>
  );
}
