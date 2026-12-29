import { Chunker, Ear, encodeWav, join, loudness, RATE, Resampler } from "./chunker.js";

export class MicError extends Error {}

const openMics = new Set();

/** Lets go of the microphone, whoever has it. For leaving a screen half way. */
export const closeMics = () => openMics.forEach((close) => close());

/** A node that passes whatever is connected to it on to `onSamples`, as 16 kHz audio. */
async function tapInto(context, onSamples) {
  // Safari can leave this promise waiting for good, while the sound flows anyway.
  await Promise.race([context.resume(), new Promise((go) => setTimeout(go, 1500))]);
  await context.audioWorklet.addModule("/worklet.js");
  const tap = new AudioWorkletNode(context, "tap");
  const resampler = new Resampler(context.sampleRate);
  tap.port.onmessage = ({ data }) => onSamples(resampler.push(data));
  // Its output is silence; browsers only run nodes that lead to the speakers.
  tap.connect(context.destination);
  return tap;
}

/** Opens the microphone and calls `onSamples` with 16 kHz audio until closed, or `onLost` if it goes away. */
async function openMic(onSamples, onLost = () => {}) {
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) throw new MicError("mic_unsupported");
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (error) {
    throw new MicError(error.name === "NotFoundError" ? "mic_missing" : "mic_blocked");
  }
  const context = new AudioContext();
  const source = context.createMediaStreamSource(stream);
  const tap = await tapInto(context, onSamples);
  source.connect(tap);
  // A phone call or a locked screen pauses the audio. Pick it up again on the way back.
  const wake = () => document.visibilityState === "visible" && context.resume();
  document.addEventListener("visibilitychange", wake);
  stream.getAudioTracks()[0].onended = onLost; // unplugged; our own stop() does not fire this
  const close = () => {
    if (!openMics.delete(close)) return;
    document.removeEventListener("visibilitychange", wake);
    tap.port.onmessage = null;
    source.disconnect();
    stream.getTracks().forEach((track) => track.stop());
    context.close();
  };
  openMics.add(close);
  return close;
}

/**
 * Something for `recordReading` to open in place of the microphone: sounds that are
 * played aloud and listened to at once. `next(k)` fetches the k-th, or null after the
 * last, and `onEnd` hears when they are over, or what went wrong. Call it inside a
 * tap, because browsers only let sound start there.
 */
export function fromSounds(next, onEnd, context = new AudioContext()) {
  context.resume();
  return async (onSamples) => {
    const tap = await tapInto(context, onSamples);
    // The chunker cuts at silences, so the gaps between the sounds have to reach it too.
    const hush = new ConstantSourceNode(context, { offset: 0 });
    hush.connect(tap);
    hush.start();
    let open = true;
    const wake = () => document.visibilityState === "visible" && context.resume();
    document.addEventListener("visibilitychange", wake);
    // An iPhone on silent plays this only if it counts as playback.
    if (navigator.audioSession) navigator.audioSession.type = "playback";
    const close = () => {
      if (!openMics.delete(close)) return;
      open = false;
      document.removeEventListener("visibilitychange", wake);
      if (navigator.audioSession) navigator.audioSession.type = "auto";
      tap.port.onmessage = null;
      context.close();
    };
    openMics.add(close);
    // Timed by the audio clock, which stands still while a call or a locked screen pauses the sound.
    const pause = async (seconds) => {
      const until = context.currentTime + seconds;
      while (open && context.currentTime < until) await new Promise((go) => setTimeout(go, 50));
    };
    (async () => {
      let coming = next(0);
      for (let k = 0; open; k++) {
        const blob = await coming;
        if (!blob) break;
        (coming = next(k + 1)).catch(() => {}); // reported when its turn comes
        const sound = await context.decodeAudioData(await blob.arrayBuffer());
        if (!open) return;
        const source = new AudioBufferSourceNode(context, { buffer: sound });
        source.connect(tap);
        source.connect(context.destination);
        await pause(0.8); // a breath, as a reader takes, and long enough for a cut
        if (!open) return;
        source.start();
        await pause(sound.duration);
      }
      await pause(0.8);
    })().then(
      () => open && onEnd(),
      (error) => open && onEnd(error),
    );
    return close;
  };
}

/** Continuous reading: clips arrive through `onClip` as the reader pauses. */
export async function recordReading({ onClip, onLevel, onLost, open = openMic }) {
  const chunker = new Chunker(onClip);
  const close = await open((samples) => onLevel(chunker.push(samples)), onLost);
  // Reading aloud means not touching the screen, so ask the phone to stay awake.
  const awake = await navigator.wakeLock?.request("screen").catch(() => null);
  return {
    /** Whether a voice has stood out from the room yet. */
    hears: () => chunker.heard,
    stop() {
      close();
      awake?.release();
      chunker.flush();
    },
  };
}

/**
 * One answer or one word. Resolves with the samples when `stop` is called, when
 * `seconds` run out, or, if `quietAfter` is set, once the speaker falls silent.
 */
export async function recordOnce({ seconds = 28, quietAfter = 0, onLevel = () => {} }) {
  const parts = [];
  const ear = new Ear();
  const frame = 0.02 * RATE;
  let pending = new Float32Array(0);
  let total = 0;
  let spoken = 0;
  let quiet = 0;
  let finish;
  const samples = new Promise((resolve) => (finish = resolve));
  let done = false;
  const stop = () => {
    if (done) return;
    done = true;
    close?.();
    finish(spoken > 0.08 * RATE ? join(parts) : new Float32Array(0));
  };
  const close = await openMic((chunk) => {
    if (done || !chunk.length) return;
    parts.push(chunk);
    total += chunk.length;
    pending = join([pending, chunk]);
    for (; pending.length >= frame; pending = pending.slice(frame)) {
      const level = loudness(pending.subarray(0, frame));
      onLevel(level);
      if (ear.hears(level)) {
        spoken += frame;
        quiet = 0;
      } else quiet += frame;
    }
    if (total >= seconds * RATE || (quietAfter && spoken > 0.2 * RATE && quiet > quietAfter * RATE)) stop();
  });
  if (done) close();
  return { samples, stop };
}

export const wavBlob = (samples) => new Blob([encodeWav(samples)], { type: "audio/wav" });

// One audio element for everything. Phones only let a page play sound that a tap
// started, and most sounds here arrive from the server a moment after the tap. An
// element that has once played inside a tap may play again later.
const speaker = new Audio();
let endCurrent = null;
let failed = () => {};

/** Whom to tell when a sound that was asked for cannot be played. */
export const onFailure = (tell) => (failed = tell);

function unlock() {
  removeEventListener("pointerup", unlock, true);
  removeEventListener("keydown", unlock, true);
  if (endCurrent) return;
  speaker.src = URL.createObjectURL(wavBlob(new Float32Array(160)));
  speaker.play().catch(() => {});
}
addEventListener("pointerup", unlock, true);
addEventListener("keydown", unlock, true);

/** Plays a blob; resolves when it ends or something else starts playing. */
export function play(blob) {
  endCurrent?.();
  const url = URL.createObjectURL(blob);
  return new Promise((resolve) => {
    const end = () => {
      if (endCurrent !== end) return;
      endCurrent = null;
      speaker.onended = speaker.onerror = null;
      speaker.pause();
      URL.revokeObjectURL(url);
      resolve();
    };
    endCurrent = end;
    // Being replaced by the next sound is not a failure.
    const fail = (error) => {
      if (endCurrent === end && error?.name !== "AbortError") failed();
      end();
    };
    speaker.onended = end;
    speaker.onerror = () => fail();
    speaker.src = url;
    speaker.play().catch(fail);
  });
}

export const stopPlaying = () => endCurrent?.();
