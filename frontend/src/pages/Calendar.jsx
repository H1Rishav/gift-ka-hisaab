import { useState } from "react";
import { GiftToken, tokenFor } from "../art/Gifts.jsx";
import Icon from "../art/NavIcons.jsx";
import { Didi, Masi } from "../art/People.jsx";
import Petals from "../art/Petals.jsx";
import { Emph, ErrorNote, JumpyText, Spinner, toast } from "../components/Fun.jsx";
import { Choice, Field } from "../components/Inputs.jsx";
import { del, get, post } from "../lib/api.js";
import { go, niceDate, useAsync } from "../lib/hooks.js";

const TYPES = [
  { value: "griha_pravesh", label: "Griha pravesh" },
  { value: "wedding", label: "Shaadi" },
  { value: "birthday", label: "Birthday" },
  { value: "baby_shower", label: "Godh bharai" },
  { value: "anniversary", label: "Anniversary" },
  { value: "other", label: "Kuch aur" },
];

function AddEvent({ people, onSaved }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ title: "", date: "", type: "griha_pravesh", hostPersonId: "", hostName: "" });
  const [error, setError] = useState("");
  const save = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const ev = await post("/api/events", f);
      toast(`**${ev.title}** calendar mein!`);
      setOpen(false);
      setF({ title: "", date: "", type: "griha_pravesh", hostPersonId: "", hostName: "" });
      onSaved(ev);
    } catch (err) {
      setError(err.message);
    }
  };
  if (!open)
    return (
      <button type="button" className="btn btn-primary" onClick={() => setOpen(true)}>
        + Function add karo
      </button>
    );
  return (
    <form className="card stack pop-in" onSubmit={save}>
      <Field label="Kya hai?">
        <input required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="Mausi ji ka griha pravesh" />
      </Field>
      <div className="grid-2">
        <Field label="Kab?">
          <input type="date" required value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
        </Field>
        <Field label="Kiske yahan?">
          {people.length ? (
            <select
              value={f.hostPersonId}
              onChange={(e) => setF({ ...f, hostPersonId: e.target.value, hostName: people.find((p) => p.id === e.target.value)?.name || "" })}
            >
              <option value="">Naya naam likho...</option>
              {people.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          ) : null}
          {!f.hostPersonId && <input value={f.hostName} onChange={(e) => setF({ ...f, hostName: e.target.value })} placeholder="Mausi ji" />}
        </Field>
      </div>
      <Field label="Type">
        <Choice options={TYPES} value={f.type} onChange={(v) => setF({ ...f, type: v })} name="Event type" />
      </Field>
      {error && <p className="error-note">{error}</p>}
      <div className="row">
        <button className="btn btn-primary">Save</button>
        <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export default function Calendar() {
  const events = useAsync(() => get("/api/events").then((r) => r.events), []);
  const people = useAsync(() => get("/api/people").then((r) => r.people), []);
  if (events.loading && !events.data) return <Spinner />;
  if (events.error) return <ErrorNote error={events.error} onRetry={events.reload} />;
  const byMonth = {};
  for (const e of events.data) {
    const m = niceDate(e.date, { month: "long", year: "numeric" });
    (byMonth[m] = byMonth[m] || []).push(e);
  }
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1 className="page-title">Shaadi season calendar</h1>
          <p className="hint">Function mark karo, Didi batayegi kya dena hai aur kya nahi.</p>
        </div>
      </div>
      <AddEvent people={people.data || []} onSaved={() => events.reload()} />
      {Object.entries(byMonth).map(([month, list]) => (
        <section key={month} className="month">
          <h2 className="block-title">{month}</h2>
          <div className="event-list">
            {list.map((e, i) => (
              <a key={e.id} href={`#/app/event/${e.id}`} className="event-row pop-in" style={{ animationDelay: `${i * 40}ms` }}>
                <span className={`date-block ${e.festival ? "date-fest" : ""}`}>
                  <b>{niceDate(e.date, { day: "numeric" })}</b>
                  {niceDate(e.date, { weekday: "short" })}
                </span>
                <span>
                  <span className="event-title">{e.title}</span>
                  <span className="hint">
                    {e.festival ? "Tyohaar" : TYPES.find((t) => t.value === e.type)?.label}
                    {e.hostName && !e.festival ? ` · ${e.hostName} ke yahan` : ""}
                    {e.givenGiftIds?.length ? ` · ${e.givenGiftIds.length} gift diya` : ""}
                  </span>
                </span>
                <span className="link-btn">Kya du?</span>
              </a>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

export function EventDetail({ id }) {
  const q = useAsync(() => get(`/api/events/${id}/questions`), [id]);
  const [answers, setAnswers] = useState(null);
  const [step, setStep] = useState(0);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [given, setGiven] = useState(null);

  if (q.loading && !q.data) return <Spinner />;
  if (q.error) return <ErrorNote error={q.error} onRetry={q.reload} />;
  const { event, questions } = q.data;
  const a = answers || q.data.answers || {};
  const setA = (k, v) => setAnswers({ ...a, [k]: v });

  const suggest = async () => {
    setBusy(true);
    try {
      setResult(await post(`/api/events/${id}/suggest`, { answers: a }));
    } catch (e) {
      toast(e.message, "error");
    }
    setBusy(false);
  };

  const give = async (giftId, name) => {
    try {
      await post(`/api/events/${id}/give`, { giftId });
      setGiven(name);
      toast(`**${name}** de diya! Ab yeh repeat nahi hoga.`);
    } catch (e) {
      toast(e.message, "error");
    }
  };

  const remove = async () => {
    await del(`/api/events/${id}`);
    go("/app/calendar");
  };

  const shown = questions.slice(0, step + 1);
  return (
    <div className="page event-page">
      <a className="link-btn" href="#/app/calendar">
        <Icon name="back" size={18} /> Calendar
      </a>
      <div className="event-hero">
        <span className={`date-block date-big ${event.festival ? "date-fest" : ""}`}>
          <b>{niceDate(event.date, { day: "numeric" })}</b>
          {niceDate(event.date, { month: "short" })}
        </span>
        <div>
          <h1 className="page-title">{event.title}</h1>
          <p className="hint">{event.festival ? "Tyohaar" : event.hostName ? `${event.hostName} ke yahan` : ""}</p>
        </div>
      </div>

      <section className="interview">
        {shown.map((qq, i) => (
          <div key={qq.id} className="ask-block pop-in">
            <div className="bubble-row">
              <Didi size={40} />
              <div className="bubble bubble-didi">
                <Emph text={qq.question} />
              </div>
            </div>
            {qq.type === "multi" && !qq.options.length ? (
              <p className="hint">
                {qq.emptyHint} <a href="#/app/ghar">Family add karo</a>
              </p>
            ) : (
              <Choice
                name={qq.question}
                multi={qq.type === "multi"}
                options={qq.options}
                value={a[qq.id] ?? (qq.type === "multi" ? [] : undefined)}
                onChange={(v) => {
                  setA(qq.id, v);
                  if (qq.type !== "multi" && i === step && step < questions.length - 1) setStep(step + 1);
                }}
              />
            )}
            {qq.type === "multi" && i === step && step < questions.length - 1 && (
              <button type="button" className="link-btn" onClick={() => setStep(step + 1)}>
                Aage chalo
              </button>
            )}
          </div>
        ))}
        <div className="row">
          <button type="button" className="btn btn-primary" onClick={suggest} disabled={busy}>
            {busy ? "Soch rahi hoon..." : "Didi, kya du?"}
          </button>
          {step < questions.length - 1 && (
            <button type="button" className="btn btn-ghost" onClick={() => setStep(questions.length - 1)}>
              Saare sawaal dikhao
            </button>
          )}
        </div>
      </section>

      {result && (
        <section className="stack results">
          {given && <Petals count={20} mode="burst" seed={7} />}
          {result.message && <JumpyText text={result.message} className="reaction-text" />}
          {result.picks.map((p, i) => (
            <div key={p.giftId} className="card pick pop-in" style={{ animationDelay: `${i * 90}ms` }}>
              <div className="pick-photo">{p.photoUrl ? <img src={p.photoUrl} alt="" /> : <GiftToken type={tokenFor({ itemType: p.name })} size={64} />}</div>
              <div>
                <p className="place-name">
                  {i === 0 && <span className="badge">Best pick</span>} {p.name}
                </p>
                <ul className="reasons">
                  {p.why.map((w, j) => (
                    <li key={j}>{w}</li>
                  ))}
                </ul>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => give(p.giftId, p.name)} disabled={!!given}>
                  {given === p.name ? "De diya!" : "Yeh de diya"}
                </button>
              </div>
            </div>
          ))}
          {result.skipped?.length > 0 && (
            <div className="card skipped">
              <Masi className="skipped-masi" />
              <div>
                <p className="place-name">Inko nahi denge</p>
                <ul className="reasons">
                  {result.skipped.map((s) => (
                    <li key={s.giftId}>
                      <s>{s.name}</s>: {s.why}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </section>
      )}

      {!event.festival && (
        <button type="button" className="link-btn danger" onClick={remove}>
          Event hatao
        </button>
      )}
    </div>
  );
}
