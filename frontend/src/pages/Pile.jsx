import { useState } from "react";
import Bin, { BIN_LABELS } from "../art/Bins.jsx";
import { GiftPile, GiftToken, tokenFor } from "../art/Gifts.jsx";
import Icon from "../art/NavIcons.jsx";
import Petals from "../art/Petals.jsx";
import { Emph, ErrorNote, JumpyText, Spinner, StatusChip, STATUS, toast } from "../components/Fun.jsx";
import { get, post } from "../lib/api.js";
import { niceDate, rupees, useAsync } from "../lib/hooks.js";

const FILTERS = ["all", "keep", "regift", "sell", "donate", "given", "unsorted"];

export function GiftCard({ gift, i = 0 }) {
  const reason = gift.decision?.summary || gift.decision?.reasons?.[0]?.text;
  return (
    <a href={`#/app/gift/${gift.id}`} className="gift-card pop-in" style={{ animationDelay: `${Math.min(i, 8) * 45}ms` }}>
      <div className="gift-photo">
        {gift.photoUrl ? <img src={gift.photoUrl} alt="" loading="lazy" /> : <GiftToken type={tokenFor(gift)} size={72} />}
        <StatusChip status={gift.status} />
      </div>
      <div className="gift-body">
        <p className="gift-name">{gift.name}</p>
        <p className="hint">
          {gift.giverName ? `${gift.giverName} se` : "Giver pata nahi"} · ~{rupees(gift.priceMid)}
        </p>
        {reason && <p className="gift-reason">{reason}</p>}
      </div>
    </a>
  );
}

export function Changes({ changes }) {
  if (!changes?.length) return null;
  return (
    <section className="card changes pop-in">
      <h2 className="block-title">Pile mein badlaav</h2>
      <ul className="change-list">
        {changes.map((c) => (
          <li key={c.id}>
            <a href={`#/app/gift/${c.id}`}>
              <b>{c.name}</b>: {c.from} → <span className={`chip chip-${c.action}`}>{c.to}</span>
            </a>
            <span className="hint">{c.why}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function HomeItems({ items, onDone }) {
  if (!items?.length) return null;
  return (
    <section className="card home-items pop-in">
      <h2 className="block-title">Ghar ka purana saamaan</h2>
      <p className="hint">Naye gifts ne inki jagah le li. Inka kya karna hai:</p>
      <ul className="change-list">
        {items.map((h) => (
          <li key={h.id} className="home-item">
            <Bin type={h.action} size={40} />
            <span>
              <b>{h.name}</b> {h.room && <span className="hint">({h.room})</span>}
              <span className="hint">{h.why}</span>
            </span>
            {onDone && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onDone(h.id)}>
                Ho gaya
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Checklist({ d }) {
  const steps = [
    { done: !!(d.profile.setupDone && d.profile.city), title: "Ghar set karo", text: "City, kitne log, kya nahi hai. 1 minute.", href: "#/app/ghar" },
    { done: d.rooms > 0, title: "Kitchen ya almirah scan karo", text: "Photo + bolo kya hai. Purana saamaan bhi pakda jayega.", href: "#/app/ghar?rooms" },
    { done: d.total > 0, title: "Pehla gift add karo", text: "Bas bolo: “Yeh cooker Bua ji ne diya”.", href: "#/app/add" },
  ];
  if (steps.every((s) => s.done)) return null;
  const n = steps.filter((s) => s.done).length;
  return (
    <section className="card checklist pop-in">
      <h2 className="block-title">Shuru karo: {n}/3 ho gaya</h2>
      <ol className="steps-list">
        {steps.map((s) => (
          <li key={s.title} className={s.done ? "done" : ""}>
            <span className="tick">{s.done ? <Icon name="check" size={16} /> : null}</span>
            <a href={s.href}>
              <b>{s.title}</b>
              <span className="hint">{s.text}</span>
            </a>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function Pile() {
  const dash = useAsync(() => get("/api/me"), []);
  const gifts = useAsync(() => get("/api/gifts").then((r) => r.gifts), []);
  const [filter, setFilter] = useState("all");
  const [sorting, setSorting] = useState(false);
  const [done, setDone] = useState(null);

  const sortNow = async () => {
    setSorting(true);
    try {
      const res = await post("/api/sort");
      setDone(res);
      await Promise.all([gifts.reload(), dash.reload()]);
      if (!res.changes.length) toast("Sab pehle se sahi jagah hai!");
    } catch (e) {
      toast(e.message, "error");
    }
    setSorting(false);
  };

  const homeDone = async (id) => {
    await post(`/api/home-items/${id}/done`, { done: true }).catch(() => {});
    toast("Badhiya! Ghar halka ho gaya.");
    dash.reload();
  };

  if (dash.loading && !dash.data) return <Spinner label="Pile **gin** rahe hain..." />;
  if (dash.error) return <ErrorNote error={dash.error} onRetry={dash.reload} />;

  const d = dash.data;
  const list = (gifts.data || []).filter((g) => filter === "all" || g.status === filter);
  const name = (d.profile.displayName || "").trim();

  return (
    <div className="page pile-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">{name ? `${name} ka gift pile` : "Aapka gift pile"}</h1>
          <p className="hint">
            {d.total} gifts · lagbhag {rupees(d.estimatedValue)} ka saamaan
          </p>
        </div>
        <a className="btn btn-primary" href="#/app/add">
          + Gift add karo
        </a>
      </div>

      <Checklist d={d} />

      {d.total === 0 ? (
        <div className="empty pop-in">
          <GiftPile className="empty-art" />
          <h2>Pile khaali hai!</h2>
          <p>Pehla gift add karo. Photo kheencho ya bas bolo kya mila.</p>
          <a className="btn btn-primary" href="#/app/add">
            Pehla gift add karo
          </a>
        </div>
      ) : (
        <>
          <div className="stats">
            {["keep", "regift", "sell", "donate", "given"].map((s) => (
              <button key={s} type="button" className={`stat stat-${s} ${filter === s ? "on" : ""}`} onClick={() => setFilter(filter === s ? "all" : s)}>
                <span className="stat-label">{STATUS[s]}</span>
                <span className="stat-value">{d.counts[s] || 0}</span>
              </button>
            ))}
          </div>

          <HomeItems items={d.home} onDone={homeDone} />

          <div className={`sort-cta ${done ? "sort-done" : ""}`}>
            {done && <Petals count={22} mode="burst" seed={done.changed.length + 2} />}
            {done ? (
              <JumpyText text={done.changes.length ? `**${done.changes.length}** gifts ki jagah badli. ${done.message}` : done.message} className="sort-msg" />
            ) : (
              <p className="sort-msg">
                <Emph text={d.counts.unsorted ? `**${d.counts.unsorted}** gifts sort hone baaki hain.` : "Har naye gift pe Didi **pile khud** update karti hai."} />
              </p>
            )}
            <button type="button" className="btn btn-primary" onClick={sortNow} disabled={sorting}>
              {sorting ? "Didi soch rahi hai..." : d.counts.unsorted ? "Pile sort karo" : "Dobara check karo"}
            </button>
          </div>
          {done && <Changes changes={done.changes} />}

          <div className="filters" role="group" aria-label="Filter gifts">
            {FILTERS.filter((f) => f === "all" || f === filter || (d.counts[f] || 0) > 0).map((f) => (
              <button key={f} type="button" className={`choice ${filter === f ? "on" : ""}`} onClick={() => setFilter(f)}>
                {f === "all" ? `Sab (${d.total})` : `${STATUS[f]} (${d.counts[f] || 0})`}
              </button>
            ))}
          </div>

          {gifts.loading && !gifts.data ? (
            <Spinner />
          ) : list.length ? (
            <div className="gift-grid">
              {list.map((g, i) => (
                <GiftCard key={g.id} gift={g} i={i} />
              ))}
            </div>
          ) : (
            <p className="empty-inline">Is filter mein koi gift nahi.</p>
          )}
        </>
      )}

      {d.events?.length > 0 && (
        <section className="side-block">
          <h2 className="block-title">Aane wale functions</h2>
          <div className="event-list">
            {d.events.map((e) => (
              <a key={e.id} href={`#/app/event/${e.id}`} className="event-row">
                <span className={`date-block ${e.festival ? "date-fest" : ""}`}>
                  <b>{niceDate(e.date, { day: "numeric" })}</b>
                  {niceDate(e.date, { month: "short" })}
                </span>
                <span>
                  <span className="event-title">{e.title}</span>
                  <span className="hint">{e.festival ? "Tyohaar" : e.hostName ? `${e.hostName} ke yahan` : ""}</span>
                </span>
                <span className="link-btn">Kya du?</span>
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export { BIN_LABELS };
