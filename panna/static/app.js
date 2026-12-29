import { api } from "./api.js";
import { closeMics, fromSounds, onFailure, play, recordOnce, recordReading, stopPlaying, wavBlob } from "./audio.js?v=c8fa588f";
import { RATE } from "./chunker.js";
import { current, errorText, INTERFACES, t, useInterface } from "./strings.js?v=c8fa588f";

const $ = (id) => document.getElementById(id);
const main = $("main");
const drawer = $("drawer");

let start; // what /api/start says
let leave = () => {}; // tidies up the current screen

// --- small helpers ----------------------------------------------------------

function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split(".");
  const node = document.createElement(name || "div");
  if (classes.length) node.className = classes.join(" ");
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === false || value === null) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

const button = (label, onclick, kind = "plain", more = {}) => h(`button.${kind}`, { type: "button", onclick, ...more }, label);
const language = (code) => start.languages.find((l) => l.code === code);
const percent = (x) => Math.floor(x * 100);
const go = (hash) => (location.hash = hash);

let noticeTimer;
function tell(message) {
  const notice = $("notice");
  notice.textContent = message;
  notice.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => (notice.hidden = true), 7000);
}
const complain = (error) => {
  if (error.message === "need_access") return go("#/access");
  if (!errorText(error)) return;
  if (error.message === "unknown" || !(error.message in t("errors"))) console.error(error);
  tell(errorText(error));
};

/** Runs an action with its button held down, and says so if it fails. */
const held = (action) => async (event) => {
  const node = event.currentTarget;
  if (node.disabled) return;
  node.disabled = true;
  try {
    await action(event);
  } catch (error) {
    complain(error);
  } finally {
    node.disabled = false;
  }
};

// Speech is fetched, then played, and much can happen in between. Each new sound,
// recording or screen takes the next turn, and speech whose turn has passed stays silent.
let turn = 0;
const hush = () => {
  turn++;
  stopPlaying();
};
const hear = async (path) => {
  hush();
  const mine = turn;
  const blob = await api(path, { blob: true });
  if (mine === turn) await play(blob);
};

function explainIn(pageLanguage) {
  const saved = localStorage.getItem("panna.explain") || (current === "hi" ? "hi-IN" : "en-IN");
  return saved === pageLanguage ? (pageLanguage === "en-IN" ? "hi-IN" : "en-IN") : saved;
}

function languageSelect(value, onchange, options = start.languages) {
  return h(
    "select",
    { onchange: (e) => onchange(e.target.value) },
    options.map((l) => h("option", { value: l.code, selected: l.code === value }, l.name === l.own_name ? l.name : `${l.own_name} (${l.name})`)),
  );
}

// --- the page of text --------------------------------------------------------

/** Lays words out as printed, and returns handles for marking them. */
function layOut(words, { onWord } = {}) {
  const nodes = [];
  const paragraphs = [];
  words.forEach((word) => {
    const node = h("span.w", {}, word.text);
    nodes.push(node);
    paragraphs[word.para] ??= h("p");
    paragraphs[word.para].append(node, " ");
  });
  const text = h("div.text", {}, paragraphs.filter(Boolean));
  if (onWord) {
    text.addEventListener("click", (event) => {
      const i = nodes.indexOf(event.target.closest(".w"));
      if (i >= 0) onWord(i);
    });
    // One tab stop for the page; arrows walk through the words.
    let at = 0;
    text.tabIndex = 0;
    text.setAttribute("aria-label", t("tap_hint"));
    text.addEventListener("keydown", (event) => {
      const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (by) {
        nodes[at].classList.remove("open");
        at = Math.min(nodes.length - 1, Math.max(0, at + by));
        nodes[at].classList.add("open");
        nodes[at].scrollIntoView({ block: "nearest" });
        event.preventDefault();
      } else if (event.key === "Enter") onWord(at);
    });
    text.addEventListener("blur", () => drawer.hidden && nodes[at].classList.remove("open"));
  }
  return { text, nodes };
}

const splitForPreview = (text) =>
  text.split("\n").flatMap((line, para) => line.split(/\s+/).filter(Boolean).map((word) => ({ text: word, para })));

// --- home ----------------------------------------------------------------------

let watchNext = null; // the sound for an example that was asked for on the home page

// The same slip in every language: the story says blue, the reader said new.
const SLIPS = {
  "hi-IN": ["नीली", "नई"],
  "bn-IN": ["নীল", "নতুন"],
  "mr-IN": ["निळे", "नवे"],
  "te-IN": ["నీలం", "కొత్త"],
  "ta-IN": ["நீலப்", "புதிய"],
  "gu-IN": ["ભૂરું", "નવું"],
  "kn-IN": ["ನೀಲಿ", "ಹೊಸ"],
  "ml-IN": ["നീല", "പുതിയ"],
  "pa-IN": ["ਨੀਲੀ", "ਨਵੀਂ"],
  "od-IN": ["ନୀଳ", "ନୂଆ"],
  "en-IN": ["blue", "new"],
};

// One letter to stand for each language, as on a school alphabet chart. Marathi's own ळ, since अ is taken.
const LETTERS = {
  "hi-IN": "अ", "bn-IN": "অ", "mr-IN": "ळ", "te-IN": "అ", "ta-IN": "அ", "gu-IN": "અ",
  "kn-IN": "ಅ", "ml-IN": "അ", "pa-IN": "ੳ", "od-IN": "ଅ", "en-IN": "A",
};

const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** The first page, which shows by itself what a reading looks like: words take ink, and one slip is marked. */
function openingPage(code) {
  const sample = start.samples[code];
  const [printed, spoken] = SLIPS[code];
  const { text, nodes } = layOut(splitForPreview(sample.text));
  const ribbon = h("div.ribbon");
  const first = text.firstElementChild.querySelectorAll(".w").length;
  const slip = [...nodes].findIndex((node) => node.textContent.startsWith(printed));
  const word = (own, meaning) => [h("b", { lang: code }, own), code === "en-IN" ? "" : ` (${meaning})`];
  const caption = h("p.caption", {}, h("span", {}, t("page_says"), " ", word(printed, t("blue"))), h("span", {}, t("reader_said"), " ", word(spoken, t("new"))));
  const sheet = h("article.sheet.preview.opening", {}, ribbon, h("h2", { lang: code }, sample.title), text, caption);
  text.lang = code;

  const inked = (i, fresh) => {
    nodes[i].className = `w ${i === slip ? "miss" : "ok"}${fresh ? " fresh" : ""}`;
    if (i !== slip) return;
    nodes[i].append(h("span.said", { "aria-hidden": "true" }, spoken));
    caption.classList.add("shown");
  };
  const moveTo = (i) => ribbon.style.setProperty("--to", `${nodes[i].getBoundingClientRect().bottom - sheet.getBoundingClientRect().top + 10}px`);

  let playing = true;
  const settle = () => {
    playing = false;
    for (let i = 0; i < first; i++) if (nodes[i].className === "w") inked(i, false);
    moveTo(first - 1);
  };
  const play = async () => {
    await document.fonts.ready;
    if (calm.matches) return settle();
    const wait = (ms) => new Promise((done) => setTimeout(done, ms));
    await wait(700);
    for (let i = 0; i < first && playing && sheet.isConnected; i++) {
      moveTo(i);
      inked(i, true);
      await wait(i === slip ? 1300 : 90 + 16 * nodes[i].textContent.length);
    }
  };
  return { sheet, play, stop: () => (playing = false) };
}

/** What happens to a page, told with pieces of the page itself. */
function story(code) {
  const words = splitForPreview(start.samples[code].text.split("\n")[0]);
  const [printed, spoken] = SLIPS[code];
  const slip = words.findIndex((w) => w.text.startsWith(printed));
  const ends = (w) => /[।.]$/.test(w.text);
  let from = slip;
  while (from > 0 && !ends(words[from - 1])) from--;
  let to = slip;
  while (to < words.length - 1 && !ends(words[to])) to++;
  const piece = (list, ink) => {
    const { text, nodes } = layOut(list);
    nodes.forEach((node, i) => ink(i) && node.classList.add("ok"));
    text.lang = code;
    return h("div.piece.preview", { lang: code }, text);
  };
  const part = (title, body, picture) => h("section.part", {}, h("div", {}, h("h2", {}, t(title)), h("p", {}, t(body))), picture);
  return [
    part("while_reading", "while_reading_text", piece(words.slice(0, from), (i) => i < Math.ceil(from * 0.6))),
    part("when_slip", "when_slip_text", h("div.piece.pair", { lang: code }, h("span.w.miss", {}, printed, h("span.said", {}, spoken)))),
    part("days_later", "days_later_text", h("div.piece", {}, h("p.asked", {}, t("story_question")), piece(words, (i) => i >= from && i <= to))),
  ];
}

async function home(here) {
  const [fresh, pages] = await Promise.all([api("/start"), api("/pages")]);
  if (!here()) return;
  start = fresh;
  let chosen = localStorage.getItem("panna.sample") || "hi-IN";
  if (!start.samples[chosen]) chosen = "hi-IN";

  let opening = null;
  let busy = false;
  leave = () => opening?.stop();

  const begin = async (watching = false) => {
    if (!start.allowed) return go("#/access");
    if (busy) return;
    busy = true;
    const sample = start.samples[chosen];
    // Sound may only start inside a tap, and the page is not open yet.
    const sound = watching ? new AudioContext() : null;
    sound?.resume();
    try {
      const page = await api("/pages", { method: "POST", json: { ...sample, language: chosen, label: sample.title, title: undefined } });
      if (!here()) return sound?.close();
      watchNext = sound;
      go(`#/page/${page.id}`);
    } catch (error) {
      sound?.close();
      throw error;
    } finally {
      busy = false;
    }
  };
  // Without access there is still the video, and the page on this screen that reads itself.
  const watch = () => (start.allowed ? button(t("watch_slip"), held(() => begin(true)), "go.call") : h("a.go.call", { href: "/demo.mp4?v=2" }, t("watch_video")));
  const addOne = () => (start.allowed ? button(t("add_page"), () => go("#/add"), "plain") : button(t("read_with"), () => go("#/access"), "plain"));

  const holder = h("div.compact.holder");
  const parts = h("div.wrap.parts");
  const letters = start.languages.map((l) =>
    button(
      [h("span.letter", { "aria-hidden": "true" }, LETTERS[l.code]), h("span.name", {}, l.own_name)],
      () => {
        chosen = l.code;
        localStorage.setItem("panna.sample", chosen);
        showSample();
      },
      "tongue",
      { lang: l.code, "aria-label": l.name === l.own_name ? l.name : `${l.own_name}, ${l.name}` },
    ),
  );
  const showSample = () => {
    opening?.stop();
    opening = openingPage(chosen);
    holder.replaceChildren(opening.sheet);
    letters.forEach((node, i) => node.setAttribute("aria-pressed", String(start.languages[i].code === chosen)));
    parts.replaceChildren(...story(chosen));
    opening.play();
  };

  const edge = h("div.edge", { role: "img", "aria-label": t("pages_of", start.pages_read, start.goal) }, start.pages_read ? h("i") : null);
  edge.style.setProperty("--leaf", `${Math.max(3, Math.min(12, 304 / start.goal))}px`);
  edge.style.setProperty("--read", `${Math.min(1, start.pages_read / start.goal) * 100}%`);

  const setGoal = async () => {
    const wanted = Number(prompt(t("goal_prompt"), start.goal));
    if (!Number.isInteger(wanted) || wanted < 1 || wanted > 5000) return;
    await api("/goal", { method: "PUT", json: { goal: wanted } });
    await show();
  };

  const mine = pages.length > 0 &&
    h(
      "div.wrap.mine",
      {},
      h(
        "section.shelf",
        {},
        h("h2", {}, t("your_pages")),
        h("ul", {}, pages.map((page) => h("li", {}, h("a", { href: `#/page/${page.id}` }, h("strong", { lang: page.language }, nameOf(page)), h("span", {}, page.report?.accuracy != null ? t("read_as_printed", percent(page.report.accuracy)) : t("not_read_yet")))))),
      ),
      h(
        "section.goal",
        {},
        h("h2", {}, t("your_book")),
        edge,
        h("p", {}, t("pages_of", start.pages_read, start.goal)),
        start.streak ? h("p", {}, t("streak", start.streak)) : null,
        button(t("change_goal"), held(setGoal)),
      ),
    );

  main.replaceChildren(
    h(
      "div.home",
      {},
      h(
        "div.wrap.hero",
        {},
        h(
          "div.lede",
          {},
          h("h1", {}, h("span", {}, t("tagline")), " ", h("span", {}, t("tagline_2"))),
          h("p", {}, t("intro")),
          start.due ? h("div.row.today", {}, h("strong", {}, t("recall_due", start.due)), button(t("recall_now"), () => go("#/recall"), "go")) : null,
          h("div.row.acts", {}, watch(), h("p.aside", {}, t(start.allowed ? "watch_note" : "video_note")), addOne()),
        ),
        holder,
      ),
      h(
        "section.chart",
        { "aria-labelledby": "chart-title" },
        h("div.wrap", {}, h("div.row.pick", {}, h("h2", { id: "chart-title" }, t("sample_in")), button(t("read_this"), held(() => begin()))), h("div.tongues", {}, letters, button([h("span.letter.plus", { "aria-hidden": "true" }), h("span.name", {}, t("own_page"))], () => go("#/add"), "tongue.own"))),
      ),
      mine || null,
      h("div.white", {}, parts),
      h(
        "div.wrap.how",
        {},
        h("section", {}, h("h2", {}, t("ears")), h("dl", {}, t("ears_list").map(([name, does]) => h("div", {}, h("dt", {}, name), h("dd", {}, does))))),
        h("section", {}, h("h2", {}, t("how_well")), h("dl.score", {}, t("scores").map(([figure, of]) => h("div", {}, h("dt", {}, figure), h("dd", {}, of)))), h("p", {}, t("how_well_text")), h("p", {}, h("a", { href: "https://github.com/Raghav-56/kaan" }, t("source")))),
      ),
      h(
        "div.closing",
        {},
        h("div.wrap", {}, h("p.hang", { lang: "hi", "aria-hidden": "true" }, "कान"), h("p.means", {}, t("means")), h("div.row.acts", {}, watch(), addOne())),
      ),
      h("footer.wrap", {}, h("p", {}, t("privacy")), h("p", {}, t("set_in")), pages.length ? button(t("forget"), held(forget)) : null),
    ),
  );
  showSample();
}

const nameOf = (page) => [page.book, page.label].filter(Boolean).join(", ") || language(page.language).own_name;

async function forget() {
  if (!confirm(t("forget_confirm"))) return;
  await api("/me", { method: "DELETE" });
  await show();
}

// --- adding a page ---------------------------------------------------------------

/** Photos come sideways, huge, or in formats Document AI does not take. Redraw as a sensible JPEG. */
async function shrink(file) {
  const picture = await createImageBitmap(file, { imageOrientation: "from-image" }).catch(() => null);
  if (!picture) throw new Error("bad_image");
  const scale = Math.min(1, 2200 / Math.max(picture.width, picture.height));
  const canvas = h("canvas", { width: Math.round(picture.width * scale), height: Math.round(picture.height * scale) });
  canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
}

// --- access ----------------------------------------------------------------------

const ASK = `https://github.com/Raghav-56/kaan/issues/new?${new URLSearchParams({
  title: "Access to Kaan",
  body: "Hi Raghav, I'd like to read with Kaan.\n\nHow to reach me with a code (anyone can read this issue): ",
})}`;

/** Reading spends the owner's Sarvam credit, so a shared copy can ask for a code first. */
function access() {
  if (start.allowed) return go("#/");
  const code = h("input", { autocomplete: "off", autocapitalize: "off", spellcheck: false, maxLength: 200, required: true });
  const enter = held(async () => {
    if (!code.value.trim()) return code.focus();
    await api("/access", { method: "POST", json: { code: code.value } });
    start = await api("/start");
    go("#/");
    tell(t("access_open"));
  });
  const submit = h("button.go", { type: "submit" }, t("access_enter"));
  const form = h("form.stack", { onsubmit: (event) => (event.preventDefault(), enter({ currentTarget: submit })) }, h("label.field", {}, t("access_code"), code), submit);
  main.replaceChildren(
    h(
      "div.narrow",
      {},
      h(
        "section.sheet.stack",
        {},
        h("h1.title", {}, t("read_with")),
        h("p", {}, t("access_why")),
        form,
        h("p", {}, t("access_none"), " ", h("a", { href: ASK, target: "_blank", rel: "noopener" }, t("access_ask")), ". ", t("access_public")),
        h("p", {}, h("a", { href: "https://github.com/Raghav-56/kaan#run-it-yourself" }, t("access_own"))),
      ),
    ),
  );
}

async function add() {
  if (!start.allowed) return go("#/access");
  let code = localStorage.getItem("panna.sample") || "hi-IN";
  const area = h("textarea", { maxLength: 6000 });
  const book = h("input", { maxLength: 120, value: localStorage.getItem("panna.book") || "" });
  const label = h("input", { maxLength: 60 });
  const prompt = h("span", {}, t("or_type"));
  const photo = h("input", { type: "file", accept: "image/*", hidden: true });
  const status = h("p.soft", { role: "status" });
  let here = true;
  leave = () => (here = false);

  const take = button(t("take_photo"), () => photo.click(), "go");
  photo.onchange = () => {
    const [file] = photo.files;
    photo.value = "";
    scan(file);
  };
  const scan = async (file) => {
    if (!file || take.disabled) return;
    take.disabled = true;
    status.textContent = t("reading_photo");
    status.classList.add("busy");
    try {
      const { id } = await api("/scans", { method: "POST", form: { image: await shrink(file), language: code } });
      const until = Date.now() + 90_000;
      for (let wait = 1200; here; wait = Math.min(4000, wait * 1.3)) {
        await new Promise((r) => setTimeout(r, wait));
        const scan = await api(`/scans/${id}`);
        if (scan.done) {
          area.value = scan.text;
          prompt.textContent = t("check_text");
          area.focus();
          break;
        }
        if (Date.now() > until) throw new Error("sarvam_slow");
      }
    } catch (error) {
      complain(error);
    } finally {
      take.disabled = false;
      status.textContent = "";
      status.classList.remove("busy");
    }
  };

  const save = async () => {
    if (!area.value.trim()) throw new Error("no_text_found");
    localStorage.setItem("panna.book", book.value.trim());
    localStorage.setItem("panna.sample", code);
    const page = await api("/pages", { method: "POST", json: { text: area.value, language: code, book: book.value, label: label.value } });
    go(`#/page/${page.id}`);
  };

  const place = h("div.place", {}, take, h("p.soft", {}, t("drop_here")), status, photo);
  place.addEventListener("dragover", (event) => (event.preventDefault(), place.classList.add("over")));
  place.addEventListener("dragleave", () => place.classList.remove("over"));
  place.addEventListener("drop", (event) => {
    event.preventDefault();
    place.classList.remove("over");
    scan(event.dataTransfer.files[0]);
  });

  const sheet = h("section.sheet", { lang: code });
  sheet.append(
    h("h1.title", {}, t("add_title")),
    h("label.field", {}, t("page_language"), languageSelect(code, (value) => (sheet.lang = code = value))),
    place,
    h("label.field", {}, prompt, area),
    h("label.field", {}, h("span", {}, t("book_name"), " ", h("small", {}, t("optional"))), book),
    h("label.field", {}, h("span", {}, t("page_name"), " ", h("small", {}, t("optional"))), label),
    h("div.row", {}, button(t("open_page"), held(save), "go")),
  );
  main.replaceChildren(h("div.narrow", {}, sheet));
}

// --- reading a page -----------------------------------------------------------------

async function reading(id, here) {
  const page = await api(`/pages/${id}`);
  if (!here()) return;
  const { text, nodes } = layOut(page.words, { onWord: (i) => openWord(i) });
  const ribbon = h("div.ribbon");
  const sheet = h(
    "article.sheet",
    { lang: page.language },
    ribbon,
    page.label || page.book ? h("h1", {}, page.label || page.book, page.label && page.book ? h("small", {}, page.book) : null) : null,
    text,
  );
  const bar = h("div.bar");
  const after = h("div");
  main.replaceChildren(sheet, bar, after);

  let marks = page.words.map(() => ({ status: "unread" }));
  let clips = []; // this reading's own audio, kept only in this tab
  let recorder = null;
  let example = false; // whether that reading was Bulbul's
  let live = true;
  leave = () => {
    live = false;
    recorder?.stop();
    hush();
    closeWord();
  };

  const mark = (i, next, fresh = true) => {
    marks[i] = next;
    nodes[i].className = `w ${next.status}${fresh ? " fresh" : ""}`;
  };
  const moveRibbon = (cursor) => {
    const word = nodes[Math.min(cursor, nodes.length - 1)];
    const bottom = word.getBoundingClientRect().bottom - sheet.getBoundingClientRect().top;
    ribbon.style.setProperty("--to", `${bottom + 12}px`);
    const line = word.getBoundingClientRect();
    if (recorder && (line.bottom > innerHeight - 140 || line.top < 60)) word.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  function idle() {
    bar.replaceChildren(
      button(page.report || (clips.length && !example) ? t("read_again") : t("start_reading"), held(() => begin()), "go"),
      button(t("listen_first"), listen),
      button(t("watch_example"), held(() => begin(true))),
      h("p", {}, t("tap_hint")),
    );
  }

  async function listen() {
    hush();
    const mine = turn;
    const on = () => mine === turn;
    bar.replaceChildren(button(t("stop"), hush, "go"));
    const fetchSentence = (k) => api(`/pages/${id}/sentences/${k}/speech`, { blob: true });
    try {
      let next = fetchSentence(0);
      for (let k = 0; k < page.sentences.length && on() && live; k++) {
        const blob = await next;
        if (k + 1 < page.sentences.length) (next = fetchSentence(k + 1)).catch(() => {});
        if (!on() || !live) break;
        const words = nodes.filter((_, i) => page.words[i].sentence === k);
        words.forEach((w) => w.classList.add("speaking"));
        words[0]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        await play(blob);
        words.forEach((w) => w.classList.remove("speaking"));
      }
    } catch (error) {
      complain(error);
    }
    if (live && !recorder) idle();
  }

  /** Follows the reader, or, for an example, Bulbul reading with a few words wrong. */
  async function begin(watching = false, sound = undefined) {
    if (!start.ready) throw new Error("no_key");
    hush();
    if (watching) sound ??= new AudioContext();
    let over = () => {};
    let failed = null;
    const open = watching
      ? fromSounds(
          (k) => (k < page.sentences.length ? api(`/pages/${id}/example/${k}/speech`, { blob: true }) : Promise.resolve(null)),
          (error) => (error && complain((failed = error)), over()),
          sound,
        )
      : undefined;
    example = watching;
    closeWord();
    after.replaceChildren();
    clips = [];
    page.words.forEach((_, i) => mark(i, { status: "unread" }, false));
    sheet.classList.remove("finished");
    const status = h("p.busy", { role: "status" }, t(watching ? "starting_example" : "starting"));
    bar.replaceChildren(status);
    let read;

    // The two ways a first reading goes wrong without any error: a silent microphone, and speech from elsewhere.
    let loudest = 0;
    let astray = 0;

    // Clips are sent one at a time so the page is always followed in order.
    let queue = Promise.resolve();
    const send = async (clip) => {
      const form = { clip: wavBlob(clip.samples), offset: clip.start.toFixed(3) };
      for (let attempt = 1; ; attempt++) {
        try {
          const reply = await api(`/reads/${read}/clips`, { method: "POST", form });
          Object.entries(reply.marks).forEach(([i, next]) => mark(Number(i), next));
          if (live) moveRibbon(reply.cursor);
          if (live && !reply.cursor && reply.heard && ++astray === 2) tell(t("off_page", reply.heard.slice(0, 60)));
          return;
        } catch (error) {
          const passing = ["sarvam_busy", "sarvam_slow", "sarvam_unreachable", "offline"].includes(error.message);
          if (!passing || attempt === 3) {
            failed = error;
            complain(error);
            return;
          }
          await new Promise((r) => setTimeout(r, 1000 * attempt));
        }
      }
    };

    try {
      read = (await api(`/pages/${id}/reads`, { method: "POST" })).id;
      recorder = await recordReading({
        open,
        onClip: (clip) => {
          clips.push(clip);
          queue = queue.then(() => send(clip));
        },
        onLevel: (level) => {
          loudest = Math.max(loudest, level);
          ribbon.style.setProperty("--voice", Math.min(1, level * 9).toFixed(2));
        },
        onLost: () => complain(new Error("mic_lost")),
      });
    } catch (error) {
      idle();
      throw error;
    }
    if (!live) return recorder.stop();
    const mine = recorder;
    // The example stands still until its sound may play, so ask for the tap that lets it.
    if (watching && sound.state === "suspended") {
      complain(new Error("sound_held"));
      const wake = () => sound.state === "suspended" && sound.resume();
      addEventListener("pointerup", wake, { once: true });
      addEventListener("keydown", wake, { once: true });
    }
    setTimeout(() => live && recorder === mine && !watching && loudest < 0.004 && complain(new Error("mic_quiet")), 7000);
    // The listening test beside this app found that a voice below the room's own noise is where words get lost.
    setTimeout(() => live && recorder === mine && !watching && loudest >= 0.004 && !mine.hears() && complain(new Error("mic_faint")), 10000);
    sheet.classList.add("reading");
    moveRibbon(0);

    const stop = async () => {
      if (!recorder) return;
      recorder.stop();
      recorder = null;
      sheet.classList.remove("reading");
      ribbon.style.setProperty("--voice", 0);
      bar.replaceChildren(h("p.busy", { role: "status" }, t("finishing")));
      await queue;
      try {
        const report = await api(`/reads/${read}/finish${watching ? "?example=true" : ""}`, { method: "POST" });
        if (!watching) page.report = report;
        report.marks.forEach((next, i) => mark(i, next, false));
        sheet.classList.add("finished");
        showReport(report);
      } catch (error) {
        // Stopping an example before its first word is no fault of the microphone.
        if (failed || !watching || error.message !== "heard_nothing") complain(failed ?? error);
      }
      if (live) idle();
    };
    over = stop;
    bar.replaceChildren(
      button(t(watching ? "stop" : "done_reading"), held(stop), "go"),
      h("p", { role: "status" }, h("strong.busy", {}, t(watching ? "example_reading" : "listening")), h("br"), t(watching ? "example_hint" : "keep_reading")),
    );
    if (watching && failed) await stop(); // it went wrong before there was anything to stop
  }

  function showReport(report) {
    const hard = report.look_again;
    const shown = [...hard].sort((a, b) => (marks[a].status === "skip") - (marks[b].status === "skip") || page.words[b].core.length - page.words[a].core.length).slice(0, 6).sort((a, b) => a - b);
    const facts = [report.accuracy != null && t("report_accuracy", percent(report.accuracy)), report.wpm && t("report_pace", report.wpm)].filter(Boolean);
    const rows = shown.map((i) => {
      const row = h("li", {}, h("b", {}, page.words[i].core), h("span.said", {}, marks[i].status === "skip" ? t("passed_over") : t("heard_as", marks[i].heard)));
      const settled = () => row.querySelector(".said").replaceChildren(t("settled"));
      row.append(wordActions(i, row.querySelector(".said"), settled));
      return row;
    });
    after.replaceChildren(
      h(
        "section.after",
        { lang: page.language },
        h("div", {}, h("h2", {}, t(example ? "example_over" : "report", report.reached, report.words)), h("p", {}, facts.join(", ") + (facts.length ? "." : ""))),
        hard.length ? h("div", {}, h("h3", {}, t("look_again")), h("p.soft", {}, t("look_again_why"))) : h("p", {}, t("all_clear")),
        hard.length ? h("ul.hard", {}, rows) : null,
        hard.length > shown.length ? h("p.soft", {}, t("more_words", hard.length - shown.length)) : null,
        noteBox(),
        h("div.row", {}, button(t("to_questions"), () => go(`#/page/${id}/recall`), "go")),
      ),
    );
    after.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  // --- one word ---

  /** The reader's own voice saying word i, cut from this reading. */
  function ownVoice(i) {
    const { start: from, end: to } = marks[i];
    if (from == null || to == null) return null;
    const clip = clips.find((c) => from >= c.start - 0.01 && from < c.start + c.samples.length / RATE);
    if (!clip) return null;
    const at = (s) => Math.max(0, Math.round((s - clip.start) * RATE));
    return clip.samples.slice(at(from - 0.12), at(to + 0.15));
  }

  function wordActions(i, out, onSettled = () => {}) {
    const base = `/pages/${id}/words/${i}`;
    const settle = async () => {
      await api(`${base}/settled`, { method: "POST" });
      mark(i, { ...marks[i], status: "ok" });
      onSettled();
    };
    const attempt = held(async (event) => {
      const node = event.currentTarget;
      hush();
      const recording = await recordOnce({ seconds: 6, quietAfter: 0.9 });
      node.textContent = t("say_now");
      node.classList.add("busy");
      try {
        const samples = await recording.samples;
        if (samples.length < 0.2 * RATE) throw new Error("heard_nothing");
        const result = await api(`${base}/try`, { method: "POST", form: { clip: wavBlob(samples) } });
        if (result.right) {
          await settle();
          out.textContent = t("try_right");
        } else out.textContent = t("try_wrong", result.heard);
      } finally {
        node.textContent = t("say_it");
        node.classList.remove("busy");
      }
    });
    const mine = ownVoice(i);
    const doubtful = ["miss", "skip"].includes(marks[i].status);
    return h(
      "div.row",
      {},
      button(t("hear"), held(() => hear(`${base}/speech`))),
      mine && button(t(example ? "hear_slip" : "hear_you"), () => (hush(), play(wavBlob(mine)))),
      button(t("meaning"), held(async () => {
        out.textContent = (await api(`${base}/meaning?to=${explainIn(page.language)}`)).meaning;
      })),
      !/\p{Nd}/u.test(page.words[i].core) && button(t("say_it"), attempt),
      doubtful && !example && button(t("was_right"), held(settle)),
    );
  }

  function openWord(i) {
    if (recorder) return;
    closeWord();
    nodes[i].classList.add("open");
    const out = h("p.out", { role: "status" }, marks[i].status === "miss" ? t("heard_as", marks[i].heard) : "");
    const others = start.languages.filter((l) => l.code !== page.language);
    const sentence = page.words[i].sentence;
    const whole = button("", held(async () => {
      out.textContent = (await api(`/pages/${id}/sentences/${sentence}/translation?to=${explainIn(page.language)}`)).text;
    }));
    const relabel = () => (whole.textContent = t("sentence_in", language(explainIn(page.language))[current === "en" ? "name" : "own_name"]));
    relabel();
    const choose = languageSelect(explainIn(page.language), (value) => {
      localStorage.setItem("panna.explain", value);
      relabel();
    }, others);
    choose.className = "inline-select";
    drawer.replaceChildren(
      h("p.word", { lang: page.language }, page.words[i].core),
      button(t("close"), closeWord, "plain.shut"),
      wordActions(i, out),
      out,
      h("div.row", {}, whole, h("label.row", {}, h("span.soft", {}, t("explain_in")), choose)),
    );
    drawer.lang = page.language;
    drawer.hidden = false;
  }

  function closeWord() {
    drawer.hidden = true;
    nodes.forEach((n) => n.classList.remove("open"));
  }

  // --- a note about the page ---

  function noteBox() {
    const area = h("textarea", { value: page.note, maxLength: 2000, style: "min-height:6rem" });
    const holder = h("div.stack");
    const save = held(async (event) => {
      const node = event.currentTarget;
      page.note = (await api(`/pages/${id}`, { method: "PATCH", json: { note: area.value } })).note;
      node.textContent = t("saved");
      setTimeout(() => (node.textContent = t("save")), 1500);
    });
    const speak = button(t("speak_note"), held(async () => {
      hush();
      const recording = await recordOnce({ seconds: 28 });
      const stop = button(t("stop"), recording.stop, "go");
      speak.after(stop);
      speak.classList.add("busy");
      try {
        const samples = await recording.samples;
        stop.remove();
        if (!samples.length) throw new Error("heard_nothing");
        page.note = area.value = (await api(`/pages/${id}/note`, { method: "POST", form: { clip: wavBlob(samples) } })).note;
        draw();
      } finally {
        stop.remove();
        speak.classList.remove("busy");
      }
    }));
    const draw = () =>
      holder.replaceChildren(
        ...(page.note ? [h("label.field", {}, t("your_note"), area), h("div.row", {}, button(t("save"), save), speak)] : [h("div.row", {}, speak, h("span.soft", {}, t("note_hint")))]),
      );
    draw();
    return holder;
  }

  idle();
  if (page.report) sheet.classList.add("finished");
  after.replaceChildren(
      h("section.after", { lang: page.language }, noteBox(), h("div.row", {}, page.report && button(t("to_questions"), () => go(`#/page/${id}/recall`), "go"), button(t("delete_page"), held(async () => {
        if (!confirm(t("delete_confirm"))) return;
        await api(`/pages/${id}`, { method: "DELETE" });
        go("#/");
      })))),
  );
  if (watchNext) {
    const sound = watchNext;
    watchNext = null;
    begin(true, sound).catch(complain);
  }
}

// --- recalling ---------------------------------------------------------------------------

async function recall(here, pageId) {
  const sheet = h("section.sheet");
  main.replaceChildren(h("div.recall", {}, sheet));
  let live = true;
  let recording = null;
  leave = () => {
    live = false;
    recording?.stop();
    hush();
  };

  let cards;
  if (pageId) {
    sheet.append(h("div.ribbon"), h("p.busy", { role: "status" }, t("making_questions")));
    try {
      cards = await api(`/pages/${pageId}/cards`, { method: "POST" });
    } catch (error) {
      if (!live) return;
      sheet.replaceChildren(
        h("div.ribbon"),
        h("p", { role: "alert" }, errorText(error)),
        h("div.row", {}, button(t("retry"), show, "go"), button(t("home"), () => go("#/"))),
      );
      return;
    }
  } else cards = await api("/review");
  if (!here()) return;

  const kept = new Set(); // words of this page that a good answer keeps in ink

  const finished = async () => {
    const title = h("h1", { style: "font:600 1.75rem/1.2 Anek,sans-serif;margin:0" }, t("all_done"));
    const home = h("div.row", {}, button(t("home"), () => go("#/"), "go"));
    const plain = () => sheet.replaceChildren(h("div.ribbon"), title, h("p", {}, t("all_done_text")), home);
    if (!kept.size) return plain();
    // The page comes back pale, and what was remembered takes ink again.
    const page = await api(`/pages/${pageId}`).catch(() => null);
    if (!live) return;
    if (!page) return plain();
    const { text, nodes } = layOut(page.words);
    sheet.lang = page.language;
    sheet.replaceChildren(h("div.ribbon"), title, h("div.keepsake", {}, text), h("p", {}, t("stays_in_ink")), home);
    [...kept].sort((a, b) => a - b).forEach((i, k) => setTimeout(() => nodes[i]?.classList.add("ok", "fresh"), 900 + 140 * k));
  };

  function ask(k) {
    if (!live) return;
    if (k >= cards.length) return finished();
    const card = cards[k];
    const isWord = card.kind === "word";
    const out = h("div.stack");
    const controls = h("div.row.controls");
    const ribbon = h("div.ribbon");
    ribbon.style.setProperty("--to", `${4 + (18 * (k + 1)) / cards.length}rem`);
    const name = [card.book, card.label].filter(Boolean).join(", ");
    sheet.lang = card.language;
    sheet.replaceChildren(
      ribbon,
      h("p.soft", {}, isWord ? t("word_card") : t("question_n", k + 1, cards.length), name && !pageId ? h("span", {}, `. ${t("from_page", name)}`) : null),
      h("p.ask", {}, card.prompt),
      controls,
      out,
    );
    const say = () => hear(`/cards/${card.id}/speech`);
    const next = button(t("next"), () => (hush(), ask(k + 1)), "go");

    const verdict = (result) => {
      const level = result.level;
      if (pageId) result.kept?.forEach((i) => kept.add(i));
      out.replaceChildren(
        ...[
          level !== undefined &&
            h("div.level", {}, h("strong", {}, t("levels")[level]), h("div.fill", { "aria-hidden": "true" }, [0, 1, 2].map((i) => h(i < level ? "i.on" : "i"))), h("span.soft", {}, t("ask_again", result.days))),
          !isWord || !result.right
            ? h(
                "dl",
                {},
                result.heard && h("div", {}, h("dt", {}, t("you_said")), h("dd", {}, result.heard)),
                !isWord && h("div", {}, h("dt", {}, t("page_said")), h("dd", {}, result.answer)),
                h("div", {}, h("dt", {}, t("on_page")), h("dd", {}, result.quote)),
              )
            : null,
        ].filter(Boolean),
      );
      controls.replaceChildren(next);
      next.focus();
    };

    const selfGrade = (result) => {
      verdict(result);
      const choose = (remembered) => held(async () => verdict({ ...result, ...(await api(`/cards/${card.id}/self`, { method: "POST", json: { remembered } })) }));
      controls.replaceChildren(h("p", {}, t(result.heard ? "unsure" : "did_you")), button(t("yes_remembered"), choose(true), "go"), button(t("no_forgot"), choose(false)));
    };

    const answer = held(async () => {
      hush();
      recording = await recordOnce(isWord ? { seconds: 6, quietAfter: 0.9 } : { seconds: 28 });
      if (!live) return closeMics();
      controls.replaceChildren(isWord ? h("p.busy", {}, t("say_now")) : button(t("finish_answer"), recording.stop, "go"), isWord ? "" : h("span.busy", {}, t("listening")));
      const samples = await recording.samples;
      recording = null;
      if (!live) return;
      try {
        if (!samples.length) throw new Error("heard_nothing");
        controls.replaceChildren(h("p.busy", { role: "status" }, t("weighing")));
        const result = await api(`/cards/${card.id}/answer`, { method: "POST", form: { clip: wavBlob(samples) } });
        if (result.sure) verdict(result);
        else selfGrade(result);
      } catch (error) {
        offer();
        throw error;
      }
    });

    const offer = () =>
      controls.replaceChildren(
        button(isWord ? t("say_it") : t("answer_aloud"), answer, "go"),
        button(isWord ? t("hear") : t("hear_question"), held(say)),
        isWord ? "" : button(t("show_answer"), held(async () => selfGrade(await api(`/cards/${card.id}/answer`)))),
        isWord ? "" : h("span.soft", {}, t("answer_hint")),
      );
    offer();
    if (!isWord && start.ready) say().catch(() => {});
  }
  ask(0);
}

// --- getting around ---------------------------------------------------------------------------

function header() {
  const other = current === "en" ? "hi" : "en";
  $("top").replaceChildren(
    h("a.mark", { href: "#/", lang: "hi", "aria-label": `Kaan, ${t("home")}` }, h("span.hang", {}, "कान"), h("span.latin", { lang: "en" }, "Kaan")),
    button(INTERFACES[other], async () => {
      useInterface(other);
      header();
      await show();
    }, "plain.switch", { lang: other }),
  );
  document.querySelector(".banner")?.remove();
  const banner = start.demo ? t("demo_banner") : start.ready ? null : t("no_key_banner");
  if (banner) $("top").after(h("p.banner", { role: "note" }, banner));
}

/** A screen that could not open says why, in place, and offers the way on. */
function stuck(error, again) {
  if (!(error.message in t("errors"))) console.error(error);
  document.body.dataset.screen = "stuck";
  main.replaceChildren(
    h("div.narrow", {}, h("section.sheet", { role: "alert" }, h("div.ribbon"), h("h1.title", {}, t("stuck")), h("p", {}, errorText(error)), h("div.row", {}, button(t("retry"), held(again), "go"), start && button(t("home"), () => go("#/"))))),
  );
}

let visit = 0;

async function show() {
  const mine = ++visit;
  const here = () => mine === visit;
  leave();
  closeMics();
  hush();
  leave = () => {};
  const [, screen, id, more] = location.hash.split("/");
  document.body.dataset.screen = screen || "home";
  try {
    if (screen === "add") await add();
    else if (screen === "access") access();
    else if (screen === "recall") await recall(here);
    else if (screen === "page" && more === "recall") await recall(here, Number(id));
    else if (screen === "page") await reading(Number(id), here);
    else await home(here);
  } catch (error) {
    if (error.message === "no_page") return go("#/");
    if (error.message === "need_access") return go("#/access");
    if (here()) stuck(error, show);
  }
  scrollTo(0, 0);
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !drawer.hidden) drawer.querySelector(".shut").click();
});

async function open() {
  try {
    start = await api("/start");
  } catch (error) {
    return stuck(error, open);
  }
  header();
  if (!opened) {
    opened = true;
    addEventListener("hashchange", async () => {
      await show();
      main.focus({ preventScroll: true });
    });
  }
  await show();
  const wrong = new URLSearchParams(location.search).get("access"); // a code link that did not work
  if (wrong) {
    history.replaceState(null, "", `/${location.hash}`);
    if (wrong in t("errors")) tell(t("errors")[wrong]);
  }
}

onFailure(() => complain(new Error("sound_failed")));

let opened = false;
useInterface(current);
await open();
