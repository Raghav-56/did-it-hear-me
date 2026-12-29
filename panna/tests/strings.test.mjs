import assert from "node:assert/strict";
import { test } from "node:test";

globalThis.localStorage = { getItem: () => null, setItem() {} };
const { missingKeys, t, errorText } = await import("../static/strings.js");

test("everything the interface says exists in Hindi too", () => assert.deepEqual(missingKeys(), []));

test("the figures on the home page name what they count", () => {
  assert.deepEqual(t("scores").map(([figure]) => figure), ["91%", "1.2%"]);
  assert.match(t("how_well_text"), /synthetic voices/);
});

test("an error nobody planned for still gets a sentence", () => assert.equal(errorText(new Error("?")), t("errors").unknown));

test("the home page says that sound waits for a press, and a held or failed sound has words", () => {
  assert.match(t("watch_note"), /^Press to hear/);
  for (const problem of ["sound_held", "sound_failed"]) assert.notEqual(errorText(new Error(problem)), t("errors").unknown);
});
