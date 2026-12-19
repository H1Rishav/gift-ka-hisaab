import { useRef } from "react";
import Bin, { BIN_LABELS } from "../art/Bins.jsx";
import Couple from "../art/Couple.jsx";
import { GiftPile, GiftToken } from "../art/Gifts.jsx";
import Icon from "../art/NavIcons.jsx";
import { Didi, Masi } from "../art/People.jsx";
import Petals from "../art/Petals.jsx";
import { Logo } from "../components/Shell.jsx";
import { Emph, Rotator } from "../components/Fun.jsx";
import { currentSession } from "../lib/auth.js";
import { reducedMotion, useReveal, useScrollProgress } from "../lib/hooks.js";

const SCENE = [
  { type: "cooker", bin: "keep" },
  { type: "mixie", bin: "regift" },
  { type: "kurti", bin: "donate" },
  { type: "box", bin: "sell" },
  { type: "plates", bin: "keep" },
  { type: "mixie", bin: "sell" },
  { type: "saree", bin: "regift" },
  { type: "clock", bin: "donate" },
  { type: "coin", bin: "keep" },
];
const BINS = ["keep", "regift", "sell", "donate"];
const CAPTIONS = [
  [0, "Yeh hai aapka shaadi ka **pile**. Teen mixie, do dinner set, ek Dyson."],
  [0.22, "Didi har gift ko **dhyaan se** dekhti hai..."],
  [0.5, "...aur sahi **darwaze** mein bhejti hai. Bina drama."],
  [0.86, "Pile **sorted**! Almirah ne raahat ki saans li."],
];

const clamp = (v) => Math.max(0, Math.min(1, v));
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

function PileScene() {
  const ref = useRef(null);
  const stage = useRef(null);
  const itemEls = useRef([]);
  const binEls = useRef([]);
  const countEls = useRef([]);
  const captionEl = useRef(null);
  const lastCaption = useRef(-1);

  useScrollProgress(ref, (raw) => {
    const st = stage.current;
    if (!st) return;
    const p = reducedMotion() ? 1 : raw;
    const w = st.clientWidth;
    const h = st.clientHeight;
    const counts = { keep: 0, regift: 0, sell: 0, donate: 0 };
    SCENE.forEach((g, i) => {
      const el = itemEls.current[i];
      if (!el) return;
      const col = BINS.indexOf(g.bin);
      const sx = w * 0.5 + ((i % 3) - 1) * Math.min(70, w * 0.12) + (i % 2 ? 14 : -10);
      const sy = h * 0.36 + Math.floor(i / 3) * 54;
      const ex = w * (0.125 + col * 0.25);
      const ey = h * 0.74;
      const t0 = 0.12 + i * 0.075;
      const local = clamp((p - t0) / 0.16);
      const e = easeInOut(local);
      const x = sx + (ex - sx) * e;
      const y = sy + (ey - sy) * e - Math.sin(Math.PI * local) * Math.min(120, h * 0.15);
      const rot = (i % 2 ? -1 : 1) * (12 * (1 - local) + Math.sin(Math.PI * local) * 40);
      const scale = 1 - 0.35 * local;
      el.style.transform = `translate(${x - 38}px, ${y - 38}px) rotate(${rot}deg) scale(${scale})`;
      el.style.opacity = local >= 1 ? "0" : "1";
      if (local >= 1) counts[g.bin] += 1;
    });
    BINS.forEach((b, i) => {
      const c = countEls.current[i];
      if (c && c.textContent !== String(counts[b])) {
        c.textContent = String(counts[b]);
        const bin = binEls.current[i];
        if (bin && counts[b] > 0) {
          bin.classList.remove("gulp");
          void bin.offsetWidth; // restart the bounce
          bin.classList.add("gulp");
        }
      }
    });
    let idx = 0;
    CAPTIONS.forEach(([at], i) => p >= at && (idx = i));
    if (idx !== lastCaption.current && captionEl.current) {
      lastCaption.current = idx;
      const parts = CAPTIONS[idx][1].split(/(\*\*[^*]+\*\*)/g).filter(Boolean);
      captionEl.current.innerHTML = parts
        .map((s) => (s.startsWith("**") ? `<em class="emph">${s.slice(2, -2)}</em>` : s.replace(/</g, "&lt;")))
        .join("");
      captionEl.current.classList.remove("swap");
      void captionEl.current.offsetWidth;
      captionEl.current.classList.add("swap");
    }
  });

  return (
    <section className="scene" ref={ref} aria-label="How the gift pile gets sorted">
      <div className="scene-sticky">
        <div className="scene-stage" ref={stage}>
          <h2 className="scene-caption" ref={captionEl} aria-live="polite" />
          {SCENE.map((g, i) => (
            <div key={i} className="scene-item" ref={(el) => (itemEls.current[i] = el)}>
              <GiftToken type={g.type} size={76} />
            </div>
          ))}
          <div className="scene-bins">
            {BINS.map((b, i) => (
              <div key={b} className="scene-bin" ref={(el) => (binEls.current[i] = el)}>
                <Bin type={b} size={84} />
                <span className="scene-bin-label">{BIN_LABELS[b]}</span>
                <span className="scene-count" ref={(el) => (countEls.current[i] = el)}>
                  0
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function HeroCouple() {
  const ref = useRef(null);
  const art = useRef(null);
  useScrollProgress(ref, (_, rect) => {
    if (!art.current || reducedMotion()) return;
    const y = Math.max(0, -rect.top);
    art.current.style.transform = `translateY(${y * 0.18}px) scale(${1 - Math.min(0.08, y / 4000)})`;
  });
  return (
    <div className="hero-art" ref={ref}>
      <div ref={art} className="hero-art-inner">
        <Couple />
      </div>
    </div>
  );
}

export default function Landing() {
  useReveal();
  const signedIn = !!currentSession();
  const start = signedIn ? "#/app" : "#/login";
  return (
    <div className="landing">
      <header className="landing-nav">
        <Logo />
        <a className="btn btn-secondary btn-sm" href={start}>
          {signedIn ? "Mera pile" : "Sign in"}
        </a>
      </header>

      <section className="hero">
        <Petals count={16} />
        <div className="hero-text">
          <h1 className="hero-title reveal">
            Shaadi ho gayi.
            <br />
            Ab <em className="emph">gifts</em> ka kya?
          </h1>
          <p className="hero-sub reveal" style={{ "--d": "120ms" }}>
            Photo kheencho, bolo kisne diya. Hisaab Didi batayegi kya rakhna hai, kya aage dena hai, kya bechna hai aur kya daan karna hai.
          </p>
          <div className="hero-cta reveal" style={{ "--d": "220ms" }}>
            <a className="btn btn-primary btn-lg" href={start}>
              Hisaab shuru karo
            </a>
            <a className="btn btn-ghost" href="#how" onClick={(e) => (e.preventDefault(), document.getElementById("how")?.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth" }))}>
              Kaise kaam karta hai
            </a>
          </div>
        </div>
        <HeroCouple />
      </section>

      <PileScene />

      <section className="band" id="how">
        <h2 className="section-title reveal">Teen kaam. Baaki Didi sambhal legi.</h2>
        <ol className="steps">
          <li className="step reveal" style={{ "--d": "0ms" }}>
            <div className="step-art">
              <GiftToken type="box" size={72} />
            </div>
            <h3>Photo kheencho</h3>
            <p>Dabba band ho ya khula, Nova AI pehchaan leti hai kya hai, kaunsa brand, kitne litre, kitne ka.</p>
          </li>
          <li className="step reveal" style={{ "--d": "90ms" }}>
            <div className="step-art step-mic">
              <Icon name="mic" size={40} />
            </div>
            <h3>Bolo kisne diya</h3>
            <p>"Yeh mixer Bua ji ne diya." Hindi ya English, jaise bologe waise samjhegi.</p>
          </li>
          <li className="step reveal" style={{ "--d": "170ms" }}>
            <div className="step-art">
              <Bin type="regift" size={72} />
            </div>
            <h3>Didi sort karegi</h3>
            <p>Ghar mein kya hai, jagah kitni hai, kaun kitna close hai: sab dekh ke fair hisaab.</p>
          </li>
        </ol>
      </section>

      <section className="split">
        <div className="split-text reveal">
          <h2 className="section-title">
            <Emph text="**Masi** ko pata nahi chalega." />
          </h2>
          <p>
            Function aa raha hai? Didi poochegi kaun kaun aayega, phir aisa gift chunegi jo na unhone diya tha, na unke parivaar ne. Aur jo
            pehle de chuke ho, woh repeat nahi hoga.
          </p>
        </div>
        <div className="event-demo reveal" style={{ "--d": "120ms" }}>
          <Masi className="event-masi" />
          <div className="card event-card">
            <p className="event-card-title">Mausi ji ka griha pravesh</p>
            <p className="hint">Sunday, 10 Jan</p>
            <ul className="event-picks">
              <li className="ok">
                <Icon name="check" size={18} /> Dinner set <span className="hint">Bua ji se aaya tha</span>
              </li>
              <li className="no">
                <span className="x">×</span> <s>Casserole set</s> <span className="hint">Mausi ji ka hi tha. Pakde jaoge!</span>
              </li>
            </ul>
          </div>
        </div>
      </section>

      <section className="split split-flip">
        <div className="chat-demo">
          <div className="bubble bubble-me reveal">Yeh mixer grinder Bua ji ne diya</div>
          <div className="bubble-row reveal" style={{ "--d": "160ms" }}>
            <Didi size={44} />
            <div className="bubble bubble-didi">
              <Emph text="Note kar liya! Ghar mein ek mixie pehle se hai, toh yeh **aage do** wale pile mein." />
            </div>
          </div>
        </div>
        <div className="split-text reveal">
          <h2 className="section-title">Bolo, Didi sun rahi hai.</h2>
          <p>Hindi ya English mein baat karo. Didi jawab bhi awaaz mein deti hai, aur kaam khud karti hai: pile sort, function add, daan ki jagah.</p>
        </div>
      </section>

      <section className="split">
        <div className="split-text reveal">
          <h2 className="section-title">Daan karo, rasta bhi pata hai.</h2>
          <p>Kapde aur bartan ke liye Goonj jaisi jagah, aur aapke ghar se kitne minute ki drive. Delhi, Mumbai, Bengaluru, Hyderabad aur Pune.</p>
        </div>
        <div className="card ngo-demo reveal" style={{ "--d": "120ms" }}>
          <Bin type="donate" size={64} />
          <div>
            <p className="event-card-title">Goonj Centre of Circularity</p>
            <p className="hint">Example: Sarita Vihar, New Delhi</p>
            <p className="drive">
              <Icon name="pin" size={18} /> ~24 min drive
            </p>
          </div>
        </div>
      </section>

      <section className="finale">
        <GiftPile className="finale-pile reveal" />
        <h2 className="section-title reveal">Chalo, hisaab shuru karein?</h2>
        <p className="finale-joke reveal">
          <Rotator lines={["Shhhh... **Masi** ko pata nahi chalna chahiye unki **mixie** ka kya hua!", "Gift ka hisaab, **dil se**. Rishtedaron ka hisaab, **chupke se**."]} />
        </p>
        <a className="btn btn-primary btn-lg reveal" href={start}>
          Hisaab shuru karo
        </a>
      </section>

      <footer className="landing-foot">
        <p>Built on AWS for WeMakeDevs Winter Hacks: Amazon Nova 2 Lite (Bedrock), Strands Agents, Transcribe, Polly, Amazon Location, Cognito, Lambda, DynamoDB, S3, Amplify.</p>
      </footer>
    </div>
  );
}
