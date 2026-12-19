// Marigold petals. "drift" floats gently; "burst" is a one-off celebration.
import { useMemo } from "react";

const COLORS = ["#F2A900", "#E8590C", "#F2B705", "#C2185B"];

export default function Petals({ count = 14, mode = "drift", seed = 1 }) {
  const petals = useMemo(() => {
    let s = seed * 9301;
    const rnd = () => ((s = (s * 9301 + 49297) % 233280) / 233280);
    return Array.from({ length: count }, (_, i) => ({
      left: rnd() * 100,
      delay: mode === "burst" ? rnd() * 0.25 : rnd() * 8,
      dur: mode === "burst" ? 1.2 + rnd() * 0.8 : 9 + rnd() * 7,
      size: 8 + rnd() * 10,
      dx: (rnd() - 0.5) * (mode === "burst" ? 260 : 80),
      rot: rnd() * 360,
      color: COLORS[i % COLORS.length],
    }));
  }, [count, mode, seed]);
  return (
    <div className={`petals petals-${mode}`} aria-hidden="true">
      {petals.map((p, i) => (
        <span
          key={i}
          className="petal"
          style={{
            left: `${p.left}%`,
            width: p.size,
            height: p.size * 0.7,
            background: p.color,
            animationDelay: `${p.delay}s`,
            animationDuration: `${p.dur}s`,
            "--dx": `${p.dx}px`,
            "--rot": `${p.rot}deg`,
          }}
        />
      ))}
    </div>
  );
}
