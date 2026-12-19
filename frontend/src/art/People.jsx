// Masi (peeking, finger on lips) and Hisaab Didi (the agent). Faceless, like the couple.

export function Masi({ className = "" }) {
  return (
    <svg className={`masi ${className}`} viewBox="0 0 150 170" role="img" aria-label="Masi peeking with a finger on her lips">
      <path d="M8 170 Q12 122 75 114 Q138 122 142 170 Z" fill="#E0A100" />
      <path d="M30 170 Q36 132 75 124" stroke="#2E6B4F" strokeWidth="7" fill="none" />
      <circle cx="75" cy="72" r="38" fill="#B97A57" />
      <path d="M37 70 Q34 30 75 28 Q116 30 113 70 Q104 46 75 46 Q46 46 37 70 Z" fill="#3A302A" />
      <circle cx="75" cy="22" r="14" fill="#3A302A" />
      <circle cx="75" cy="54" r="4" fill="#C8102E" />
      <g fill="none" stroke="#17261F" strokeWidth="3">
        <circle cx="60" cy="72" r="10" />
        <circle cx="90" cy="72" r="10" />
        <path d="M70 72 H80" />
      </g>
      <circle cx="37" cy="80" r="5" fill="#E8B931" />
      <circle cx="113" cy="80" r="5" fill="#E8B931" />
      <g className="masi-finger">
        <rect x="70" y="78" width="10" height="32" rx="5" fill="#A86B4A" stroke="#5A2E1A" strokeWidth="1.5" />
        <path d="M62 104 Q62 128 74 132 Q90 132 90 110 L88 100 Q80 96 74 100 Z" fill="#B97A57" />
        <rect x="64" y="116" width="28" height="5" rx="2" fill="#2E6B4F" />
      </g>
    </svg>
  );
}

export function Didi({ size = 56, className = "" }) {
  return (
    <svg className={`didi ${className}`} width={size} height={size} viewBox="0 0 64 64" role="img" aria-label="Hisaab Didi">
      <circle cx="32" cy="32" r="32" fill="#2E6B4F" />
      <path d="M10 64 Q12 46 32 44 Q52 46 54 64 Z" fill="#C2185B" />
      <path d="M18 64 Q22 50 32 48" stroke="#F2B705" strokeWidth="3" fill="none" />
      <circle cx="32" cy="30" r="13" fill="#C68B59" />
      <path d="M19 30 Q17 14 32 14 Q47 14 45 30 Q41 21 32 21 Q23 21 19 30 Z" fill="#1F1A17" />
      <circle cx="44" cy="16" r="6" fill="#1F1A17" />
      <circle cx="32" cy="24" r="1.8" fill="#C8102E" />
      <g fill="none" stroke="#F4F4F1" strokeWidth="1.6">
        <circle cx="27" cy="31" r="4" />
        <circle cx="37" cy="31" r="4" />
        <path d="M31 31 H33" />
      </g>
      <path d="M27 37 Q32 41 37 37" stroke="#5A2E1A" strokeWidth="1.8" fill="none" strokeLinecap="round" />
      <rect x="44" y="20" width="3" height="16" rx="1.5" transform="rotate(25 45 28)" fill="#F2B705" />
    </svg>
  );
}
