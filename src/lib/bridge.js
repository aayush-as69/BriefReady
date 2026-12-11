// Thin bridge between the Next.js preview host and the Python API (briefready/api.py).
// All validation, CSRF checks and analysis happen in Python. This file only moves
// bytes: it never inspects, logs or stores request content.
import { spawn } from "node:child_process";

const PYTHON = process.env.PYTHON_BIN || "python3";
const MAX_BODY = 2000000;
const AI_LIMIT = Number(process.env.RATE_LIMIT_AI_PER_MINUTE || 6);
const aiHits = new Map();

// Only AI-enabled analysis calls are counted here; the Python side has its own limiter
// for the Flask deployment. (A spawned process cannot keep state between calls, so the
// Python limiter cannot protect the preview host.)
const AI_MODES = new Set(["hybrid", "model"]);
// Must stay above the Python AI timeout (at most 75 s) and below the browser's 90 s.
const CHILD_TIMEOUT_MS = 85000;

export function usesAI(data) {
  return !!data && typeof data === "object" && (AI_MODES.has(data.mode) || (data.mode == null && !!data.use_ai));
}
function aiAllowed(ip) {
  const now = Date.now();
  const recent = (aiHits.get(ip) || []).filter((t) => now - t < 60000);
  if (recent.length >= AI_LIMIT) {
    aiHits.set(ip, recent);
    return false;
  }
  recent.push(now);
  aiHits.set(ip, recent);
  return true;
}

function callPython(payload) {
  return new Promise((resolve, reject) => {
    const child = spawn(/*turbopackIgnore: true*/ PYTHON, ["-m", "briefready.bridge"], {
      cwd: /*turbopackIgnore: true*/ process.cwd(),
      env: process.env,
      stdio: ["pipe", "pipe", "ignore"],
    });
    let out = "";
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      reject(new Error("timeout"));
    }, CHILD_TIMEOUT_MS);
    child.stdout.on("data", (chunk) => {
      out += chunk;
    });
    child.on("error", (err) => {
      clearTimeout(timer);
      reject(err);
    });
    child.on("close", () => {
      clearTimeout(timer);
      try {
        resolve(JSON.parse(out));
      } catch (err) {
        reject(err);
      }
    });
    child.stdin.end(JSON.stringify(payload));
  });
}

export async function handle(request) {
  const url = new URL(request.url);
  const headers = {};
  request.headers.forEach((value, key) => {
    headers[key] = value;
  });
  const body = request.method === "POST" ? await request.text() : "";
  if (body.length > MAX_BODY) {
    return Response.json({ error: "Request body is too large." }, { status: 413 });
  }
  const ip = (headers["x-forwarded-for"] || "").split(",")[0].trim() || "local";

  if (request.method === "POST" && url.pathname === "/api/analyze") {
    try {
      if (usesAI(JSON.parse(body)) && !aiAllowed(ip)) {
        return Response.json(
          { error: "Too many AI requests. Please wait a minute and try again, or use rules-only mode." },
          { status: 429 },
        );
      }
    } catch {
      // Invalid JSON is reported by the Python validator.
    }
  }

  try {
    const result = await callPython({
      method: request.method,
      path: url.pathname + url.search,
      headers,
      body,
      remote_addr: ip,
    });
    const response =
      result.status === 204
        ? new Response(null, { status: 204 })
        : Response.json(result.payload, { status: result.status });
    for (const [key, value] of Object.entries(result.headers || {})) {
      response.headers.set(key, value);
    }
    return response;
  } catch {
    return Response.json({ error: "The analysis service is unavailable." }, { status: 503 });
  }
}
