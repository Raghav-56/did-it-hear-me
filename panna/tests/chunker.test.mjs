import assert from "node:assert/strict";
import { test } from "node:test";
import { Chunker, encodeWav, loudness, RATE, Resampler } from "../static/chunker.js";

const quiet = (s, level = 0.001) => Float32Array.from({ length: s * RATE }, () => (Math.random() * 2 - 1) * level);
const voice = (s, level = 0.2) =>
  Float32Array.from({ length: s * RATE }, (_, i) => level * Math.sin(i / 12) * (0.6 + 0.4 * Math.sin(i / 1600)));

function run(parts, options) {
  const clips = [];
  const chunker = new Chunker((clip) => clips.push(clip), options);
  for (const part of parts) for (let i = 0; i < part.length; i += 128) chunker.push(part.slice(i, i + 128));
  chunker.flush();
  return clips.map((c) => ({ start: c.start, length: c.samples.length / RATE }));
}
const near = (a, b, by = 0.15) => assert.ok(Math.abs(a - b) <= by, `${a} is not near ${b}`);

test("silence sends nothing", () => assert.deepEqual(run([quiet(10)]), []));

test("cuts at a breath once the clip is long enough", () => {
  const clips = run([quiet(1), voice(4), quiet(0.8), voice(3), quiet(1.5)]);
  assert.equal(clips.length, 2);
  near(clips[0].start, 0.75);
  near(clips[0].length, 4.45);
  near(clips[1].start, 5.55);
});

test("a short pause does not split a short clip", () => {
  assert.equal(run([quiet(0.5), voice(1), quiet(0.7), voice(1.5), quiet(1.5)]).length, 1);
});

test("a long pause sends even one word", () => {
  const clips = run([quiet(0.5), voice(0.5), quiet(2), voice(3), quiet(1.5)]);
  assert.equal(clips.length, 2);
  near(clips[0].length, 0.95);
});

test("never sends more than the limit, and loses nothing", () => {
  const clips = run([voice(70), quiet(1.5)]);
  assert.ok(clips.every((c) => c.length <= 24.1));
  near(clips.reduce((n, c) => n + c.length, 0), 70, 0.5);
});

test("a click is not speech", () => assert.deepEqual(run([quiet(1), voice(0.04), quiet(2)]), []));

test("a noisy room does not swallow the reading", () => {
  const room = (s) => quiet(s, 0.05);
  const loud = (s) => voice(s, 0.25).map((x) => x + (Math.random() * 2 - 1) * 0.05);
  const clips = run([room(2), loud(4), room(1), loud(3), room(2)]);
  for (const [from, to] of [[2, 6], [7, 10]]) {
    const covered = clips.reduce((n, c) => n + Math.max(0, Math.min(to, c.start + c.length) - Math.max(from, c.start)), 0);
    near(covered, to - from, 0.1);
  }
  assert.ok(clips.length <= 3, `${clips.length} clips`);
});

for (const from of [48000, 44100, 24000, 16000, 8000]) {
  test(`resamples ${from} Hz`, () => {
    const resampler = new Resampler(from);
    const tone = Float32Array.from({ length: from }, (_, i) => Math.sin((2 * Math.PI * 440 * i) / from));
    let n = 0;
    let last;
    for (let i = 0; i < from; i += 128) {
      last = resampler.push(tone.slice(i, i + 128));
      n += last.length;
      assert.ok(last.every(Number.isFinite));
    }
    assert.ok(Math.abs(n - RATE) <= 2, `${n} samples`);
  });
}

test("the resampler removes what 16 kHz cannot hold", () => {
  const through = (hz) => {
    const resampler = new Resampler(48000);
    const tone = Float32Array.from({ length: 24000 }, (_, i) => Math.sin((2 * Math.PI * hz * i) / 48000));
    return loudness(resampler.push(tone).slice(200));
  };
  assert.ok(through(1000) > 0.69);
  assert.ok(through(11000) < 0.02);
});

test("writes a WAV header", () => {
  const view = new DataView(encodeWav(new Float32Array(16000)));
  assert.equal(view.byteLength, 32044);
  assert.equal(view.getUint32(24, true), 16000);
});

test("knows whether a voice has stood out from the room", () => {
  const heard = (level) => {
    const chunker = new Chunker(() => {});
    const room = (s) => quiet(s, 0.05);
    for (const part of [room(2), voice(4, level).map((x) => x + (Math.random() * 2 - 1) * 0.05), room(1)])
      for (let i = 0; i < part.length; i += 128) chunker.push(part.slice(i, i + 128));
    return chunker.heard;
  };
  assert.equal(heard(0.25), true);
  assert.equal(heard(0.02), false); // below the hiss, where the listening test lost words
});
