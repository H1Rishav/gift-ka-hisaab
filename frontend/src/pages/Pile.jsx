import { useState } from "react";
import { GiftPile, GiftToken, tokenFor } from "../art/Gifts.jsx";
import Petals from "../art/Petals.jsx";
import { Emph, ErrorNote, JumpyText, Spinner, StatusChip, STATUS, toast } from "../components/Fun.jsx";
import { get, post } from "../lib/api.js";
import { niceDate, rupees, useAsync } from "../lib/hooks.js";

const FILTERS = ["all", "unsorted", "keep", "regift", "sell", "donate", "given"];

export function GiftCard({ gift, i = 0 }) {
  const reason = gift.decision?.reasons?.[gift.decision.reasons.length - 1]?.text;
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
      if (!res.changed.length) toast("Sab pehle se sorted hai!");
    } catch (e) {
      toast(e.message, "error");
    }
    setSorting(false);
  };

  if (dash.loading && !dash.data) return <Spinner label="Pile **gin** rahe hain..." />;
  if (dash.error) return <ErrorNote error={dash.error} onRetry={dash.reload} />;

  const d = dash.data;
  const list = (gifts.data || []).filter((g) => filter === "all" || g.status === filter);
  const unsorted = d.counts.unsorted || 0;

  return (
    <div className="page pile-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">Aapka gift pile</h1>
          <p className="hint">
            {d.total} gifts · lagbhag {rupees(d.estimatedValue)} ka maal
          </p>
        </div>
        <a className="btn btn-primary" href="#/app/add">
          + Gift add karo
        </a>
      </div>

      {!d.profile.setupDone && d.total > 0 && (
        <a className="nudge pop-in" href="#/app/ghar">
          <Emph text="Ghar ka **setup** karo: city, kitne log, kya nahi hai. Sorting aur sahi hogi." />
        </a>
      )}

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
            {["unsorted", "keep", "regift", "sell", "donate"].map((s) => (
              <button key={s} type="button" className={`stat stat-${s} ${filter === s ? "on" : ""}`} onClick={() => setFilter(filter === s ? "all" : s)}>
                <span className="stat-label">{STATUS[s]}</span>
                <span className="stat-value">{d.counts[s] || 0}</span>
              </button>
            ))}
          </div>

          <div className={`sort-cta ${done ? "sort-done" : ""}`}>
            {done && <Petals count={22} mode="burst" seed={done.changed.length + 2} />}
            {done ? (
              <JumpyText text={done.message} className="sort-msg" />
            ) : (
              <p className="sort-msg">
                <Emph text={unsorted ? `**${unsorted}** gifts sort hone ka intezaar kar rahe hain.` : "Sab sorted hai. Naye gifts aaye toh phir sort karo."} />
              </p>
            )}
            <button type="button" className="btn btn-primary" onClick={sortNow} disabled={sorting}>
              {sorting ? "Didi soch rahi hai..." : done ? "Phir se sort karo" : "Pile sort karo"}
            </button>
          </div>

          <div className="filters" role="group" aria-label="Filter gifts">
            {FILTERS.map((f) => (
              <button key={f} type="button" className={`choice ${filter === f ? "on" : ""}`} onClick={() => setFilter(f)}>
                {f === "all" ? "Sab" : STATUS[f]}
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
                <span className="date-block">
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
