// Original illustration: a faceless, smiling couple in wedding clothes.
// Groom in a white sherwani, bride in a red lehenga, both wearing varmalas.

const SKIN_A = "#C68B59";
const SKIN_B = "#B97A57";
const MARIGOLD = ["#F2A900", "#E8590C"];

function Varmala({ x1, x2, y, depth }) {
  const beads = [];
  const n = 15;
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const bx = x1 + (x2 - x1) * t;
    const by = y + Math.sin(Math.PI * t) * depth;
    beads.push(<circle key={i} cx={bx} cy={by} r="5.2" fill={MARIGOLD[i % 2]} />);
  }
  return <g className="varmala">{beads}</g>;
}

function Mandap() {
  const strings = [];
  for (let i = 0; i < 9; i++) {
    const x = 62 + i * 34;
    const top = 120 - Math.sin((Math.PI * (x - 40)) / 340) * 96;
    const beads = [];
    for (let j = 0; j < 4; j++) beads.push(<circle key={j} cx={x} cy={top + 14 + j * 13} r="5" fill={MARIGOLD[(i + j) % 2]} />);
    strings.push(
      <g key={i} className="toran-string" style={{ animationDelay: `${(i % 3) * 0.4}s` }}>
        <line x1={x} y1={top} x2={x} y2={top + 56} stroke="#2E6B4F" strokeWidth="1.5" />
        {beads}
      </g>,
    );
  }
  return (
    <g className="mandap">
      <rect x="30" y="112" width="20" height="310" rx="4" fill="#E6E1D3" />
      <rect x="350" y="112" width="20" height="310" rx="4" fill="#E6E1D3" />
      <rect x="24" y="104" width="32" height="14" rx="3" fill="#2E6B4F" />
      <rect x="344" y="104" width="32" height="14" rx="3" fill="#2E6B4F" />
      <path d="M40 116 Q200 -2 360 116" fill="none" stroke="#2E6B4F" strokeWidth="9" strokeLinecap="round" />
      <path d="M40 116 Q200 -2 360 116" fill="none" stroke="#F2A900" strokeWidth="3" strokeDasharray="2 9" strokeLinecap="round" />
      {strings}
    </g>
  );
}

export default function Couple({ withMandap = true, className = "", title = "A smiling couple in wedding clothes" }) {
  return (
    <svg className={`couple ${className}`} viewBox="0 0 400 440" role="img" aria-label={title}>
      {withMandap && <Mandap />}
      <ellipse cx="205" cy="424" rx="150" ry="10" fill="#17261F" opacity="0.08" />

      <g className="couple-body">
        {/* ---------------- groom ---------------- */}
        <g className="groom">
          <ellipse cx="124" cy="418" rx="17" ry="6.5" fill="#D4A017" />
          <ellipse cx="160" cy="418" rx="17" ry="6.5" fill="#D4A017" />
          <rect x="116" y="330" width="17" height="88" rx="6" fill="#F1ECE1" />
          <rect x="148" y="330" width="17" height="88" rx="6" fill="#F1ECE1" />
          {/* left arm (hanging) */}
          <path d="M106 196 Q90 240 90 300" stroke="#FBFAF6" strokeWidth="18" strokeLinecap="round" fill="none" />
          <path d="M106 196 Q90 240 90 300" stroke="#E3DCCB" strokeWidth="1.5" fill="none" />
          <circle cx="90" cy="306" r="9" fill={SKIN_A} />
          {/* sherwani */}
          <path d="M106 188 Q140 174 174 188 L190 346 Q140 360 90 346 Z" fill="#FBFAF6" stroke="#E3DCCB" strokeWidth="2" />
          <path d="M140 190 L140 352" stroke="#E3DCCB" strokeWidth="2" />
          {[208, 230, 252, 274, 296].map((y) => (
            <circle key={y} cx="140" cy={y} r="2.6" fill="#D4A017" />
          ))}
          {/* rani pink stole */}
          <path d="M112 190 Q150 250 182 300 L172 310 Q138 262 104 200 Z" fill="#C2185B" />
          <path d="M112 190 Q150 250 182 300" stroke="#F2B705" strokeWidth="2" fill="none" strokeDasharray="3 4" />
          {/* right arm reaching for the bride's hand */}
          <path d="M172 196 Q192 240 200 286" stroke="#FBFAF6" strokeWidth="18" strokeLinecap="round" fill="none" />
          <path d="M172 196 Q192 240 200 286" stroke="#E3DCCB" strokeWidth="1.5" fill="none" />
          {/* neck + head */}
          <rect x="131" y="164" width="18" height="20" rx="4" fill={SKIN_A} />
          <rect x="124" y="180" width="32" height="10" rx="4" fill="#F1ECE1" />
          <circle cx="114" cy="148" r="5" fill={SKIN_A} />
          <circle cx="166" cy="148" r="5" fill={SKIN_A} />
          <circle cx="140" cy="146" r="26" fill={SKIN_A} />
          <path className="smile" d="M128 155 Q140 166 152 155" stroke="#5A2E1A" strokeWidth="3.2" strokeLinecap="round" fill="none" />
          {/* safa (turban) */}
          <path d="M111 142 Q108 104 140 101 Q172 104 169 142 Q158 128 140 129 Q122 128 111 142 Z" fill="#F2A900" />
          <path d="M114 128 Q140 112 166 128" stroke="#E8590C" strokeWidth="3" fill="none" />
          <path d="M112 136 Q140 120 168 136" stroke="#C2185B" strokeWidth="2.5" fill="none" />
          <g className="kalgi">
            <path d="M140 116 Q132 96 142 84 Q146 100 140 116 Z" fill="#FBFAF6" stroke="#E3DCCB" />
            <circle cx="140" cy="118" r="5" fill="#C2185B" stroke="#F2B705" strokeWidth="2" />
          </g>
          <Varmala x1={120} x2={160} y={186} depth={78} />
        </g>

        {/* ---------------- bride ---------------- */}
        <g className="bride">
          {/* dupatta behind */}
          <path className="dupatta" d="M232 140 Q232 104 262 102 Q296 104 296 146 Q318 220 330 336 Q314 344 300 330 Q292 240 286 200 L238 200 Q232 170 232 140 Z" fill="#D7263D" />
          <path d="M296 146 Q318 220 330 336" stroke="#E8B931" strokeWidth="4" fill="none" />
          {/* lehenga */}
          <path d="M224 262 Q262 252 300 262 L332 412 Q262 430 192 412 Z" fill="#C8102E" />
          <path d="M196 396 Q262 414 328 396" stroke="#E8B931" strokeWidth="9" fill="none" />
          <path d="M206 360 Q262 374 318 360" stroke="#E8B931" strokeWidth="2.5" fill="none" strokeDasharray="1 7" strokeLinecap="round" />
          {[0, 1, 2, 3, 4].map((r) =>
            [0, 1, 2, 3].map((c) => (
              <circle key={`${r}${c}`} cx={222 + c * 26 + (r % 2) * 13} cy={286 + r * 20} r="2" fill="#E8B931" opacity="0.85" />
            )),
          )}
          {/* right arm hanging */}
          <path d="M286 204 Q298 248 300 286" stroke={SKIN_B} strokeWidth="12" strokeLinecap="round" fill="none" />
          <rect x="293" y="268" width="14" height="5" rx="2" fill="#E8B931" />
          <rect x="293" y="276" width="14" height="4" rx="2" fill="#C2185B" />
          <circle cx="300" cy="292" r="8" fill={SKIN_B} />
          {/* choli */}
          <path d="M236 198 Q262 188 288 198 L294 264 L230 264 Z" fill="#A50E25" />
          <path d="M230 260 L294 260" stroke="#E8B931" strokeWidth="4" />
          {/* left arm holding hands */}
          <path d="M238 204 Q218 250 206 288" stroke={SKIN_B} strokeWidth="12" strokeLinecap="round" fill="none" />
          <rect x="207" y="268" width="14" height="5" rx="2" transform="rotate(20 214 270)" fill="#E8B931" />
          <rect x="204" y="276" width="14" height="4" rx="2" transform="rotate(20 211 278)" fill="#C2185B" />
          {/* joined hands */}
          <circle cx="201" cy="292" r="9.5" fill={SKIN_A} />
          <circle cx="207" cy="294" r="8.5" fill={SKIN_B} />
          {/* neck + head */}
          <rect x="253" y="168" width="18" height="24" rx="5" fill={SKIN_B} />
          <circle cx="262" cy="150" r="25" fill={SKIN_B} />
          <path d="M239 152 Q236 122 262 120 Q288 122 285 152 Q276 133 262 133 Q248 133 239 152 Z" fill="#1F1A17" />
          <path className="smile" d="M251 158 Q262 168 273 158" stroke="#5A2E1A" strokeWidth="3.2" strokeLinecap="round" fill="none" />
          <line x1="262" y1="121" x2="262" y2="132" stroke="#E8B931" strokeWidth="2" />
          <circle cx="262" cy="135" r="4.5" fill="#E8B931" />
          <circle cx="262" cy="135" r="1.8" fill="#C8102E" />
          {/* dupatta over the head, in front */}
          <path d="M234 150 Q228 106 262 98 Q298 104 292 150 Q288 120 262 116 Q238 120 234 150 Z" fill="#D7263D" />
          <path d="M234 150 Q228 106 262 98 Q298 104 292 150" stroke="#E8B931" strokeWidth="3" fill="none" />
          <Varmala x1={244} x2={280} y={192} depth={66} />
        </g>
      </g>
    </svg>
  );
}
