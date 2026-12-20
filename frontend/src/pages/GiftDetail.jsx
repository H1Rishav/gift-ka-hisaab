import { useState } from "react";
import Bin, { BIN_LABELS } from "../art/Bins.jsx";
import { GiftToken, tokenFor } from "../art/Gifts.jsx";
import Icon from "../art/NavIcons.jsx";
import { Emph, ErrorNote, Spinner, StatusChip, toast } from "../components/Fun.jsx";
import { del, get, patch, post } from "../lib/api.js";
import { go, niceDate, rupees, useAsync } from "../lib/hooks.js";

function DonatePanel({ gid }) {
  const res = useAsync(() => get(`/api/gifts/${gid}/donate`), [gid]);
  if (res.loading) return <Spinner label="Paas ki **daan** wali jagah dhoondh rahe hain..." />;
  if (res.error) return <ErrorNote error={res.error} onRetry={res.reload} />;
  const { places, home } = res.data;
  return (
    <div className="stack">
      {!home.city && (
        <a className="nudge" href="#/app/ghar">
          Ghar mein city aur location daalo, tab drive time sahi aayega.
        </a>
      )}
      {places.map((p) => (
        <div key={p.id} className="card place pop-in">
          <div>
            <p className="place-name">
              {p.name} {p.verified ? <span className="badge">Checked</span> : <span className="badge badge-soft">Map se</span>}
            </p>
            <p className="hint">{p.address}</p>
            {p.note && <p className="hint">{p.note}</p>}
            <p className="row-wrap">
              {p.phone && (
                <a className="link-btn" href={`tel:${p.phone}`}>
                  Call {p.phone}
                </a>
              )}
              {p.link && (
                <a className="link-btn" href={p.link} target="_blank" rel="noreferrer">
                  Website
                </a>
              )}
              {p.lat && (
                <a className="link-btn" href={`https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lng}`} target="_blank" rel="noreferrer">
                  Directions
                </a>
              )}
            </p>
          </div>
          <div className="drive">
            {p.mode === "pickup" ? (
              "Ghar se pickup"
            ) : p.drive ? (
              <>
                <Icon name="pin" size={18} /> {p.drive.minutes} min{p.drive.source === "estimate" ? " (approx)" : ""}
              </>
            ) : (
              "Call karke pucho"
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function ListingPanel({ gift, onDone }) {
  const [busy, setBusy] = useState(false);
  const [listing, setListing] = useState(gift.listing || null);
  const write = async () => {
    setBusy(true);
    try {
      setListing(await post(`/api/gifts/${gift.id}/listing`));
      onDone?.();
    } catch (e) {
      toast(e.message, "error");
    }
    setBusy(false);
  };
  const text = listing ? `${listing.title}\n\n${listing.description}\n\nPrice: ${rupees(listing.price)}` : "";
  return listing ? (
    <div className="card listing pop-in">
      <p className="place-name">{listing.title}</p>
      <p className="pre">{listing.description}</p>
      <p className="listing-price">{rupees(listing.price)}</p>
      <p className="hint">Listing mein giver ka naam kabhi nahi aata. Privacy pakki.</p>
      <div className="row">
        <button type="button" className="btn btn-secondary" onClick={() => navigator.clipboard?.writeText(text).then(() => toast("Copy ho gaya!"))}>
          Copy listing
        </button>
        <button type="button" className="btn btn-ghost" onClick={write} disabled={busy}>
          Naya likho
        </button>
      </div>
    </div>
  ) : (
    <button type="button" className="btn btn-primary" onClick={write} disabled={busy}>
      {busy ? "Likh rahe hain..." : "Bechne ki listing likho"}
    </button>
  );
}

function RegiftPanel({ gift }) {
  // Only functions where this kind of gift fits: shaadis and the like, and festivals where it is a usual gift.
  const events = useAsync(
    () => get("/api/events").then((r) => r.events.filter((e) => !e.festival || (e.giftCategories || []).includes(gift.category)).slice(0, 5)),
    [gift.category],
  );
  if (events.loading) return <Spinner />;
  return (
    <div className="event-list">
      {!events.data?.length && <p className="hint">Abhi koi function nahi jahan yeh de sako. Shaadi ya griha pravesh add karo.</p>}
      {(events.data || []).map((e) => (
        <a key={e.id} href={`#/app/event/${e.id}`} className="event-row">
          <span className="date-block">
            <b>{niceDate(e.date, { day: "numeric" })}</b>
            {niceDate(e.date, { month: "short" })}
          </span>
          <span>
            <span className="event-title">{e.title}</span>
            <span className="hint">{e.festival ? "Tyohaar" : e.hostName ? `${e.hostName} ke yahan` : ""}</span>
          </span>
          <span className="link-btn">Yahan du?</span>
        </a>
      ))}
      <a className="link-btn" href="#/app/calendar">
        + Naya function add karo
      </a>
    </div>
  );
}

export default function GiftDetail({ id }) {
  const g = useAsync(() => get(`/api/gifts/${id}`), [id]);
  const [busy, setBusy] = useState(false);
  if (g.loading && !g.data) return <Spinner />;
  if (g.error) return <ErrorNote error={g.error} onRetry={g.reload} />;
  const gift = g.data;

  const choose = async (status) => {
    setBusy(true);
    try {
      const updated = await patch(`/api/gifts/${id}`, { status });
      g.setData({ ...gift, ...updated });
      toast(`**${BIN_LABELS[status] || status}**! Done.`);
    } catch (e) {
      toast(e.message, "error");
    }
    setBusy(false);
  };

  const remove = async () => {
    if (!window.confirm(`${gift.name} ko pile se hatana hai?`)) return;
    await del(`/api/gifts/${id}`);
    toast("Hata diya.");
    go("/app");
  };

  const action = gift.status;
  return (
    <div className="page gift-page">
      <a className="link-btn" href="#/app">
        <Icon name="back" size={18} /> Pile
      </a>
      <div className="gift-hero">
        <div className="gift-hero-photo pop-in">
          {gift.photoUrl ? <img src={gift.photoUrl} alt={gift.name} /> : <GiftToken type={tokenFor(gift)} size={140} />}
        </div>
        <div>
          <StatusChip status={gift.status} />
          <h1 className="page-title">{gift.name}</h1>
          <p className="hint">
            {gift.giver ? `${gift.giver.name}${gift.giver.relation ? ` (${gift.giver.relation})` : ""} se` : gift.giverName || "Giver pata nahi"} · ~{rupees(gift.priceMid)}
            {gift.priceSource === "guide" ? " (rough guide)" : " (estimate)"}
          </p>
          <p className="hint">{[gift.brand, gift.colour, gift.size, gift.condition === "sealed" ? "sealed" : gift.condition].filter(Boolean).join(" · ")}</p>
          {gift.givenTo && <p className="badge">De diya: {gift.givenTo.eventTitle}</p>}
        </div>
      </div>

      {gift.decision && (
        <section className="card decision pop-in">
          <div className="decision-head">
            <Bin type={gift.decision.action} size={56} />
            <h2 className="block-title">
              <Emph text={`Didi ka faisla: **${BIN_LABELS[gift.decision.action]}**`} />
            </h2>
          </div>
          <ul className="reasons">
            {gift.decision.reasons.map((r, i) => (
              <li key={i}>{r.text}</li>
            ))}
          </ul>
          {gift.decision.notes?.map((n, i) => (
            <p key={i} className="value-note">
              {n}
            </p>
          ))}
        </section>
      )}

      <section>
        <h2 className="block-title">{gift.decision ? "Apna faisla badlo" : "Iska kya karein?"}</h2>
        <div className="bins-row">
          {["keep", "regift", "sell", "donate"].map((b) => (
            <button key={b} type="button" className={`bin-btn ${action === b ? "on" : ""}`} onClick={() => choose(b)} disabled={busy}>
              <Bin type={b} size={48} />
              <span>{BIN_LABELS[b]}</span>
            </button>
          ))}
        </div>
      </section>

      {action === "sell" && (
        <section className="stack">
          <h2 className="block-title">Bechne ke liye</h2>
          <ListingPanel gift={gift} />
          <button type="button" className="link-btn" onClick={() => choose("sold")}>
            Bik gaya? Mark karo
          </button>
        </section>
      )}
      {action === "donate" && (
        <section className="stack">
          <h2 className="block-title">Kahan daan karein</h2>
          <DonatePanel gid={id} />
          <button type="button" className="link-btn" onClick={() => choose("donated")}>
            Daan kar diya? Mark karo
          </button>
        </section>
      )}
      {action === "regift" && (
        <section className="stack">
          <h2 className="block-title">Kis function mein aage du?</h2>
          <RegiftPanel gift={gift} />
        </section>
      )}

      <button type="button" className="link-btn danger" onClick={remove}>
        <Icon name="trash" size={18} /> Pile se hatao
      </button>
    </div>
  );
}
