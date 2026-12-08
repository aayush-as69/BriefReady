// Thin fetch wrapper. POST requests carry a custom header that only same-origin scripts can set (CSRF defence).
export async function api(path, body) {
  const options =
    body === undefined
      ? { method: "GET" }
      : { method: "POST", headers: { "Content-Type": "application/json", "X-BriefReady": "1" }, body: JSON.stringify(body) };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Could not reach the BriefReady server. Check your connection and try again.");
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const err = new Error((data && data.error) || `The request failed (status ${response.status}). Please try again.`);
    err.status = response.status;
    err.code = data && data.code;
    err.data = data;
    throw err;
  }
  return data;
}
