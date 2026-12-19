// The four doors every gift goes through: Rakho, Aage do, Becho, Daan.

const ART = {
  keep: (
    <g>
      <rect x="18" y="10" width="60" height="78" rx="6" fill="#2E6B4F" />
      <rect x="22" y="14" width="26" height="70" rx="3" fill="#3C8A66" />
      <path d="M50 14 L74 8 L74 90 L50 84 Z" fill="#4FA47C" />
      <circle cx="44" cy="50" r="2.5" fill="#F2B705" />
      <circle cx="56" cy="50" r="2.5" fill="#F2B705" />
      <rect x="26" y="30" width="18" height="3" rx="1" fill="#F4F4F1" opacity="0.6" />
    </g>
  ),
  regift: (
    <g>
      <rect x="16" y="38" width="54" height="44" rx="5" fill="#F2A900" />
      <rect x="12" y="28" width="62" height="14" rx="4" fill="#E8590C" />
      <rect x="38" y="28" width="10" height="54" fill="#C2185B" />
      <path d="M58 18 H82 M74 10 L84 18 L74 26" stroke="#17261F" strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </g>
  ),
  sell: (
    <g>
      <path d="M20 22 L56 22 L82 50 L54 78 L20 44 Z" fill="#2B6CB0" />
      <circle cx="32" cy="34" r="5" fill="#F4F4F1" />
      <text x="56" y="56" fontSize="22" fontWeight="800" fill="#F4F4F1" textAnchor="middle" fontFamily="Baloo 2, sans-serif">₹</text>
    </g>
  ),
  donate: (
    <g>
      <rect x="14" y="42" width="66" height="40" rx="5" fill="#0F766E" />
      <rect x="14" y="42" width="66" height="9" fill="#0B5A54" />
      <path d="M47 38 C38 28 26 32 30 42 C33 49 47 56 47 56 C47 56 61 49 64 42 C68 32 56 28 47 38 Z" fill="#C2185B" />
    </g>
  ),
};

export const BIN_LABELS = { keep: "Rakho", regift: "Aage do", sell: "Becho", donate: "Daan" };

export default function Bin({ type = "keep", size = 96, className = "" }) {
  return (
    <svg className={`bin ${className}`} width={size} height={size} viewBox="0 0 96 96" aria-hidden="true">
      {ART[type]}
    </svg>
  );
}
