import { Children, isValidElement, useEffect, useRef, useState } from "react";
import Icon from "../art/NavIcons.jsx";
import { post } from "../lib/api.js";
import { canRecord, Recorder, uploadBlob } from "../lib/media.js";

// Tap to talk, tap again to stop. Works with touch, mouse and keyboard.
export function MicButton({ onText, label = "Bol ke batao", big = false, disabled = false }) {
  const [state, setState] = useState("idle");
  const [secs, setSecs] = useState(0);
  const [error, setError] = useState("");
  const rec = useRef(null);
  const timer = useRef(null);

  useEffect(() => () => {
    clearInterval(timer.current);
    rec.current?.cancel();
  }, []);

  useEffect(() => {
    if (state === "recording" && secs >= 30) stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [secs, state]);

  if (!canRecord()) return <p className="hint">Is browser mein mic nahi mila. Likh ke batao.</p>;

  const start = async () => {
    setError("");
    try {
      rec.current = new Recorder();
      await rec.current.start();
      setState("recording");
      setSecs(0);
      timer.current = setInterval(() => setSecs((s) => s + 1), 1000);
    } catch {
      setError("Mic ki permission do, phir try karo.");
      setState("idle");
    }
  };

  const stop = async () => {
    clearInterval(timer.current);
    if (!rec.current) return;
    setState("working");
    try {
      const wav = await rec.current.stop();
      rec.current = null;
      const key = await uploadBlob(wav, "audio", "audio/wav");
      const res = await post("/api/voice/transcribe", { key });
      if (!res.text) throw new Error("Kuch sunai nahi diya. Phir se bolo?");
      onText(res.text, res.language);
    } catch (e) {
      setError(e.message || "Awaaz samajh nahi aayi");
    }
    setState("idle");
  };

  const busy = state === "working";
  return (
    <div className={`mic ${big ? "mic-big" : ""}`}>
      <button
        type="button"
        className={`mic-btn mic-${state}`}
        onClick={state === "recording" ? stop : start}
        disabled={disabled || busy}
        aria-label={state === "recording" ? "Stop recording" : label}
      >
        <Icon name={state === "recording" ? "stop" : "mic"} size={big ? 34 : 22} />
      </button>
      <span className="mic-label" aria-live="polite">
        {state === "recording" ? `Sun rahi hoon... ${secs}s (tap to stop)` : busy ? "Samajh rahi hoon..." : label}
      </span>
      {error && <span className="error-note">{error}</span>}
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
