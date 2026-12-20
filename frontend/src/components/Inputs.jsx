import { Children, isValidElement, useEffect, useRef, useState } from "react";
import Icon from "../art/NavIcons.jsx";
import { post } from "../lib/api.js";
import { canRecord, getLang, Recorder, setLang, uploadBlob } from "../lib/media.js";

// Tap to talk, tap again to stop. Works with touch, mouse and keyboard.
// Hindi / English switch is shared by every mic in the app.
export function LangSwitch() {
  const [lang, setL] = useState(getLang);
  useEffect(() => {
    const on = (e) => setL(e.detail);
    window.addEventListener("hisaab-lang", on);
    return () => window.removeEventListener("hisaab-lang", on);
  }, []);
  return (
    <span className="lang-switch" role="group" aria-label="Speaking language">
      {[
        ["hi-IN", "हिंदी"],
        ["en-IN", "English"],
      ].map(([v, label]) => (
        <button key={v} type="button" className={lang === v ? "on" : ""} aria-pressed={lang === v} onClick={() => setLang(v)}>
          {label}
        </button>
      ))}
    </span>
  );
}

export function MicButton({ onText, label = "Bol ke batao", big = false, compact = false, disabled = false, showLang = true }) {
  const [state, setState] = useState("idle");
  const [secs, setSecs] = useState(0);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const rec = useRef(null);
  const timer = useRef(null);
  const raf = useRef(0);
  const btn = useRef(null);

  useEffect(
    () => () => {
      clearInterval(timer.current);
      cancelAnimationFrame(raf.current);
      rec.current?.cancel();
    },
    [],
  );

  useEffect(() => {
    if (state === "recording" && secs >= 30) stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [secs, state]);

  if (!canRecord()) return <p className="hint">Is browser mein mic nahi mila. Likh ke batao.</p>;

  const meter = () => {
    if (rec.current && btn.current) btn.current.style.setProperty("--lvl", rec.current.level().toFixed(3));
    raf.current = requestAnimationFrame(meter);
  };

  const start = async () => {
    setError("");
    setNote("");
    try {
      rec.current = new Recorder();
      await rec.current.start();
      setState("recording");
      setSecs(0);
      timer.current = setInterval(() => setSecs((s) => s + 1), 1000);
      raf.current = requestAnimationFrame(meter);
    } catch {
      setError("Mic ki permission do (address bar ke paas mic icon), phir try karo.");
      setState("idle");
    }
  };

  const stop = async () => {
    clearInterval(timer.current);
    cancelAnimationFrame(raf.current);
    btn.current?.style.setProperty("--lvl", "0");
    if (!rec.current) return;
    const long = rec.current.seconds();
    setState("working");
    try {
      const wav = await rec.current.stop();
      rec.current = null;
      if (long < 0.8) throw new Error("Bahut jaldi ruk gaye. Mic dabao, poora bolo, phir dabao.");
      const key = await uploadBlob(wav, "audio", "audio/wav");
      const res = await post("/api/voice/transcribe", { key, lang: getLang() });
      if (!res.text) throw new Error("Kuch sunai nahi diya. Mic ke paas bolo aur phir try karo.");
      if (res.mock) setNote("Demo voice (AWS connect karne par asli awaaz samjhegi)");
      onText(res.text, res.language);
    } catch (e) {
      setError(e.message || "Awaaz samajh nahi aayi");
    }
    setState("idle");
  };

  const busy = state === "working";
  const text = state === "recording" ? `Sun rahi hoon... ${secs}s, bolke dabao` : busy ? "Samajh rahi hoon..." : label;
  return (
    <div className={`mic ${big ? "mic-big" : ""} ${compact ? "mic-compact" : ""}`}>
      <button
        ref={btn}
        type="button"
        className={`mic-btn mic-${state}`}
        onClick={state === "recording" ? stop : start}
        disabled={disabled || busy}
        aria-label={state === "recording" ? "Stop recording" : label}
      >
        <Icon name={state === "recording" ? "stop" : "mic"} size={big ? 34 : compact ? 18 : 22} />
      </button>
      {!compact && (
        <span className="mic-label" aria-live="polite">
          {text}
        </span>
      )}
      {compact && state !== "idle" && <span className="mic-label">{state === "recording" ? `${secs}s` : "..."}</span>}
      {showLang && !compact && state === "idle" && <LangSwitch />}
      {error && <span className="error-note mic-error">{error}</span>}
      {note && <span className="hint mic-error">{note}</span>}
    </div>
  );
}

// Take a photo (camera on phones/iPads) or upload from gallery/files, or drop files on laptops.
export function PhotoPicker({ files, onChange, max = 3, compact = false }) {
  const camera = useRef(null);
  const gallery = useRef(null);
  const [drag, setDrag] = useState(false);
  const add = (list) => {
    const imgs = [...list].filter((f) => f.type.startsWith("image/") || /\.(heic|heif|jpe?g|png|webp)$/i.test(f.name));
    onChange([...files, ...imgs].slice(0, max));
  };
  return (
    <div
      className={`picker ${drag ? "picker-drag" : ""} ${compact ? "picker-compact" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        add(e.dataTransfer.files);
      }}
    >
      {files.length > 0 && (
        <div className="thumbs">
          {files.map((f, i) => (
            <figure key={i} className="thumb pop-in">
              <img src={URL.createObjectURL(f)} alt={`Photo ${i + 1}`} />
              <button type="button" className="thumb-x" aria-label="Remove photo" onClick={() => onChange(files.filter((_, j) => j !== i))}>
                ×
              </button>
            </figure>
          ))}
        </div>
      )}
      {files.length < max && (
        <div className="picker-actions">
          <button type="button" className="btn btn-secondary" onClick={() => camera.current.click()}>
            <Icon name="camera" size={20} /> Photo kheencho
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => gallery.current.click()}>
            <Icon name="upload" size={20} /> Gallery se upload
          </button>
          <span className="hint picker-drop">ya photo yahan drop karo</span>
        </div>
      )}
      <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={(e) => (add(e.target.files), (e.target.value = ""))} />
      <input ref={gallery} type="file" accept="image/*" multiple hidden onChange={(e) => (add(e.target.files), (e.target.value = ""))} />
    </div>
  );
}

export function Choice({ options, value, onChange, multi = false, name }) {
  const isOn = (v) => (multi ? (value || []).includes(v) : value === v);
  const toggle = (v) => {
    if (!multi) return onChange(v);
    const cur = value || [];
    onChange(cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v]);
  };
  return (
    <div className="choices" role={multi ? "group" : "radiogroup"} aria-label={name}>
      {options.map((o) => (
        <button
          type="button"
          key={String(o.value)}
          className={`choice ${isOn(o.value) ? "on" : ""}`}
          aria-pressed={isOn(o.value)}
          onClick={() => toggle(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, children, hint }) {
  const single = Children.count(children) === 1 && isValidElement(children) && ["input", "select", "textarea"].includes(children.type);
  const Tag = single ? "label" : "div";
  return (
    <Tag className="field" {...(single ? {} : { role: "group", "aria-label": label })}>
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="hint">{hint}</span>}
    </Tag>
  );
}
