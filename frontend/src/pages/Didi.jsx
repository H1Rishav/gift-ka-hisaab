import { useEffect, useRef, useState } from "react";
import Icon from "../art/NavIcons.jsx";
import { Didi } from "../art/People.jsx";
import { Emph, JumpyText, Spinner } from "../components/Fun.jsx";
import { LangSwitch, MicButton } from "../components/Inputs.jsx";
import { del, post } from "../lib/api.js";
import { playSpeech, speakInBrowser } from "../lib/media.js";

const SUGGESTIONS = ["Meri pile sort karo", "Mausi ji ke griha pravesh pe kya du?", "Kapde kahan daan karu?", "Kitne gifts bache hain sort hone ko?"];

function loadChat() {
  try {
    return JSON.parse(sessionStorage.getItem("hisaab.chat") || "[]");
  } catch {
    return [];
  }
}

export default function DidiPage() {
  const [msgs, setMsgs] = useState(loadChat);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [voice, setVoice] = useState(true);
  const end = useRef(null);
  const audio = useRef(null);

  useEffect(() => {
    try {
      sessionStorage.setItem("hisaab.chat", JSON.stringify(msgs.slice(-30).map(({ speech, ...m }) => m)));
    } catch {
      /* storage blocked */
    }
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs]);

  const send = async (message) => {
    message = (message || "").trim();
    if (!message || busy) return;
    setText("");
    setMsgs((m) => [...m, { role: "me", text: message }]);
    setBusy(true);
    try {
      const res = await post("/api/agent", { message, speak: voice });
      setMsgs((m) => [...m, { role: "didi", text: res.reply, actions: res.actions, speech: res.speech }]);
      if (voice) {
        audio.current?.pause();
        if (res.speech) audio.current = playSpeech(res.speech);
        else speakInBrowser(res.reply);
      }
    } catch (e) {
      setMsgs((m) => [...m, { role: "didi", text: e.message, error: true }]);
    }
    setBusy(false);
  };

  const clear = async () => {
    setMsgs([]);
    await del("/api/agent/history").catch(() => {});
  };

  return (
    <div className="page didi-page">
      <div className="didi-head">
        <Didi size={64} className="pop-in" />
        <div>
          <h1 className="page-title">Hisaab Didi</h1>
          <p className="hint">Bolo ya likho. Didi kaam khud karti hai: sort, function, daan, listing.</p>
        </div>
        <div className="row">
          <LangSwitch />
          <label className="toggle">
            <input type="checkbox" checked={voice} onChange={(e) => setVoice(e.target.checked)} />
            <span>Awaaz mein jawab</span>
          </label>
        </div>
      </div>

      <div className="chat" aria-live="polite">
        {msgs.length === 0 && (
          <div className="bubble-row pop-in">
            <Didi size={40} />
            <div className="bubble bubble-didi">
              <Emph text="Namaste! Main **Hisaab Didi**. Gifts ka poora hisaab mere paas hai. Kya karna hai aaj?" />
            </div>
          </div>
        )}
        {msgs.map((m, i) =>
          m.role === "me" ? (
            <div key={i} className="bubble bubble-me pop-in">
              {m.text}
            </div>
          ) : (
            <div key={i} className="bubble-row pop-in">
              <Didi size={40} />
              <div className={`bubble bubble-didi ${m.error ? "bubble-error" : ""}`}>
                {i === msgs.length - 1 && !m.error ? <JumpyText text={m.text} as="span" /> : <Emph text={m.text} />}
                {m.actions?.length > 0 && (
                  <ul className="actions">
                    {m.actions.map((a, j) => (
                      <li key={j}>
                        <Icon name="check" size={16} /> {a}
                      </li>
                    ))}
                  </ul>
                )}
                {!m.error && (
                  <button type="button" className="link-btn" onClick={() => (m.speech ? playSpeech(m.speech) : speakInBrowser(m.text))}>
                    <Icon name="speaker" size={16} /> Suno
                  </button>
                )}
              </div>
            </div>
          ),
        )}
        {busy && (
          <div className="bubble-row">
            <Didi size={40} />
            <div className="bubble bubble-didi">
              <Spinner label="Kaam kar rahi hoon..." />
            </div>
          </div>
        )}
        <div ref={end} />
      </div>

      <div className="suggest">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" className="choice" onClick={() => send(s)} disabled={busy}>
            {s}
          </button>
        ))}
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(text);
        }}
      >
        <MicButton onText={(t) => send(t)} label="Bolo" big disabled={busy} />
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Likho: Mausi ke yahan 10 Jan ko griha pravesh hai" aria-label="Message" />
        <button className="btn btn-primary" disabled={busy || !text.trim()} aria-label="Send">
          <Icon name="send" size={20} />
        </button>
      </form>
      {msgs.length > 0 && (
        <button type="button" className="link-btn" onClick={clear}>
          Nayi baat shuru karo
        </button>
      )}
    </div>
  );
}
