import { useState } from "react";
import Couple from "../art/Couple.jsx";
import { Masi } from "../art/People.jsx";
import Petals from "../art/Petals.jsx";
import { Emph, Rotator } from "../components/Fun.jsx";
import { Field } from "../components/Inputs.jsx";
import { Logo } from "../components/Shell.jsx";
import { confirmSignUp, resendCode, signIn, signUp } from "../lib/auth.js";
import { DEMO_LOGIN } from "../lib/config.js";
import { go } from "../lib/hooks.js";

const JOKES = [
  "Shhhh... **Masi** ko pata nahi chalna chahiye unki **mixie** ka kya hua!",
  "Yahan sab **top secret** hai. **Bua ji** bhi nahi dekh sakti.",
  "Gift ka hisaab, **dil se**. Rishtedaron ka hisaab, **chupke se**.",
];

export default function Login() {
  const [mode, setMode] = useState("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const run = (fn) => async (e) => {
    e.preventDefault();
    setError("");
    setNote("");
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err.message);
      if (err.code === "UserNotConfirmedException") setMode("confirm");
    }
    setBusy(false);
  };

  const doSignIn = run(async () => {
    await signIn(email, password);
    go("/app");
  });
  const doSignUp = run(async () => {
    const res = await signUp(email.trim().toLowerCase(), password);
    if (res.demo) {
      await signIn(email, password);
      return go("/app");
    }
    setMode("confirm");
    setNote("Email pe 6 digit code bheja hai. Spam folder bhi dekh lena!");
  });
  const doConfirm = run(async () => {
    await confirmSignUp(email.trim().toLowerCase(), code);
    await signIn(email, password);
    go("/app");
  });

  return (
    <div className="login">
      <Petals count={10} seed={3} />
      <div className="login-art">
        <Logo />
        <Couple className="login-couple" />
      </div>
      <div className="login-panel">
        <div className="login-joke">
          <Masi className="login-masi" />
          <p className="joke-bubble">
            <Rotator lines={JOKES} every={4200} />
          </p>
        </div>
        <form className="card login-card pop-in" onSubmit={mode === "signin" ? doSignIn : mode === "signup" ? doSignUp : doConfirm}>
          {mode !== "confirm" && (
            <div className="seg" role="tablist" aria-label="Sign in or create account">
              <button type="button" role="tab" aria-selected={mode === "signin"} className={mode === "signin" ? "on" : ""} onClick={() => setMode("signin")}>
                Sign in
              </button>
              <button type="button" role="tab" aria-selected={mode === "signup"} className={mode === "signup" ? "on" : ""} onClick={() => setMode("signup")}>
                Naya account
              </button>
            </div>
          )}
          <h1 className="login-title">
            {mode === "signin" ? <Emph text="Wapas aa gaye! **Hisaab** wahin hai." /> : mode === "signup" ? <Emph text="Chalo, pile ka **hisaab** shuru." /> : "Code daalo"}
          </h1>
          {DEMO_LOGIN && <p className="hint">Demo mode: koi bhi email aur password chalega. AWS jodne ke baad Cognito login hoga.</p>}
          {mode !== "confirm" ? (
            <>
              <Field label="Email">
                <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="aap@example.com" />
              </Field>
              <Field label="Password" hint={mode === "signup" ? "Kam se kam 8 characters" : undefined}>
                <input type="password" required minLength={DEMO_LOGIN ? 1 : 8} autoComplete={mode === "signup" ? "new-password" : "current-password"} value={password} onChange={(e) => setPassword(e.target.value)} />
              </Field>
            </>
          ) : (
            <Field label={`Code (${email} pe bheja)`}>
              <input inputMode="numeric" autoComplete="one-time-code" required value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456" />
            </Field>
          )}
          {note && <p className="hint">{note}</p>}
          {error && <p className="error-note">{error}</p>}
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "Ruko zara..." : mode === "signin" ? "Sign in" : mode === "signup" ? "Account banao" : "Confirm karo"}
          </button>
          {mode === "confirm" && (
            <button type="button" className="link-btn" onClick={run(async () => (await resendCode(email.trim().toLowerCase()), setNote("Naya code bhej diya!")))}>
              Code nahi aaya? Phir bhejo
            </button>
          )}
        </form>
        <a className="link-btn back-home" href="#/">
          Wapas home
        </a>
      </div>
    </div>
  );
}
