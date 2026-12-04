import { TEXT } from "./text.js";

// Cold starts on Vercel can take ~10 s (PRD N1); allow generous headroom.
const TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function predict(file) {
  const body = new FormData();
  body.append("file", file);
  return requestJson("/api/predict", { method: "POST", body });
}

export async function getHealth() {
  return requestJson("/api/health");
}

export async function getModelInfo() {
  return requestJson("/api/model-info");
}

async function requestJson(url, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let response;
  try {
    response = await fetch(url, { ...options, signal: controller.signal });
  } catch (error) {
    throw new ApiError(error.name === "AbortError" ? TEXT.timeout : TEXT.network);
  } finally {
    clearTimeout(timer);
  }
  if (!response.ok) {
    throw new ApiError(await errorMessage(response), response.status);
  }
  return response.json();
}

async function errorMessage(response) {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string" && body.detail) {
      return body.detail;
    }
  } catch {
    // Non-JSON error body (e.g. from the hosting platform): fall back to a local message.
  }
  return TEXT.status[response.status] ?? TEXT.generic;
}
