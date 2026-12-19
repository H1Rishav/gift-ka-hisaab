import { useEffect, useState } from "react";
import { GiftToken, tokenFor } from "../art/Gifts.jsx";
import { Didi } from "../art/People.jsx";
import { Emph, JumpyText, Rotator, toast } from "../components/Fun.jsx";
import { Choice, Field, MicButton, PhotoPicker } from "../components/Inputs.jsx";
import { get, post } from "../lib/api.js";
import { go, rupees } from "../lib/hooks.js";
import { uploadPhoto } from "../lib/media.js";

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

function ItemEditor({ item, onChange, questions, photo }) {
  const set = (k) => (e) => onChange({ ...item, [k]: e.target.value });
  const num = (k) => (e) => onChange({ ...item, [k]: e.target.value === "" ? null : Number(e.target.value) });
  const asked = new Set(questions.map((q) => q.field));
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
      {questions.map((q, i) => (
        <div key={i} className="ask pop-in" style={{ animationDelay: `${200 + i * 120}ms` }}>
          <Didi size={32} />
          <div className="ask-q">
            <Emph text={q.question} />
            {q.field === "condition" ? (
              <Choice options={CONDITIONS} value={item.condition} onChange={(v) => onChange({ ...item, condition: v })} name={q.question} />
            ) : ["capacityLitres", "pieces", "quantity", "priceMin", "priceMax"].includes(q.field) ? (
              <input type="number" min="0" step="0.5" value={item[q.field] ?? ""} onChange={num(q.field)} />
            ) : (
              <input value={item[q.field] ?? ""} onChange={set(q.field || "notes")} />
            )}
          </div>
        </div>
      ))}
      <div className="grid-2">
        <Field label="Brand">
          <input value={item.brand} onChange={set("brand")} />
        </Field>
        <Field label="Colour">
          <input value={item.colour} onChange={set("colour")} />
        </Field>
        <Field label="Size">
          <input value={item.size} onChange={set("size")} placeholder="5 L, 32 pieces, M" />
        </Field>
        {!asked.has("capacityLitres") && (item.category === "cookware" || item.capacityLitres) && (
          <Field label="Litres">
            <input type="number" min="0" step="0.5" value={item.capacityLitres ?? ""} onChange={num("capacityLitres")} />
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
      {!asked.has("condition") && (
        <Field label="Condition">
          <Choice options={CONDITIONS} value={item.condition} onChange={(v) => onChange({ ...item, condition: v })} name="Condition" />
        </Field>
      )}
    </div>
  );
}

export default function AddGift() {
  const [step, setStep] = useState("photo");
  const [files, setFiles] = useState([]);
  const [note, setNote] = useState("");
  const [photoKey, setPhotoKey] = useState(null);
  const [result, setResult] = useState(null);
  const [items, setItems] = useState([]);
  const [people, setPeople] = useState([]);
  const [giver, setGiver] = useState({ giverId: "", giverName: "", giverRelation: "", giverCloseness: "family" });
  const [heard, setHeard] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);

  useEffect(() => {
    if (!files[0]) return setPreviewUrl(null);
    const url = URL.createObjectURL(files[0]);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [files]);

  useEffect(() => {
    get("/api/people").then((r) => setPeople(r.people)).catch(() => {});
  }, []);

  const analyze = async () => {
    setError("");
    if (!files.length && !note.trim()) return setError("Photo do ya bolo/likho kya gift hai.");
    setStep("analyzing");
    try {
      const keys = [];
      for (const f of files) keys.push(await uploadPhoto(f));
      setPhotoKey(keys[0] || null);
      const res = await post("/api/gifts/analyze", { photoKeys: keys, note });
      setResult(res);
      setItems(res.items);
      setStep("review");
    } catch (e) {
      setError(e.message);
      setStep("photo");
    }
  };

  const onHeard = async (text) => {
    setHeard(text);
    try {
      const d = await post("/api/gifts/dictation", { text });
      setGiver((g) => ({
        ...g,
        giverId: d.personId || "",
        giverName: d.giverName || g.giverName,
        giverRelation: d.relation || g.giverRelation,
      }));
      if (step === "photo" && !note && d.itemName) setNote(d.itemName);
    } catch (e) {
      setError(e.message);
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
    } catch (e) {
      setError(e.message);
    }
  };

  const reset = () => {
    setStep("photo");
    setFiles([]);
    setNote("");
    setResult(null);
    setItems([]);
    setHeard("");
    setSaved(null);
    setGiver({ giverId: "", giverName: "", giverRelation: "", giverCloseness: "family" });
  };

  return (
    <div className="page add-page">
      <h1 className="page-title">Gift add karo</h1>

      {step === "photo" && (
        <div className="stack pop-in">
          <section className="card">
            <h2 className="block-title">1. Photo</h2>
            <p className="hint">Dabba, tag ya gift khud. 3 photos tak.</p>
            <PhotoPicker files={files} onChange={setFiles} />
            <Field label="Kuch batana hai? (optional)" hint="Jaise: 5 litre, sealed hai, ya bina photo ke 'dinner set'">
              <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Yeh Prestige ka 5 litre cooker hai" />
            </Field>
          </section>
          <section className="card">
            <h2 className="block-title">2. Kisne diya?</h2>
            <MicButton onText={onHeard} label='Bolo: "Yeh cooker Bua ji ne diya"' />
            {heard && <p className="heard">"{heard}"</p>}
            {giver.giverName && (
              <p className="hint">
                Giver: <b>{giver.giverName}</b>
              </p>
            )}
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
          {items.map((it, i) => (
            <ItemEditor key={i} item={it} photo={i === 0 && files[0] ? previewUrl : null} questions={i === 0 ? result.questions || [] : []} onChange={(v) => setItems(items.map((x, j) => (j === i ? v : x)))} />
          ))}
          <section className="card stack">
            <h2 className="block-title">Kisne diya?</h2>
            <MicButton onText={onHeard} label="Bol ke batao" />
            {heard && <p className="heard">"{heard}"</p>}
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
