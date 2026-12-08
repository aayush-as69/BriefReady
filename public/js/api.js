// Thin fetch wrapper. POST requests carry a custom header that only same-origin scripts can set (CSRF defence).
// Every failure becomes a plain-language Error that says the user's work is still on the page; nothing is retried
// silently, and nothing is sent anywhere except this app's own server.
const KEPT = "Your work is still here.";
const DEFAULT_TIMEOUT_MS = 30000;

function failure(message, extra = {}) {
  return Object.assign(new Error(message), extra);
}

const offline = () => typeof navigator !== "undefined" && navigator.onLine === false;

export async function api(path, body, { timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const options =
    body === undefined
      ? { method: "GET" }
      : { method: "POST", headers: { "Content-Type": "application/json", "X-BriefReady": "1" }, body: JSON.stringify(body) };
  if (offline()) throw failure(`You appear to be offline, so BriefReady cannot reach its server. ${KEPT} Try again once you are connected.`, { code: "offline", retryable: true });
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
  if (controller) options.signal = controller.signal;
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    if (controller && controller.signal.aborted) {
      throw failure(`The server took too long to answer (over ${Math.round(timeoutMs / 1000)} seconds). ${KEPT} Please try again.`, { code: "timeout", retryable: true });
    }
    if (offline()) throw failure(`You went offline before the server answered. ${KEPT} Try again once you are connected.`, { code: "offline", retryable: true });
    throw failure(`Could not reach the BriefReady server. ${KEPT} Check that it is running and try again.`, { code: "unreachable", retryable: true });
  } finally {
    if (timer) clearTimeout(timer);
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const s = response.status;
    const fallback = s === 429 ? `Too many requests in a short time. ${KEPT} Wait a minute and try again.`
      : s >= 500 ? `The BriefReady server had a problem (status ${s}). ${KEPT} Please try again.`
      : `The request failed (status ${s}). ${KEPT} Please try again.`;
    throw failure((data && data.error) || fallback, { status: s, code: data && data.code, data, retryable: s === 429 || s >= 500 });
  }
  if (data === null) throw failure(`The server sent an answer BriefReady could not read. ${KEPT} Please try again.`, { code: "bad_response", retryable: true });
  return data;
}
