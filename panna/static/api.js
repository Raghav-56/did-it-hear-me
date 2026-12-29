export class ApiError extends Error {}

export async function api(path, { method = "GET", json, form, blob = false } = {}) {
  const headers = { "x-tz": String(-new Date().getTimezoneOffset()) };
  let body;
  if (json) {
    headers["content-type"] = "application/json";
    body = JSON.stringify(json);
  }
  if (form) {
    body = new FormData();
    for (const [name, value] of Object.entries(form)) {
      if (value instanceof Blob) body.append(name, value, `${name}.${value.type.split("/")[1]}`);
      else body.append(name, value);
    }
  }
  let response;
  try {
    response = await fetch(`/api${path}`, { method, headers, body });
  } catch {
    throw new ApiError("offline");
  }
  if (response.ok) return blob ? response.blob() : response.json();
  const detail = await response.json().then((data) => data.detail, () => null);
  throw new ApiError(typeof detail === "string" ? detail : "unknown");
}
