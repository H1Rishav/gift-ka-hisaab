const env = import.meta.env || {};

export const API_URL = (env.VITE_API_URL || "http://localhost:8787").replace(/\/+$/, "");
export const COGNITO_CLIENT_ID = env.VITE_COGNITO_CLIENT_ID || "";
export const AWS_REGION = env.VITE_AWS_REGION || "us-east-1";
// No Cognito client id means local demo login (any email works).
export const DEMO_LOGIN = !COGNITO_CLIENT_ID;
