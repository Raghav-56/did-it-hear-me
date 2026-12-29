// Turning a live microphone into short clips of speech.
//
// Saaras takes clips of up to 30 seconds, and a reader wants to see the page
// respond while still reading. So the recording is cut where the reader breathes.
// Nothing here touches the browser, so it runs under `node --test` too.

export const RATE = 16000;
const FRAME = 320; // 20 ms
const KNOWS_ROOM = 50; // frames; before this, the sound of the room itself can pass for speech
const SHORTEST = 12; // frames; the ear stays open a few frames after a click

const seconds = (n) => Math.round(n * RATE);

/** Streaming resampler: a low-pass filter, then linear interpolation. */
export class Resampler {
  constructor(from, to = RATE, taps = 48) {
    this.step = from / to;
    this.position = 0;
    this.tail = new Float32Array(taps + 1);
    this.kernel = null;
    if (from <= to) return;
    const cutoff = (0.45 * to) / from;
    const kernel = new Float32Array(taps + 1);
    let sum = 0;
    for (let i = 0; i <= taps; i++) {
      const x = i - taps / 2;
      const sinc = x === 0 ? 2 * cutoff : Math.sin(2 * Math.PI * cutoff * x) / (Math.PI * x);
      kernel[i] = sinc * (0.54 - 0.46 * Math.cos((2 * Math.PI * i) / taps));
      sum += kernel[i];
    }
    this.kernel = kernel.map((k) => k / sum);
  }

  push(input) {
    if (this.step === 1) return input;
    const history = this.tail.length;
    const joined = new Float32Array(history + input.length);
    joined.set(this.tail);
    joined.set(input, history);
    this.tail = joined.slice(joined.length - history);

    const filtered = (n) => {
      if (!this.kernel) return joined[n];
      let sum = 0;
      for (let k = 0; k < this.kernel.length; k++) sum += joined[n - k] * this.kernel[k];
      return sum;
    };
    const out = [];
    while (this.position < input.length) {
      const whole = Math.floor(this.position);
      const part = this.position - whole;
      const at = whole + history - 1;
      out.push(filtered(at) * (1 - part) + filtered(at + 1) * part);
      this.position += this.step;
    }
    this.position -= input.length;
    return Float32Array.from(out);
  }
}

export function loudness(frame) {
  let sum = 0;
  for (const x of frame) sum += x * x;
  return Math.sqrt(sum / frame.length);
}

/**
 * Tells speech from the sound of the room, whatever the room sounds like.
 *
 * "The room" is the quiet end of the last eight seconds. Mistaking noise for
 * speech costs a little credit; mistaking speech for noise loses someone's
 * reading, so the bar is low, and lower still once they are speaking.
 */
export class Ear {
  constructor() {
    this.recent = [];
    this.smooth = 0;
    this.room = 0.003;
    this.count = 0;
    this.on = false;
  }

  hears(level) {
    this.smooth += (level - this.smooth) * 0.4;
    this.recent.push(this.smooth);
    if (this.recent.length > 400) this.recent.shift();
    if (++this.count % 10 === 0 && this.recent.length >= 30) {
      const sorted = [...this.recent].sort((a, b) => a - b);
      this.room = sorted[Math.floor(sorted.length * 0.1)];
    }
    this.on = this.smooth > (this.on ? Math.max(0.004, this.room * 1.45) : Math.max(0.006, this.room * 1.8));
    return this.on;
  }
}

export class Chunker {
  /** `onClip({ start, samples })` gets each stretch of speech; `start` is in seconds. */
  constructor(onClip, options = {}) {
    this.onClip = onClip;
    const defaults = { breath: 0.55, longPause: 1.1, minimum: 2.5, maximum: 24, before: 0.25, after: 0.2 };
    this.o = { ...defaults, ...options };
    this.ear = new Ear();
    this.pending = new Float32Array(0);
    this.frames = [];
    this.levels = [];
    this.clock = 0; // frames seen
    this.speaking = false;
    this.voiced = 0; // frames of speech since the room became known
    this.heard = false; // whether a voice has stood out from the room yet
    this.quiet = 0; // frames since the last speech
    this.spoken = 0; // frames of speech in this clip
  }

  /** Feed 16 kHz samples; returns the loudness of the last frame. */
  push(samples) {
    const joined = new Float32Array(this.pending.length + samples.length);
    joined.set(this.pending);
    joined.set(samples, this.pending.length);
    let at = 0;
    let level = 0;
    for (; at + FRAME <= joined.length; at += FRAME) level = this.#frame(joined.slice(at, at + FRAME));
    this.pending = joined.slice(at);
    return level;
  }

  #frame(frame) {
    const level = loudness(frame);
    const speech = this.ear.hears(level);
    if (speech && this.clock >= KNOWS_ROOM && ++this.voiced >= SHORTEST) this.heard = true;
    this.clock++;
    this.frames.push(frame);
    this.levels.push(level);

    if (!this.speaking) {
      if (speech) {
        this.speaking = true;
        this.quiet = 0;
        this.spoken = 1;
      } else {
        const keep = Math.ceil(seconds(this.o.before) / FRAME);
        while (this.frames.length > keep) {
          this.frames.shift();
          this.levels.shift();
        }
      }
      return level;
    }

    this.quiet = speech ? 0 : this.quiet + 1;
    if (speech) this.spoken++;
    const length = this.frames.length * FRAME;
    const silence = this.quiet * FRAME;
    const breathed = silence >= seconds(this.o.breath) && length >= seconds(this.o.minimum);
    if (breathed || silence >= seconds(this.o.longPause)) this.#cut(this.frames.length);
    else if (length >= seconds(this.o.maximum)) this.#cutAtQuietest();
    return level;
  }

  #cutAtQuietest() {
    const from = Math.max(1, this.levels.length - Math.ceil(seconds(4) / FRAME));
    let quietest = from;
    for (let i = from; i < this.levels.length; i++) if (this.levels[i] < this.levels[quietest]) quietest = i;
    this.#cut(quietest, true);
  }

  #cut(count, midSpeech = false) {
    const start = ((this.clock - this.frames.length) * FRAME) / RATE;
    const spare = midSpeech ? 0 : Math.max(0, this.quiet - Math.ceil(seconds(this.o.after) / FRAME));
    const kept = this.frames.slice(0, count - spare);
    // A door or a cough is shorter than any word.
    if (this.spoken >= SHORTEST) this.onClip({ start, samples: join(kept) });
    this.frames = this.frames.slice(midSpeech ? count : count - Math.min(count, Math.ceil(seconds(this.o.before) / FRAME)));
    this.levels = this.levels.slice(this.levels.length - this.frames.length);
    this.speaking = midSpeech;
    this.quiet = 0;
    this.spoken = midSpeech ? SHORTEST : 0;
  }

  /** The reader has finished: send whatever is left. */
  flush() {
    if (this.speaking) this.#cut(this.frames.length);
  }
}

export function join(parts) {
  const out = new Float32Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const part of parts) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

/** 16-bit mono WAV. */
export function encodeWav(samples, rate = RATE) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((x, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true));
  return view.buffer;
}
