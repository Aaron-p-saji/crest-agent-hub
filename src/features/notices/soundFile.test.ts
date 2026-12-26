// The user's own sound file, picked in the settings window and played by the notch: the real store.ts loaded twice, once as each
// window, over one saved state and one copy of the file. Node cannot load the rest of what store.ts imports, so each gets fakes instead.

import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { readFileSync } from "node:fs";
import { makeStore } from "../../lib/storeCore.ts";
import { NOTICE_DEFAULTS } from "./rules.ts";

const storeUrl = new URL("./store.ts", import.meta.url).href;
const imports = [...readFileSync(new URL(storeUrl), "utf8").matchAll(/^import \{(.*)\} from "(.*)";$/gm)];
registerHooks({
  resolve(specifier, context, next) {
    if (!context.parentURL?.startsWith(storeUrl)) return next(specifier, context);
    if (specifier.startsWith("./")) return next(`${specifier}.ts`, context);
    const names = imports.filter((i) => i[2] === specifier).flatMap((i) => i[1].split(",").map((n) => n.trim()).filter((n) => !n.startsWith("type ")));
    const fakes = `globalThis.${new URL(context.parentURL).search.slice(1)}`;
    return { url: `data:text/javascript,${encodeURIComponent(`export const { ${names} } = ${fakes};`)}`, shortCircuit: true };
  },
});

const saved = new Map([["settings", JSON.stringify({ notices: { ...NOTICE_DEFAULTS, soundFile: "ping.wav" }, presentation: {} })]]);
const targets = { notch: new EventTarget(), page: new EventTarget() };
/** The copy in Crest's data folder, and the sounds the notch made. */
let copy = "[ping]";
const played: unknown[] = [];

function fakes(own: "notch" | "page", askNotch: (action: { kind: string; what: string }) => void) {
  const other = targets[own === "notch" ? "page" : "notch"];
  const setItem = (key: string, value: string) => {
    saved.set(key, value);
    other.dispatchEvent(Object.assign(new Event("storage"), { key }));
  };
  const settings = makeStore<Record<string, unknown>>({}, { key: "settings", storage: { getItem: (key) => saved.get(key) ?? null, setItem }, target: targets[own] as unknown as Window });
  const noticeSource = { readSound: async () => copy, pickSound: async () => ((copy = "[ping, edited]"), "ping.wav"), status: async () => ({}) };
  return {
    askNotch, settings, isNotchWindow: own === "notch",
    updateSettings: (patch: (s: object) => object) => settings.set((s) => ({ ...s, ...patch(s) })),
    noticeSource: new Proxy(noticeSource, { get: (real, name) => real[name as keyof typeof real] ?? (async () => {}) }),
    playNotice: (sound: unknown) => own === "notch" && played.push(sound),
    createStore: <T>(initial: T) => makeStore(initial, null),
    decodeSound: async (bytes: string) => bytes,
    alarmRinging: () => false, presentingNow: () => false, holdOpen: () => {},
    systemControls: { focus: async () => ({ active: false }) }, windowShell: { onHidden: () => {} },
    focusMode: makeStore(false, null), fullscreen: makeStore(false, null), privacy: makeStore({}, null), screen: makeStore("normal", null),
  };
}

test("a sound file picked again under its old name is the one the notch plays (#276)", async () => {
  const load = async (own: string) => (await import(`${storeUrl}?${own}`)) as typeof import("./store");
  Object.assign(globalThis, { window: globalThis, notch: fakes("notch", () => {}) });
  const notch = await load("notch");
  Object.assign(globalThis, { page: fakes("page", (a) => a.kind === "refresh" && a.what === "notices" && notch.refreshStatus()) });
  const page = await load("page");
  const plays = async () => {
    await notch.playReminderSound("file");
    await new Promise((done) => setTimeout(done));
    return played.at(-1);
  };

  notch.startNotices();
  assert.equal(await plays(), "[ping]");
  await page.pickSoundFile(() => {});
  assert.equal(await plays(), "[ping, edited]");
});
