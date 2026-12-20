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

// Speech-to-text engine.
//  "browser": the browser's own speech recognition (Chrome, Edge, Safari on iPad/iPhone). Instant, live captions.
//  "aws":     record -> S3 -> Amazon Transcribe. Used when the browser has no speech recognition.
// Free-plan AWS accounts block Transcribe, so "auto" prefers the browser engine.
const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const STT = (import.meta.env && import.meta.env.VITE_STT) || "auto";
function engine() {
  if (STT === "aws") return canRecord() ? "aws" : null;
  if (SR) return "browser";
  return STT === "browser" ? null : canRecord() ? "aws" : null;
}
const SR_ERRORS = {
  "not-allowed": "Mic ki permission do (address bar ke paas mic icon), phir try karo.",
  "service-not-allowed": "Is browser mein voice band hai. Chrome, Edge ya Safari use karo.",
  "no-speech": "Kuch sunai nahi diya. Mic ke paas bolo aur phir try karo.",
  "audio-capture": "Mic nahi mila. Mic connect karke try karo.",
  network: "Voice ke liye internet chahiye. Connection check karo.",
  "language-not-supported": "Yeh language is browser mein nahi chalti. English try karo.",
};

export function MicButton({ onText, label = "Bol ke batao", big = false, compact = false, disabled = false, showLang = true }) {
  const [state, setState] = useState("idle");
  const [secs, setSecs] = useState(0);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [live, setLive] = useState("");
  const rec = useRef(null);
  const sr = useRef(null);
  const finalText = useRef("");
  const interim = useRef("");
  const srError = useRef("");
  const stopped = useRef(false);
  const timer = useRef(null);
  const raf = useRef(0);
  const btn = useRef(null);
  const kind = engine();

  useEffect(
    () => () => {
      clearInterval(timer.current);
      cancelAnimationFrame(raf.current);
      rec.current?.cancel();
      try {
        sr.current?.abort();
      } catch {
        /* ignore */
      }
    },
    [],
  );

  useEffect(() => {
    if (state === "recording" && secs >= 30) stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [secs, state]);

  if (!kind) return <p className="hint">Is browser mein voice nahi chalegi. Chrome, Edge ya Safari use karo, ya likh ke batao.</p>;

  const beginTimer = () => {
    setSecs(0);
    clearInterval(timer.current);
    timer.current = setInterval(() => setSecs((x) => x + 1), 1000);
  };

  // ---------------- browser speech recognition
  const finishBrowser = () => {
    clearInterval(timer.current);
    const text = `${finalText.current} ${interim.current}`.replace(/\s+/g, " ").trim();
    sr.current = null;
    setState("idle");
    setLive("");
    if (text) onText(text, getLang());
    else setError(SR_ERRORS[srError.current] || "Kuch sunai nahi diya. Mic dabao, bolo, phir dabao.");
  };

  const startBrowser = () => {
    const r = new SR();
    r.lang = getLang();
    r.interimResults = true;
    r.continuous = true;
    r.maxAlternatives = 1;
    finalText.current = "";
    interim.current = "";
    srError.current = "";
    stopped.current = false;
    r.onresult = (e) => {
      let now = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) finalText.current += ` ${res[0].transcript}`;
        else now += res[0].transcript;
      }
      interim.current = now;
      setLive(`${finalText.current} ${now}`.trim());
    };
    r.onerror = (e) => {
      srError.current = e.error;
    };
    r.onend = finishBrowser;
    sr.current = r;
    r.start();
    setState("recording");
    beginTimer();
  };

  // ---------------- record + Amazon Transcribe
  const meter = () => {
    if (rec.current && btn.current) btn.current.style.setProperty("--lvl", rec.current.level().toFixed(3));
    raf.current = requestAnimationFrame(meter);
  };

  const startAws = async () => {
    rec.current = new Recorder();
    await rec.current.start();
    setState("recording");
    beginTimer();
    raf.current = requestAnimationFrame(meter);
  };

  const stopAws = async () => {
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

  const start = async () => {
    setError("");
    setNote("");
    setLive("");
    try {
      if (kind === "browser") startBrowser();
      else await startAws();
    } catch {
      setError(SR_ERRORS["not-allowed"]);
      setState("idle");
    }
  };

  const stop = () => {
    clearInterval(timer.current);
    if (kind === "browser") {
      if (stopped.current) return;
      stopped.current = true;
      setState("working");
      try {
        sr.current?.stop();
      } catch {
        finishBrowser();
      }
    } else {
      stopAws();
    }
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
      {live && <span className="mic-live">"{live}"</span>}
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
