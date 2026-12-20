import { useEffect, useRef, useState } from "react";
import { GiftToken, tokenFor } from "../art/Gifts.jsx";
import { Didi } from "../art/People.jsx";
import Bin, { BIN_LABELS } from "../art/Bins.jsx";
import { Emph, JumpyText, Rotator, toast } from "../components/Fun.jsx";
import { Changes, HomeItems } from "./Pile.jsx";
import { Choice, Field, MicButton, PhotoPicker } from "../components/Inputs.jsx";
import { get, post } from "../lib/api.js";
import { go, rupees } from "../lib/hooks.js";
import { speakText, uploadPhoto } from "../lib/media.js";

const LOADING = ["Didi gift ko **ghoor ke** dekh rahi hain...", "**Price tag** dhoondh rahe hain...", "**Masi** se chupke check kar rahe hain...", "Dabba khol ke **soongh** rahe hain..."];
const CONDITIONS = [
  { value: "sealed", label: "Sealed dabba" },
  { value: "new", label: "Naya, khula" },
  { value: "used", label: "Use ho chuka" },
];
const CLOSENESS = [
  { value: "close", label: "Bahut close" },
  { value: "family", label: "Family" },
  { value: "friend", label: "Dost" },
  { value: "colleague", label: "Office wale" },
];
const NUMERIC = ["capacityLitres", "pieces", "quantity", "priceMin", "priceMax"];
const EMPTY_GIVER = { giverId: "", giverName: "", giverRelation: "", giverCloseness: "family" };

// One of Didi's follow-up questions: answer by voice or by typing.
function Question({ q, item, giver, onItem, onGiver, i }) {
  const [heard, setHeard] = useState("");
  const [busy, setBusy] = useState(false);
  const isGiver = q.field === "giver";
  const value = isGiver ? giver.giverName : item[q.field];
  const answered = value !== undefined && value !== null && value !== "";

  const onSpoken = async (text) => {
    setHeard(text);
    setBusy(true);
    try {
      const res = await post("/api/gifts/answer", { field: q.field || "notes", question: q.question, text });
      if (res.value === null || res.value === undefined) {
        toast("Samajh nahi aaya, likh ke batao.", "error");
      } else if (isGiver) {
        onGiver({ ...giver, giverName: String(res.value), giverId: "" });
      } else {
        onItem({ ...item, [q.field || "notes"]: res.value });
      }
    } catch (e) {
      toast(e.message, "error");
    }
    setBusy(false);
  };

  return (
    <div className={`ask pop-in ${answered ? "ask-done" : ""}`} style={{ animationDelay: `${150 + i * 120}ms` }}>
      <Didi size={32} />
      <div className="ask-q">
        <Emph text={q.question} />
        <div className="ask-answer">
          {q.field === "condition" ? (
            <Choice options={CONDITIONS} value={item.condition} onChange={(v) => onItem({ ...item, condition: v })} name={q.question} />
          ) : NUMERIC.includes(q.field) ? (
            <input type="number" min="0" step="0.5" value={item[q.field] ?? ""} onChange={(e) => onItem({ ...item, [q.field]: e.target.value === "" ? null : Number(e.target.value) })} aria-label={q.question} />
          ) : isGiver ? (
            <input value={giver.giverName} onChange={(e) => onGiver({ ...giver, giverName: e.target.value, giverId: "" })} placeholder="Bua ji" aria-label={q.question} />
          ) : (
            <input value={item[q.field] ?? ""} onChange={(e) => onItem({ ...item, [q.field || "notes"]: e.target.value })} aria-label={q.question} />
          )}
          <MicButton compact onText={onSpoken} label="Bol ke jawab do" disabled={busy} />
        </div>
        {heard && <span className="hint">Suna: "{heard}"</span>}
      </div>
    </div>
  );
}

function ItemEditor({ item, onChange, photo, hideCondition }) {
  const [open, setOpen] = useState(false);
  const set = (k) => (e) => onChange({ ...item, [k]: e.target.value });
  const num = (k) => (e) => onChange({ ...item, [k]: e.target.value === "" ? null : Number(e.target.value) });
  return (
    <div className="card item-card pop-in">
      <div className="item-head">
        {photo ? <img className="item-photo" src={photo} alt="" /> : <GiftToken type={tokenFor(item)} size={56} />}
        <div>
          <input className="item-name" value={item.name} onChange={set("name")} aria-label="Gift name" />
          <p className="hint">
            ~{rupees(item.priceMin)} – {rupees(item.priceMax)} {item.priceSource === "guide" ? "(rough guide)" : "(AI estimate)"}
            {item.alreadyHave > 0 && <span className="badge">Ghar mein already {item.alreadyHave}</span>}
          </p>
        </div>
      </div>
      <p className="item-summary">
        {[item.brand, item.colour, item.size, item.capacityLitres ? `${item.capacityLitres} L` : "", item.pieces ? `${item.pieces} pieces` : "", (item.quantity || 1) > 1 ? `${item.quantity} pcs` : ""]
          .filter(Boolean)
          .join(" · ") || "Details nahi mile"}
        <button type="button" className="link-btn" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? "Band karo" : "Details badlo"}
        </button>
      </p>
      {open && (
      <div className="grid-2 pop-in">
        <Field label="Brand">
          <input value={item.brand} onChange={set("brand")} />
        </Field>
        <Field label="Colour">
          <input value={item.colour} onChange={set("colour")} />
        </Field>
        <Field label="Size">
          <input value={item.size} onChange={set("size")} placeholder="5 L, 32 pieces, M" />
        </Field>
        {(item.category === "cookware" || item.capacityLitres) && (
          <Field label="Litres">
            <input type="number" min="0" step="0.5" value={item.capacityLitres ?? ""} onChange={num("capacityLitres")} />
          </Field>
        )}
        {(["dinnerware", "cookware"].includes(item.category) || item.pieces) && (
          <Field label="Set mein pieces">
            <input type="number" min="1" value={item.pieces ?? ""} onChange={num("pieces")} />
          </Field>
        )}
        <Field label="Kitne hain?">
          <input type="number" min="1" value={item.quantity ?? 1} onChange={num("quantity")} />
        </Field>
        <Field label="Price (₹ min – max)">
          <span className="range">
            <input type="number" min="0" value={item.priceMin ?? ""} onChange={num("priceMin")} aria-label="Minimum price" />
            <input type="number" min="0" value={item.priceMax ?? ""} onChange={num("priceMax")} aria-label="Maximum price" />
          </span>
        </Field>
      </div>
      )}
      {!hideCondition && (
        <Field label="Condition">
          <Choice options={CONDITIONS} value={item.condition} onChange={(v) => onChange({ ...item, condition: v })} name="Condition" />
        </Field>
      )}
    </div>
  );
}

export default function AddGift() {
  const [step, setStep] = useState("start");
  const [files, setFiles] = useState([]);
  const [note, setNote] = useState("");
  const [photoKey, setPhotoKey] = useState(null);
  const [result, setResult] = useState(null);
  const [items, setItems] = useState([]);
  const [people, setPeople] = useState([]);
  const [giver, setGiver] = useState(EMPTY_GIVER);
  const [heard, setHeard] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [voiceOn, setVoiceOn] = useState(true);
  const spokeFor = useRef(null);

  useEffect(() => {
    get("/api/people").then((r) => setPeople(r.people)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!files[0]) return setPreviewUrl(null);
    const url = URL.createObjectURL(files[0]);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [files]);

  // Didi asks her follow-up questions out loud once per result.
  useEffect(() => {
    if (step !== "review" || !result || !voiceOn || spokeFor.current === result) return;
    spokeFor.current = result;
    const qs = (result.questions || []).map((q) => q.question).join(" ");
    const line = (result.reaction || "").replace(/\*\*/g, "");
    speakText(qs ? `${line} ${qs}` : line);
  }, [step, result, voiceOn]);

  const uploadAll = async () => {
    const keys = [];
    for (const f of files) keys.push(await uploadPhoto(f));
    setPhotoKey(keys[0] || null);
    return keys;
  };

  const applyResult = (res) => {
    setResult(res);
    setItems(res.items);
    if (res.giver && (res.giver.name || res.giver.personId)) {
      const known = people.find((p) => p.id === res.giver.personId);
      setGiver((g) => ({ ...g, giverId: res.giver.personId || "", giverName: known?.name || res.giver.name, giverRelation: res.giver.relation || g.giverRelation, giverCloseness: known?.closeness || res.giver.closeness || g.giverCloseness }));
    }
    setStep("review");
  };

  // Path 1: speak the whole gift ("Yeh Prestige ka 5 litre cooker hai, Bua ji ne diya").
  const describe = async (text) => {
    setError("");
    setHeard(text);
    setStep("analyzing");
    try {
      const keys = await uploadAll();
      applyResult(await post("/api/gifts/describe", { text, photoKeys: keys }));
    } catch (e) {
      setError(e.message);
      setStep("start");
    }
  };

  // Path 2: photo (+ optional typed note), giver asked afterwards.
  const analyze = async () => {
    setError("");
    if (!files.length && !note.trim()) return setError("Photo do, ya mic dabake gift ke baare mein bolo.");
    setStep("analyzing");
    try {
      const keys = await uploadAll();
      const res = await post(note.trim() ? "/api/gifts/describe" : "/api/gifts/analyze", note.trim() ? { text: note, photoKeys: keys } : { photoKeys: keys, note });
      if (!res.giver) res.questions = [...(res.questions || []), { field: "giver", question: "Yeh gift kisne diya?" }];
      applyResult(res);
    } catch (e) {
      setError(e.message);
      setStep("start");
    }
  };

  const save = async () => {
    setError("");
    if (!giver.giverId && !giver.giverName.trim()) return setError("Kisne diya? Naam bolo ya chuno. (Nahi pata toh 'Pata nahi' likh do)");
    try {
      const res = await post("/api/gifts", { items, photoKey, ...giver });
      setSaved(res);
      setStep("saved");
      toast(`**${res.gifts[0].name}** pile mein add ho gaya!`);
      const verdict = res.gifts[0].decision ? `Didi ka faisla: ${BIN_LABELS[res.gifts[0].decision.action]}.` : "";
      if (voiceOn) speakText(`${res.gifts[0].name} pile mein add ho gaya! ${verdict}`);
    } catch (e) {
      setError(e.message);
    }
  };

  const reset = () => {
    setStep("start");
    setFiles([]);
    setNote("");
    setResult(null);
    setItems([]);
    setHeard("");
    setSaved(null);
    setPhotoKey(null);
    setGiver(EMPTY_GIVER);
    spokeFor.current = null;
  };

  const questions = result?.questions || [];
  return (
    <div className="page add-page">
      <div className="page-head">
        <h1 className="page-title">Gift add karo</h1>
        <label className="toggle">
          <input type="checkbox" checked={voiceOn} onChange={(e) => setVoiceOn(e.target.checked)} />
          <span>Didi bol ke poochhe</span>
        </label>
      </div>

      {step === "start" && (
        <div className="stack pop-in">
          <section className="card voice-card">
            <h2 className="block-title">Bol ke add karo</h2>
            <p className="hint">
              <Emph text='Mic dabao aur bolo: **"Yeh Prestige ka 5 litre cooker hai, Bua ji ne diya"**. Jo baaki hoga, Didi pooch legi.' />
            </p>
            <MicButton big onText={describe} label="Dabao aur bolo" />
            {heard && <p className="heard">"{heard}"</p>}
          </section>

          <p className="or">ya</p>

          <section className="card">
            <h2 className="block-title">Photo se add karo</h2>
            <p className="hint">Dabba, tag ya gift khud. 3 photos tak. Photo ke baad bhi mic se bol sakte ho.</p>
            <PhotoPicker files={files} onChange={setFiles} />
            <Field label="Kuch batana hai? (optional)" hint="Jaise: 5 litre, sealed hai, Bua ji ne diya">
              <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Yeh Prestige ka 5 litre cooker hai" />
            </Field>
            {files.length > 0 && <MicButton onText={describe} label="Photo ke saath bol ke batao" />}
          </section>
          {error && <p className="error-note">{error}</p>}
          <button type="button" className="btn btn-primary btn-lg" onClick={analyze}>
            Didi, dekho isko
          </button>
        </div>
      )}

      {step === "analyzing" && (
        <div className="analyzing">
          <div className="scan-box">
            {previewUrl ? <img src={previewUrl} alt="" /> : <GiftToken type="box" size={120} />}
            <span className="scan-line" />
          </div>
          {heard && <p className="heard">"{heard}"</p>}
          <p className="loading-line">
            <Rotator lines={LOADING} every={1700} />
          </p>
        </div>
      )}

      {step === "review" && result && (
        <div className="stack">
          <div className="reaction">
            <Didi size={52} className="pop-in" />
            <JumpyText text={result.reaction} className="reaction-text" />
          </div>
          {heard && <p className="heard">Aapne kaha: "{heard}"</p>}

          {questions.length > 0 && (
            <section className="card stack">
              <h2 className="block-title">Didi ke sawaal</h2>
              {questions.map((q, i) => (
                <Question key={`${q.field}-${i}`} q={q} i={i} item={items[0]} giver={giver} onItem={(v) => setItems(items.map((x, j) => (j === 0 ? v : x)))} onGiver={setGiver} />
              ))}
            </section>
          )}

          {items.map((it, i) => (
            <ItemEditor key={i} item={it} photo={i === 0 ? previewUrl : null} hideCondition={i === 0 && questions.some((q) => q.field === "condition")} onChange={(v) => setItems(items.map((x, j) => (j === i ? v : x)))} />
          ))}

          <section className="card stack">
            <h2 className="block-title">Kisne diya?</h2>
            {people.length > 0 && (
              <Choice
                name="Pick a relative"
                options={people.map((p) => ({ value: p.id, label: p.relation ? `${p.name} (${p.relation})` : p.name }))}
                value={giver.giverId}
                onChange={(id) => setGiver({ ...giver, giverId: id, giverName: people.find((p) => p.id === id)?.name || "" })}
              />
            )}
            <div className="grid-2">
              <Field label="Naam">
                <input value={giver.giverName} onChange={(e) => setGiver({ ...giver, giverName: e.target.value, giverId: "" })} placeholder="Bua ji" />
              </Field>
              <Field label="Rishta">
                <input value={giver.giverRelation} onChange={(e) => setGiver({ ...giver, giverRelation: e.target.value })} placeholder="bua, mausi, dost" />
              </Field>
            </div>
            {!giver.giverId && (
              <Field label="Kitne close hain?">
                <Choice options={CLOSENESS} value={giver.giverCloseness} onChange={(v) => setGiver({ ...giver, giverCloseness: v })} name="Closeness" />
              </Field>
            )}
          </section>
          {error && <p className="error-note">{error}</p>}
          <div className="row">
            <button type="button" className="btn btn-primary btn-lg" onClick={save}>
              Pile mein daalo
            </button>
            <button type="button" className="btn btn-ghost" onClick={reset}>
              Dobara shuru
            </button>
          </div>
        </div>
      )}

      {step === "saved" && saved && (
        <div className="saved pop-in">
          <GiftToken type={tokenFor(saved.gifts[0])} size={96} className="saved-token" />
          <JumpyText text={`**${saved.gifts[0].name}** pile mein! ${saved.giver ? `${saved.giver.name} ko thank you bolna mat bhoolna.` : ""}`} className="reaction-text" />
          {saved.gifts[0].decision && (
            <a className="card verdict pop-in" href={`#/app/gift/${saved.gifts[0].id}`}>
              <Bin type={saved.gifts[0].decision.action} size={56} />
              <span>
                <b>
                  <Emph text={`Didi ka faisla: **${BIN_LABELS[saved.gifts[0].decision.action]}**`} />
                </b>
                <span className="hint">{saved.gifts[0].decision.reasons.map((r) => r.text).join(" ")}</span>
              </span>
            </a>
          )}
          <Changes changes={saved.changes} />
          <HomeItems items={saved.home} />
          <div className="row">
            <button type="button" className="btn btn-primary" onClick={reset}>
              Ek aur add karo
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => go("/app")}>
              Pile dekho
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
