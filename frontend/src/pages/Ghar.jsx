import { useEffect, useState } from "react";
import Icon from "../art/NavIcons.jsx";
import { Didi } from "../art/People.jsx";
import { Emph, ErrorNote, Rotator, Spinner, toast } from "../components/Fun.jsx";
import { Choice, Field, MicButton, PhotoPicker } from "../components/Inputs.jsx";
import { del, get, post, put } from "../lib/api.js";
import { useAsync } from "../lib/hooks.js";
import { uploadPhoto } from "../lib/media.js";

const CITIES = [
  { value: "delhi", label: "Delhi" },
  { value: "mumbai", label: "Mumbai" },
  { value: "bengaluru", label: "Bengaluru" },
  { value: "hyderabad", label: "Hyderabad" },
  { value: "pune", label: "Pune" },
];
const NEEDS = [
  ["microwave", "Microwave"],
  ["mixer_grinder", "Mixer grinder"],
  ["pressure_cooker", "Pressure cooker"],
  ["dinner_set", "Dinner set"],
  ["bedsheet", "Bedsheets"],
  ["iron", "Iron"],
  ["electric_kettle", "Kettle"],
  ["induction_cooktop", "Induction"],
  ["wall_clock", "Wall clock"],
  ["casserole_set", "Casserole"],
  ["glass_set", "Glass set"],
  ["table_lamp", "Lamp"],
].map(([value, label]) => ({ value, label }));
const ROOMS = ["Kitchen", "Almirah / wardrobe", "Living room", "Store room", "Bedroom"].map((r) => ({ value: r, label: r }));
const SPACE = [
  { value: "none", label: "Bilkul nahi" },
  { value: "some", label: "Thodi si" },
  { value: "plenty", label: "Kaafi hai" },
];
const CLOSENESS = [
  { value: "close", label: "Bahut close" },
  { value: "family", label: "Family" },
  { value: "friend", label: "Dost" },
  { value: "colleague", label: "Office wale" },
];

function Profile() {
  const me = useAsync(() => get("/api/me").then((r) => r.profile), []);
  const [p, setP] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (me.data) setP(me.data);
  }, [me.data]);
  if (!p) return me.error ? <ErrorNote error={me.error} onRetry={me.reload} /> : <Spinner />;

  const locate = () => {
    if (!navigator.geolocation) return toast("Location nahi mili. City chuno.", "error");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setP((x) => ({ ...x, lat: +pos.coords.latitude.toFixed(5), lng: +pos.coords.longitude.toFixed(5) }));
        toast("Location mil gayi!");
      },
      () => toast("Location ki permission nahi mili. City kaafi hai.", "error"),
      { timeout: 10000 },
    );
  };
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      setP(await put("/api/profile", { ...p, setupDone: true }));
      toast("Ghar **set** ho gaya!");
    } catch (err) {
      toast(err.message, "error");
    }
    setBusy(false);
  };
  return (
    <form className="stack" onSubmit={save}>
      <section className="card stack">
        <Field label="Aapke naam (dono ke)">
          <input value={p.displayName || ""} onChange={(e) => setP({ ...p, displayName: e.target.value })} placeholder="Riya & Arjun" />
        </Field>
        <Field label="City">
          <Choice options={CITIES} value={p.city} onChange={(v) => setP({ ...p, city: v })} name="City" />
        </Field>
        <div className="row-wrap">
          <button type="button" className="btn btn-secondary btn-sm" onClick={locate}>
            <Icon name="pin" size={18} /> Meri location use karo
          </button>
          {p.lat && <span className="hint">Location saved, drive time sahi aayega.</span>}
        </div>
      </section>
      <section className="card stack">
        <Field label="Ghar mein kitne log rehte hain?">
          <div className="stepper">
            <button type="button" onClick={() => setP({ ...p, householdSize: Math.max(1, (p.householdSize || 2) - 1) })} aria-label="Less">
              −
            </button>
            <b>{p.householdSize || 2}</b>
            <button type="button" onClick={() => setP({ ...p, householdSize: Math.min(20, (p.householdSize || 2) + 1) })} aria-label="More">
              +
            </button>
          </div>
        </Field>
        <Field label="Family">
          <Choice
            options={[
              { value: "nuclear", label: "Nuclear (sirf hum)" },
              { value: "joint", label: "Joint family" },
            ]}
            value={p.familyType}
            onChange={(v) => setP({ ...p, familyType: v })}
            name="Family type"
          />
        </Field>
        <Field label="Kaun kaun saath rehta hai?">
          <input value={p.livesWith || ""} onChange={(e) => setP({ ...p, livesWith: e.target.value })} placeholder="Hum dono, mummy-papa, chhota bhai" />
        </Field>
      </section>
      <section className="card stack">
        <Field label="Ghar mein abhi kya NAHI hai?" hint="Yeh cheezein gift mein aayi toh Didi rakhne bolegi.">
          <Choice multi options={NEEDS} value={p.needs || []} onChange={(v) => setP({ ...p, needs: v })} name="Needs" />
        </Field>
      </section>
      <button className="btn btn-primary btn-lg" disabled={busy}>
        {busy ? "Save ho raha hai..." : "Save karo"}
      </button>
    </form>
  );
}

function RoomScan({ onSaved }) {
  const [name, setName] = useState("Kitchen");
  const [files, setFiles] = useState([]);
  const [desc, setDesc] = useState("");
  const [keys, setKeys] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const scan = async () => {
    setError("");
    if (!files.length) return setError("Room ki kam se kam ek photo do.");
    if (!desc.trim()) return setError("Room ke baare mein bolo ya likho. Yeh zaroori hai.");
    setBusy(true);
    try {
      const k = [];
      for (const f of files) k.push(await uploadPhoto(f, "room"));
      setKeys(k);
      setAnalysis(await post("/api/rooms/analyze", { name, photoKeys: k, description: desc }));
    } catch (e) {
      setError(e.message);
    }
    setBusy(false);
  };
  const save = async () => {
    try {
      const saved = await post("/api/rooms", { name, photoKeys: keys, description: desc, analysis, answers });
      const l = saved.learned || {};
      const bits = [
        l.needs?.length ? `chahiye: ${l.needs.map((n) => n.replace(/_/g, " ")).join(", ")}` : "",
        l.have?.length ? `ghar mein hai: ${l.have.map((h) => h.name).join(", ")}` : "",
        saved.answers?.space ? `jagah: ${SPACE.find((x) => x.value === saved.answers.space)?.label}` : "",
      ].filter(Boolean);
      toast(`**${name}** save! ${bits.length ? `Didi ne note kiya: ${bits.join("; ")}.` : ""} ${saved.resort?.changes?.length ? `${saved.resort.changes.length} gifts ki jagah badli.` : ""}`);
      setFiles([]);
      setDesc("");
      setAnalysis(null);
      setAnswers({});
      onSaved();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <section className="card stack">
      <h2 className="block-title">Naya room scan</h2>
      <Choice options={ROOMS} value={name} onChange={setName} name="Room" />
      <PhotoPicker files={files} onChange={setFiles} compact />
      <Field label="Is room ke baare mein batao (zaroori)" hint="Kya rakha hai, kahan jagah khaali hai, kya kam hai.">
        <MicButton onText={(t) => setDesc((d) => (d ? d + " " : "") + t)} label="Bol ke batao" />
        <textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Upar wali shelf khaali hai, ek purani mixie hai, microwave nahi hai." />
      </Field>
      {error && <p className="error-note">{error}</p>}
      {!analysis && (
        <button type="button" className="btn btn-primary" onClick={scan} disabled={busy}>
          {busy ? <Rotator lines={["Didi room **naap** rahi hai...", "Almirah ke **andar** jhaank rahe hain..."]} every={1600} /> : "Scan karo"}
        </button>
      )}
      {analysis && (
        <div className="stack pop-in">
          <div className="bubble-row">
            <Didi size={40} />
            <div className="bubble bubble-didi">{analysis.summary}</div>
          </div>
          <RoomFacts analysis={analysis} />
          {analysis.questions.map((q, i) => (
            <Field key={i} label={q.question}>
              <input value={answers[i] || ""} onChange={(e) => setAnswers({ ...answers, [i]: e.target.value })} />
            </Field>
          ))}
          <Field label="Kul mila ke yahan jagah kitni hai?">
            <Choice options={SPACE} value={answers.space} onChange={(v) => setAnswers({ ...answers, space: v })} name="Space" />
          </Field>
          <button type="button" className="btn btn-primary" onClick={save}>
            Room save karo
          </button>
        </div>
      )}
    </section>
  );
}

const itemLabel = (it) => {
  const name = it.name || it.itemType.replace(/_/g, " ");
  const colour = it.colour && !name.toLowerCase().includes(it.colour.toLowerCase()) ? `${it.colour} ` : "";
  const age = it.condition === "worn" ? " (ghisa hua)" : it.condition === "old" ? " (purana)" : "";
  return `${it.count > 1 ? it.count + " " : ""}${colour}${name}${age}`;
};

function RoomFacts({ analysis, learned }) {
  return (
    <div className="room-facts">
      {analysis.storage?.length > 0 && (
        <p className="row-wrap">
          {analysis.storage.map((s, i) => (
            <span key={i} className={`chip chip-space-${s.free}`}>
              {s.spot}: {SPACE.find((x) => x.value === s.free)?.label}
            </span>
          ))}
        </p>
      )}
      {analysis.itemsSeen?.length > 0 && (
        <p className="hint">
          Dikh raha hai:{" "}
          {analysis.itemsSeen.map(itemLabel).join(", ")}
        </p>
      )}
      {learned?.needs?.length > 0 && (
        <p className="hint">
          <Emph text={`Aapke jawab se: ghar ko **${learned.needs.map((n) => n.replace(/_/g, " ")).join(", ")}** chahiye. Aisa gift aaya toh Didi rakhegi.`} />
        </p>
      )}
      {analysis.colourIdeas?.length > 0 && (
        <div className="colour-ideas">
          <p className="field-label">Rang ke ideas</p>
          <ul className="reasons">
            {analysis.colourIdeas.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Rooms() {
  const rooms = useAsync(() => get("/api/rooms").then((r) => r.rooms), []);
  return (
    <div className="stack">
      <p className="hint">
        <Emph text="Kitchen aur almirah ki photo do, aur **bol ke** batao kya hai. Didi dekhegi kahan jagah hai aur kya pehle se hai (jaise **3 blue kurti**)." />
      </p>
      <RoomScan onSaved={rooms.reload} />
      {rooms.loading && <Spinner />}
      {(rooms.data || []).map((r) => (
        <section key={r.id} className="card room pop-in">
          <div className="room-head">
            {r.photoUrls?.[0] && <img src={r.photoUrls[0]} alt="" />}
            <div>
              <p className="place-name">{r.name}</p>
              <p className="hint">{r.analysis.summary}</p>
            </div>
            <button
              type="button"
              className="link-btn danger"
              onClick={async () => {
                await del(`/api/rooms/${r.id}`);
                rooms.reload();
              }}
            >
              Hatao
            </button>
          </div>
          <RoomFacts analysis={r.analysis} learned={r.learned} />
        </section>
      ))}
    </div>
  );
}

function Family() {
  const data = useAsync(() => get("/api/people"), []);
  const [f, setF] = useState({ name: "", relation: "", householdId: "", householdName: "", closeness: "family" });
  const [error, setError] = useState("");
  if (data.loading && !data.data) return <Spinner />;
  if (data.error) return <ErrorNote error={data.error} onRetry={data.reload} />;
  const { people, households } = data.data;
  const add = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await post("/api/people", f);
      toast(`**${f.name}** family mein add!`);
      setF({ name: "", relation: "", householdId: "", householdName: "", closeness: "family" });
      data.reload();
    } catch (err) {
      setError(err.message);
    }
  };
  return (
    <div className="stack">
      <p className="hint">
        <Emph text="Ek parivaar ke log ek group mein. Isse Didi kabhi **unka hi gift** unke ghar wapas nahi bhejegi." />
      </p>
      <form className="card stack" onSubmit={add}>
        <div className="grid-2">
          <Field label="Naam">
            <input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Mausa ji" />
          </Field>
          <Field label="Rishta">
            <input value={f.relation} onChange={(e) => setF({ ...f, relation: e.target.value })} placeholder="mausa" />
          </Field>
        </div>
        <Field label="Kis parivaar se?">
          <select value={f.householdId} onChange={(e) => setF({ ...f, householdId: e.target.value })}>
            <option value="">Naya parivaar...</option>
            {households.map((h) => (
              <option key={h.id} value={h.id}>
                {h.name}
              </option>
            ))}
          </select>
          {!f.householdId && <input value={f.householdName} onChange={(e) => setF({ ...f, householdName: e.target.value })} placeholder="Mausi ji ka parivaar" />}
        </Field>
        <Field label="Kitne close?">
          <Choice options={CLOSENESS} value={f.closeness} onChange={(v) => setF({ ...f, closeness: v })} name="Closeness" />
        </Field>
        {error && <p className="error-note">{error}</p>}
        <button className="btn btn-primary">Add karo</button>
      </form>
      {households.map((h) => (
        <section key={h.id} className="card family pop-in">
          <p className="place-name">{h.name}</p>
          <ul className="people">
            {people
              .filter((p) => p.householdId === h.id)
              .map((p) => (
                <li key={p.id}>
                  <span>
                    {p.name} {p.relation && <span className="hint">({p.relation})</span>}
                  </span>
                  <span className={`chip chip-close-${p.closeness}`}>{CLOSENESS.find((c) => c.value === p.closeness)?.label}</span>
                  <button
                    type="button"
                    className="link-btn danger"
                    aria-label={`Remove ${p.name}`}
                    onClick={async () => {
                      await del(`/api/people/${p.id}`);
                      data.reload();
                    }}
                  >
                    ×
                  </button>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export default function Ghar() {
  const [tab, setTab] = useState(() => (window.location.hash.includes("rooms") ? "rooms" : window.location.hash.includes("family") ? "family" : "ghar"));
  return (
    <div className="page">
      <h1 className="page-title">Ghar & family</h1>
      <div className="seg" role="tablist" aria-label="Sections">
        {[
          ["ghar", "Ghar"],
          ["rooms", "Room scan"],
          ["family", "Family"],
        ].map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
            {label}
          </button>
        ))}
      </div>
      {tab === "ghar" && <Profile />}
      {tab === "rooms" && <Rooms />}
      {tab === "family" && <Family />}
    </div>
  );
}
