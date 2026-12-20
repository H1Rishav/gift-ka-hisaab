// Photos: shrink on the device, then upload straight to S3 with a signed link.
// Voice: record with MediaRecorder, convert to 16 kHz mono WAV (works the same
// on Chrome, Safari on iPad/iPhone and laptops), then upload.
import { post } from "./api.js";

export async function resizeImage(file, max = 1280, quality = 0.82) {
  let source;
  try {
    source = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    source = await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Yeh photo khul nahi rahi. JPG ya PNG try karo."));
      img.src = URL.createObjectURL(file);
    });
  }
  const w = source.width || source.naturalWidth;
  const h = source.height || source.naturalHeight;
  const scale = Math.min(1, max / Math.max(w, h));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob((b) => resolve(b), "image/jpeg", quality));
}

export async function uploadBlob(blob, kind = "photo", contentType = blob.type || "image/jpeg") {
  const link = await post("/api/uploads", { kind, contentType });
  const res = await fetch(link.url, { method: "PUT", headers: { "Content-Type": contentType }, body: blob });
  if (!res.ok) throw new Error("Upload nahi hua. Phir se try karo.");
  return link.key;
}

export async function uploadPhoto(file, kind = "photo") {
  const small = await resizeImage(file);
  return uploadBlob(small, kind, "image/jpeg");
}

export function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1] || "");
    r.onerror = () => reject(new Error("Recording padh nahi paaye"));
    r.readAsDataURL(blob);
  });
}

export function canRecord() {
  return typeof window !== "undefined" && !!(navigator.mediaDevices && window.MediaRecorder);
}

export class Recorder {
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.chunks = [];
    this.rec = new MediaRecorder(this.stream);
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.rec.start();
    this.startedAt = Date.now();
    // Live input level so the user can see the mic is hearing them.
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      this.meterCtx = new Ctx();
      const src = this.meterCtx.createMediaStreamSource(this.stream);
      this.analyser = this.meterCtx.createAnalyser();
      this.analyser.fftSize = 512;
      src.connect(this.analyser);
      this.buf = new Uint8Array(this.analyser.fftSize);
    } catch {
      this.analyser = null;
    }
  }

  level() {
    if (!this.analyser) return 0;
    this.analyser.getByteTimeDomainData(this.buf);
    let sum = 0;
    for (const v of this.buf) sum += ((v - 128) / 128) ** 2;
    return Math.min(1, Math.sqrt(sum / this.buf.length) * 4);
  }

  seconds() {
    return this.startedAt ? (Date.now() - this.startedAt) / 1000 : 0;
  }

  _closeMeter() {
    try {
      this.meterCtx?.close();
    } catch {
      /* ignore */
    }
    this.analyser = null;
  }

  async stop() {
    if (!this.rec) return null;
    const done = new Promise((resolve) => (this.rec.onstop = resolve));
    this.rec.stop();
    await done;
    this.stream.getTracks().forEach((t) => t.stop());
    this._closeMeter();
    const blob = new Blob(this.chunks, { type: this.rec.mimeType || "audio/webm" });
    this.rec = null;
    return toWav(blob);
  }

  cancel() {
    this._closeMeter();
    try {
      this.rec?.stop();
      this.stream?.getTracks().forEach((t) => t.stop());
    } catch {
      /* already stopped */
    }
    this.rec = null;
  }
}

async function toWav(blob, rate = 16000) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const ctx = new Ctx();
  const buf = await new Promise((resolve, reject) => {
    blob.arrayBuffer().then((ab) => ctx.decodeAudioData(ab, resolve, reject));
  });
  ctx.close?.();
  const length = Math.max(1, Math.ceil(buf.duration * rate));
  const off = new OfflineAudioContext(1, length, rate);
  const src = off.createBufferSource();
  src.buffer = buf;
  src.connect(off.destination);
  src.start();
  const rendered = await off.startRendering();
  const data = rendered.getChannelData(0);
  const out = new DataView(new ArrayBuffer(44 + data.length * 2));
  const str = (o, s) => [...s].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF");
  out.setUint32(4, 36 + data.length * 2, true);
  str(8, "WAVE");
  str(12, "fmt ");
  out.setUint32(16, 16, true);
  out.setUint16(20, 1, true);
  out.setUint16(22, 1, true);
  out.setUint32(24, rate, true);
  out.setUint32(28, rate * 2, true);
  out.setUint16(32, 2, true);
  out.setUint16(34, 16, true);
  str(36, "data");
  out.setUint32(40, data.length * 2, true);
  for (let i = 0; i < data.length; i++) {
    const s = Math.max(-1, Math.min(1, data[i]));
    out.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([out], { type: "audio/wav" });
}

const LANG_KEY = "hisaab.lang";
export function getLang() {
  try {
    return localStorage.getItem(LANG_KEY) || "hi-IN";
  } catch {
    return "hi-IN";
  }
}
export function setLang(lang) {
  try {
    localStorage.setItem(LANG_KEY, lang);
  } catch {
    /* ignore */
  }
  window.dispatchEvent(new CustomEvent("hisaab-lang", { detail: lang }));
}

let current = null;

// Speak with the browser's own voice (used when Polly returns nothing).
export function speakInBrowser(text) {
  const synth = typeof window !== "undefined" && window.speechSynthesis;
  if (!synth || !text) return;
  const clean = String(text).replace(/\*\*/g, "");
  const hindi = /[\u0900-\u097F]/.test(clean) || getLang() === "hi-IN";
  const voices = synth.getVoices();
  const voice =
    voices.find((v) => v.lang?.toLowerCase().startsWith(hindi ? "hi" : "en-in")) ||
    voices.find((v) => v.lang?.toLowerCase().startsWith(hindi ? "en-in" : "en")) ||
    null;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(clean);
  if (voice) u.voice = voice;
  u.lang = voice?.lang || (hindi ? "hi-IN" : "en-IN");
  u.rate = 1;
  synth.speak(u);
}

export async function speakText(text) {
  try {
    const res = await post("/api/voice/speak", { text });
    current?.pause();
    current = res.speech ? playSpeech(res.speech) : null;
    if (!res.speech) speakInBrowser(text);
  } catch {
    speakInBrowser(text);
  }
}

export function playSpeech(speech) {
  if (!speech?.audio) return null;
  const audio = new Audio(`data:${speech.contentType || "audio/mpeg"};base64,${speech.audio}`);
  audio.play().catch(() => {});
  return audio;
}
