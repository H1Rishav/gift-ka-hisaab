import { useEffect, useState } from "react";

// "**word**" -> emphasised word.
export function Emph({ text = "", className = "" }) {
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g).filter(Boolean);
  return (
    <span className={className}>
      {parts.map((p, i) =>
        p.startsWith("**") ? (
          <em key={i} className="emph">
            {p.slice(2, -2)}
          </em>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </span>
  );
}

// Words hop in one by one; emphasised words land and wobble.
export function JumpyText({ text = "", as: Tag = "p", className = "" }) {
  const tokens = [];
  String(text)
    .split(/(\*\*[^*]+\*\*)/g)
    .filter(Boolean)
    .forEach((chunk) => {
      const strong = chunk.startsWith("**");
      const words = (strong ? chunk.slice(2, -2) : chunk).split(/\s+/).filter(Boolean);
      words.forEach((w) => {
        if (/^[!?.,:;…)]+$/.test(w) && tokens.length) tokens[tokens.length - 1].w += w;
        else tokens.push({ w, strong });
      });
    });
  let delay = 0;
  return (
    <Tag className={`jumpy ${className}`} aria-label={String(text).replace(/\*\*/g, "")}>
      {tokens.map((t, i) => {
        delay += 40 + ((i * 37) % 30); // slightly uneven stagger
        return (
          <span key={`${text}-${i}`} aria-hidden="true" className={`jw ${t.strong ? "jw-strong" : ""}`} style={{ animationDelay: `${delay}ms` }}>
            {t.w}
          </span>
        );
      })}
    </Tag>
  );
}

// Cycles through lines with a bounce.
export function Rotator({ lines = [], every = 3800, className = "" }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (lines.length < 2) return;
    const t = setInterval(() => setI((x) => (x + 1) % lines.length), every);
    return () => clearInterval(t);
  }, [lines.length, every]);
  if (!lines.length) return null;
  return (
    <span className={`rotator ${className}`} key={i}>
      <Emph text={lines[i]} />
    </span>
  );
}

export function Spinner({ label }) {
  return (
    <span className="spinner" role="status">
      <span className="spinner-dots" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      {label && <Emph text={label} />}
    </span>
  );
}

export const STATUS = {
  unsorted: "Sort baaki",
  keep: "Rakho",
  regift: "Aage do",
  sell: "Becho",
  donate: "Daan",
  given: "De diya",
  sold: "Bik gaya",
  donated: "Daan ho gaya",
};

export function StatusChip({ status = "unsorted" }) {
  return <span className={`chip chip-${status}`}>{STATUS[status] || status}</span>;
}

export function toast(message, kind = "ok") {
  window.dispatchEvent(new CustomEvent("hisaab-toast", { detail: { message, kind } }));
}

export function Toaster() {
  const [items, setItems] = useState([]);
  useEffect(() => {
    const on = (e) => {
      const id = Math.random();
      setItems((xs) => [...xs, { id, ...e.detail }]);
      setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 3600);
    };
    window.addEventListener("hisaab-toast", on);
    return () => window.removeEventListener("hisaab-toast", on);
  }, []);
  return (
    <div className="toaster" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className={`toast toast-${t.kind}`}>
          <Emph text={t.message} />
        </div>
      ))}
    </div>
  );
}

export function ErrorNote({ error, onRetry }) {
  if (!error) return null;
  return (
    <p className="error-note">
      {String(error.message || error)}{" "}
      {onRetry && (
        <button type="button" className="link-btn" onClick={onRetry}>
          Retry
        </button>
      )}
    </p>
  );
}
