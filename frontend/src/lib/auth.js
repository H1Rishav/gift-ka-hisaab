// Sign-in with Amazon Cognito user pools, called directly over HTTPS.
// No SDK needed: SignUp, ConfirmSignUp and InitiateAuth are public calls
// for an app client without a secret.
import { AWS_REGION, COGNITO_CLIENT_ID, DEMO_LOGIN } from "./config.js";

const KEY = "hisaab.session";
const listeners = new Set();

function read() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "null");
  } catch {
    return null;
  }
}

function write(session) {
  try {
    if (session) localStorage.setItem(KEY, JSON.stringify(session));
    else localStorage.removeItem(KEY);
  } catch {
    /* private mode: session lasts until reload */
  }
  memory = session;
  listeners.forEach((fn) => fn(session));
}

let memory = read();

export function onAuthChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function currentSession() {
  return memory;
}

async function cognito(action, body) {
  const res = await fetch(`https://cognito-idp.${AWS_REGION}.amazonaws.com/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-amz-json-1.1",
      "X-Amz-Target": `AWSCognitoIdentityProviderService.${action}`,
    },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const type = (data.__type || "").split("#").pop();
    const friendly = {
      UsernameExistsException: "Is email se account pehle se hai. Sign in karo.",
      NotAuthorizedException: "Email ya password galat hai.",
      UserNotConfirmedException: "Pehle email pe aaya code daalo.",
      CodeMismatchException: "Code galat hai. Phir se dekho.",
      ExpiredCodeException: "Code purana ho gaya. Naya code mangao.",
      InvalidPasswordException: "Password kam se kam 8 characters ka ho.",
      LimitExceededException: "Bahut try ho gaye. Thodi der baad karo.",
      UserNotFoundException: "Email ya password galat hai.",
    }[type];
    const err = new Error(friendly || data.message || "Sign-in failed");
    err.code = type;
    throw err;
  }
  return data;
}

function saveTokens(email, result, refresh) {
  const r = result.AuthenticationResult;
  write({
    email,
    accessToken: r.AccessToken,
    refreshToken: r.RefreshToken || refresh,
    expiresAt: Date.now() + (r.ExpiresIn || 3600) * 1000,
  });
}

export async function signUp(email, password) {
  if (DEMO_LOGIN) return { demo: true };
  await cognito("SignUp", { ClientId: COGNITO_CLIENT_ID, Username: email, Password: password, UserAttributes: [{ Name: "email", Value: email }] });
  return { needsCode: true };
}

export async function confirmSignUp(email, code) {
  await cognito("ConfirmSignUp", { ClientId: COGNITO_CLIENT_ID, Username: email, ConfirmationCode: code.trim() });
}

export async function resendCode(email) {
  await cognito("ResendConfirmationCode", { ClientId: COGNITO_CLIENT_ID, Username: email });
}

export async function signIn(email, password) {
  email = email.trim().toLowerCase();
  if (DEMO_LOGIN) {
    write({ email, accessToken: `dev:${email}`, demo: true, expiresAt: Date.now() + 30 * 864e5 });
    return;
  }
  const res = await cognito("InitiateAuth", {
    ClientId: COGNITO_CLIENT_ID,
    AuthFlow: "USER_PASSWORD_AUTH",
    AuthParameters: { USERNAME: email, PASSWORD: password },
  });
  saveTokens(email, res);
}

export function signOut() {
  write(null);
}

export async function getToken() {
  const s = memory;
  if (!s) return null;
  if (s.demo || Date.now() < s.expiresAt - 60_000) return s.accessToken;
  try {
    const res = await cognito("InitiateAuth", {
      ClientId: COGNITO_CLIENT_ID,
      AuthFlow: "REFRESH_TOKEN_AUTH",
      AuthParameters: { REFRESH_TOKEN: s.refreshToken },
    });
    saveTokens(s.email, res, s.refreshToken);
    return memory.accessToken;
  } catch {
    signOut();
    return null;
  }
}
