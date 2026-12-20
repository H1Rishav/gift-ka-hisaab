import { Children, isValidElement, useEffect, useRef, useState } from "react";
import Icon from "../art/NavIcons.jsx";
import { post } from "../lib/api.js";
import { blobToBase64, canRecord, getLang, Recorder, setLang } from "../lib/media.js";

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

// Speech to text.
//  Main engine: record a short WAV clip and send it to the API, which runs Voxtral on Amazon Bedrock
//  (Hindi, Hinglish, Indian English).
//  On laptops the browser's own recogniser also runs at the same time, only to show live captions
//  while you speak (and as a backup if the AWS call fails). It is skipped on iPad/iPhone, where two
//  things cannot share the microphone reliably.
const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const IOS = typeof navigator !== "undefined" && (/iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1));
const ERR = {
  "not-allowed": "Mic ki permission do (address bar ke paas mic icon), phir try karo.",
  "no-speech": "Kuch sunai nahi diya. Mic ke paas bolo aur phir try karo.",
  "audio-capture": "Mic nahi mila. Mic connect karke try karo.",
  network: "Internet check karo.",
};

export function MicButton({ onText, label = "Bol ke batao", big = false, compact = false, disabled = false, showLang = true }) {
  const [state, setState] = useState("idle");
  const [secs, setSecs] = useState(0);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [live, setLive] = useState("");
  const rec = useRef(null);
  const sr = useRef(null);
  const caption = useRef({ final: "", interim: "", error: "" });
  const timer = useRef(null);
  const raf = useRef(0);
  const btn = useRef(null);
  const canAws = canRecord();
  const canBrowser = !!SR;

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

  if (!canAws && !canBrowser) return <p className="hint">Is browser mein mic nahi chalega. Chrome, Edge ya Safari use karo, ya likh ke batao.</p>;

  const captionText = () => `${caption.current.final} ${caption.current.interim}`.replace(/\s+/g, " ").trim();

  const startCaptions = () => {
    if (!canBrowser || (canAws && IOS)) return;
    try {
      const r = new SR();
      r.lang = getLang();
      r.interimResults = true;
      r.continuous = true;
      caption.current = { final: "", interim: "", error: "" };
      r.onresult = (e) => {
        let now = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const res = e.results[i];
          if (res.isFinal) caption.current.final += ` ${res[0].transcript}`;
          else now += res[0].transcript;
        }
        caption.current.interim = now;
        setLive(captionText());
      };
      r.onerror = (e) => (caption.current.error = e.error);
      r.onend = () => {
        if (!canAws) finishBrowserOnly();
      };
      sr.current = r;
      r.start();
    } catch {
      sr.current = null;
    }
  };

  const stopCaptions = () => {
    try {
      sr.current?.stop();
    } catch {
      /* ignore */
    }
  };

  const meter = () => {
    if (rec.current && btn.current) btn.current.style.setProperty("--lvl", rec.current.level().toFixed(3));
    raf.current = requestAnimationFrame(meter);
  };

  const finishBrowserOnly = () => {
    clearInterval(timer.current);
    const text = captionText();
    sr.current = null;
    setState("idle");
    setLive("");
    if (text) onText(text, getLang());
    else setError(ERR[caption.current.error] || ERR["no-speech"]);
  };

  const start = async () => {
    setError("");
    setNote("");
    setLive("");
    caption.current = { final: "", interim: "", error: "" };
    try {
      if (canAws) {
        rec.current = new Recorder();
        await rec.current.start();
        raf.current = requestAnimationFrame(meter);
      }
      startCaptions();
      setState("recording");
      setSecs(0);
      clearInterval(timer.current);
      timer.current = setInterval(() => setSecs((x) => x + 1), 1000);
    } catch {
      setError(ERR["not-allowed"]);
      setState("idle");
    }
  };

  const stop = async () => {
    clearInterval(timer.current);
    cancelAnimationFrame(raf.current);
    btn.current?.style.setProperty("--lvl", "0");
    setState("working");
    stopCaptions();
    if (!canAws) return; // browser-only: onend finishes
    const long = rec.current?.seconds() || 0;
    try {
      const wav = await rec.current.stop();
      rec.current = null;
      if (long < 0.8) throw new Error("Bahut jaldi ruk gaye. Mic dabao, poora bolo, phir dabao.");
      const res = await post("/api/voice/transcribe", { audio: await blobToBase64(wav), format: "wav", lang: getLang() });
      if (!res.text) throw new Error(ERR["no-speech"]);
      if (res.mock) setNote("Demo voice. AWS se connect karne par Voxtral asli awaaz samjhega.");
      onText(res.text, res.language);
    } catch (e) {
      const backup = captionText();
      if (backup) {
        setNote("AWS voice nahi chali, browser ne jo suna woh use kiya.");
        onText(backup, getLang());
      } else {
        setError(e.message || "Awaaz samajh nahi aayi");
      }
    }
    setLive("");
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
