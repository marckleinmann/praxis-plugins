#!/usr/bin/env node
// moxley-connect.mjs: connects this computer to a Moxley account, so the paid
// Moxley for Construction plugins can install and check access.
//
//   node moxley-connect.mjs link              ask Moxley for a code; print the code and the address to open
//   node moxley-connect.mjs link --wait       wait (up to 9 minutes) for the code to be approved, then save the key
//   node moxley-connect.mjs settings          show the exact Claude Code settings entry this computer needs
//   node moxley-connect.mjs settings --write  add that entry to ~/.claude/settings.json (only after the person's yes)
//   node moxley-connect.mjs headers           print the catalog headers for Claude Code (exit 1 when not connected)
//   node moxley-connect.mjs status            say whether this computer is connected and the account is active,
//                                             and which plugin names it is on (old, moving to Moxley, moved)
//   node moxley-connect.mjs catalog --rev 2 [--installed <file> | --installed -]
//                                             one decision per tool: "install <name> <version>", "update <name> <version>"
//                                             or "skip <name>: <why>". Reads Claude's list of installed plugins from
//                                             this computer, from <file>, or from what is piped in with "-" (exit 2
//                                             when that list cannot be read; 3 with one sentence when there is nothing
//                                             to do; 10 when the free core has to be moved first)
//   claude plugin list --json | node moxley-connect.mjs begin --installed -
//                                             write down that a computer with the free core and no paid tool moves to
//                                             Moxley now, so its paid tools come under the new names (exit 3 when it
//                                             is not such a computer, or Moxley itself is not installed yet)
//   node moxley-connect.mjs helper            bring the copy in ~/.moxley up to date and say its revision (exit 8 when
//                                             it still differs from this script)
//   node moxley-connect.mjs helper --check [<script>]
//                                             only compare that copy with <script>, the connect plugin's own
//                                             scripts/moxley-connect.mjs, or with this script when none is named (exit 8
//                                             when they differ). Run from the copy itself, it needs <script> (exit 2)
//   node moxley-connect.mjs unlink            forget this computer's key; with --settings, also take the entry out
//   claude plugin marketplace list --json | node moxley-connect.mjs core-source
//                                             say whether Moxley's own source (moxley-plugins) is known (exit 6 when not)
//   claude plugin list --json | node moxley-connect.mjs merlins
//                                             list the installed copies of the core under both its names, and the
//                                             commands that update what is here (exit 6 when the one this computer
//                                             needs is missing from moxley-plugins, 7 when one is here twice)
//   claude plugin list --json | node moxley-connect.mjs leftovers
//                                             print the command that takes away each early Moxley copy, one that
//                                             came from an old list, once the same tool from the new list is here
//   node moxley-connect.mjs claude-path       say whether the claude command is on the PATH, and the fix (exit 5 or 6)
//
// The computer's key lives in ~/.moxley/device.json, readable only by this user (mode 0600).
// No command ever prints it, except `headers`, whose output goes straight to Claude Code.
// `catalog` sends the key to Moxley to read the list, and prints only names and versions.
// It also keeps those names in ~/.moxley/catalog.json with the time they were read, so the Moxley
// home can say "part of your account, not installed on this computer". That file never holds the key.
//
// Until December 2026 the tools had other names and came from other lists: merlin-... from praxis-construction,
// the free core from praxis-plugins, the key in ~/.praxis. Those lists stay as they are for computers that have not
// moved. This script reads the new lists only. It copies a key it finds in ~/.praxis, so nobody connects twice, and
// it never writes there. ~/.moxley/names.json says where this computer stands: "moving" means a move has begun,
// "moved" means no old paid plugin is left, and "old" means a move was taken back. With no file the state is worked
// out from what is installed.
// The file belongs to one Claude configuration folder (CLAUDE_CONFIG_DIR), as the plugins do. It has nothing
// to do with the account: another account on this computer finds the same plugins.
// Commands that only read (headers, catalog, helper --check) never touch the copy in ~/.moxley.
// link --wait, settings --write and helper bring it up to date, and never put an older script over a newer one.
// No dependencies beyond Node 18 or later.

import { chmodSync, copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, renameSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { homedir, hostname, platform, userInfo } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

/** A setting for tests and for Moxley's own computers. The names from before the rename still count. */
const setting = (name) => process.env[`MOXLEY_${name}`] || process.env[`PRAXIS_${name}`];
const BASE = (setting("ACCESS_URL") ||
  "https://kygwvipemaghfgeukqzn.supabase.co/functions/v1/construction-access").replace(/\/+$/, "");
const CATALOG = "moxley-tools";
const OLD_CATALOG = "praxis-construction";
const LIST = "moxley/marketplace.json";
const WIN = platform() === "win32";
const HOME = homedir();
const DIR = join(HOME, ".moxley");
const DEVICE = join(DIR, "device.json");
const OLD_DEVICE = join(HOME, ".praxis", "device.json");
const PENDING = join(DIR, "link-pending.json");
const CATALOG_FILE = join(DIR, "catalog.json");
const SELF_COPY = join(DIR, "moxley-connect.mjs");
const CLAUDE_DIR = process.env.CLAUDE_CONFIG_DIR || join(HOME, ".claude");
const NAMES_FILE = join(DIR, CLAUDE_DIR === join(HOME, ".claude") ? "names.json" : `names-${createHash("sha256").update(CLAUDE_DIR).digest("hex").slice(0, 12)}.json`);
const INSTALLED = join(CLAUDE_DIR, "plugins", "installed_plugins.json");
const SETTINGS = join(CLAUDE_DIR, "settings.json");
const SETTINGS_BACKUP = `${SETTINGS}.bak-moxley-connect`;
const WAIT_LIMIT_MS = Number(setting("WAIT_LIMIT_MS") || 9 * 60_000);
const CHECK_LIMIT_MS = 5_000;

// The revision of this script as the copy in ~/.moxley. Raise it by one in every release that changes
// this file: installSelf() reads this line out of the copy already there and never puts a lower
// number over a higher one. Keep the line in this exact shape, at the start of a line.
// This is not the "--rev 2" of `catalog`, which says which instructions are asking.
export const HELPER_REV = 5;

const say = (line = "") => process.stdout.write(`${line}\n`);
const fail = (line, code = 1) => {
  process.stderr.write(`${line}\n`);
  process.exit(code);
};

// ── files ────────────────────────────────────────────────────────────────────
function ensureDir() {
  mkdirSync(DIR, { recursive: true, mode: 0o700 });
  if (!WIN) chmodSync(DIR, 0o700);
}

/** Write a private file: temp file at 0600, then rename, so no reader ever sees it half-written or open. */
function writePrivate(path, data) {
  ensureDir();
  const tmp = `${path}.tmp-${process.pid}`;
  writeFileSync(tmp, data, { mode: 0o600 });
  if (!WIN) chmodSync(tmp, 0o600);
  renameSync(tmp, path);  // safe: on this computer only, outside the business folder: no sync program holds it
}

/** PowerShell and Notepad put an invisible mark in front of what they write. It is not part of the JSON. */
const parse = (text) => JSON.parse(text.replace(/^\uFEFF/, ""));

function readJson(path) {
  try {
    return parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

function removeIfThere(path) {
  if (existsSync(path)) unlinkSync(path);  // safe: on this computer only, outside the business folder: no sync program holds it
}

const keyIn = (path) => {
  const d = readJson(path);
  return d && typeof d.secret === "string" && d.secret.length >= 40 ? d : null;
};
/** This computer's key: its own file, or the one from before the rename. */
const device = () => keyIn(DEVICE) || keyIn(OLD_DEVICE);

/** A computer connected before the rename keeps its connection: copy the key. The old file stays as it is,
 *  because the old plugins read it for as long as they are here. When both are there, the later connection counts:
 *  somebody may have connected again with the old plugin. Not being able to copy it changes nothing. */
function adoptKey() {
  const mine = keyIn(DEVICE), old = keyIn(OLD_DEVICE);
  const since = (d) => Date.parse(d?.linked_at) || 0;
  if (old && (!mine || (old.secret !== mine.secret && since(old) > since(mine)))) takeOldKey();
}

function takeOldKey() {
  try {
    writePrivate(DEVICE, readFileSync(OLD_DEVICE));
  } catch { /* device() still finds the old file when there is no other */ }
}

/** What Moxley says about this computer's key: { d, r } with r the answer, or { d, fault } when there was none. A key
 *  Moxley no longer knows is not the end when the old file holds another one that it does know. */
async function askAboutKey() {
  adoptKey();
  const ask = async (d) => {
    try {
      return { d, r: await call("pass", { secret: d.secret, limitMs: CHECK_LIMIT_MS }) };
    } catch (fault) {
      return { d, fault };
    }
  };
  const mine = device();
  if (!mine) return { d: null };
  const answer = await ask(mine);
  const old = keyIn(OLD_DEVICE);
  if (!keyGone(answer) || !old || old.secret === mine.secret) return answer;
  const other = await ask(old);
  if (!other.r || keyGone(other)) return answer;
  takeOldKey();
  return other;
}
/** The computer itself was taken off the account, or was never on it. An account that is paused or closed is not that. */
const keyGone = ({ r }) => !!r && ["NOT_LINKED", "REVOKED"].includes(r.data?.error);

// ── names: old, moving, moved ────────────────────────────────────────────────
// The one table of twins: each old paid plugin and the name it moves to. Everything that asks
// "is this an old name", "what is its twin" or "is an old paid plugin still here" reads this table.
export const TWINS = [
  ["merlin-for-construction", "moxley-for-construction"],
  ["merlin-builder", "moxley-builder"],
  ["merlin-contractor", "moxley-contractor"],
  ["merlin-marketing", "moxley-marketing"],
  ["merlin-training", "moxley-training"],
];
// The free core under its two names. It comes from its own source, so it is not in the paid table.
export const OLD_CORE = "merlin";
export const NEW_CORE = "moxley";
const productOf = (core) => core[0].toUpperCase() + core.slice(1);
const NEW_OF = new Map(TWINS);
const isNewName = (name) => /^moxley(-|$)/.test(name);

/** The paid plugins from the new list on this computer, as a Map of name to version. Pure: it takes
 *  Claude's own record already parsed, in either shape Claude writes it:
 *  ~/.claude/plugins/installed_plugins.json  { plugins: { "name@source": [ { version } ] } }
 *  claude plugin list --json                  [ { id: "name@source", version } ]
 *  Only plugins from the paid catalog count. Anything else is not a record, and throws. */
export function installedNames(record) {
  const have = new Map();
  const tail = `@${CATALOG}`;
  for (const [id, version] of installedIds(record)) {
    if (id.endsWith(tail)) have.set(id.slice(0, -tail.length), typeof version === "string" && version ? version : null);
  }
  return have;
}

/** The old paid plugins that are still here: their id, with the name of the new one that replaces it. A person moves
 *  these, on a call. */
export function oldPaid(record) {
  const tail = `@${OLD_CATALOG}`;
  return new Map(installedIds(record).map(([id]) => id).filter((id) => id.endsWith(tail) && NEW_OF.has(id.slice(0, -tail.length))).map((id) => [id, NEW_OF.get(id.slice(0, -tail.length))]));
}

/** From 23 December 2026 until the new lists came, Moxley's tools were on the old lists under their new names. Such
 *  a copy never gets another update. It is no move: the same tool comes from the new list, and then the early copy
 *  goes. Returns the ids that may go now, in the order they go: a paid tool when the same name from the new list is
 *  here too; the early core last, and only when no early paid tool stays that needs it. The old connect plugin goes
 *  as well, once this one is here and no Merlin plugin is left for it to look after. */
export function earlyCopies(record) {
  const all = new Set(installedIds(record).map(([id]) => id));
  const nameIn = (id) => id.split("@")[0];
  const early = (list) => [...all].filter((id) => isNewName(nameIn(id)) && id.endsWith(`@${list}`));
  const paid = early(OLD_CATALOG).filter((id) => all.has(`${nameIn(id)}@${CATALOG}`));
  const stays = early(OLD_CATALOG).length > paid.length;
  const free = early(OLD_SOURCE).filter((id) => all.has(`${nameIn(id)}@${CORE_SOURCE}`) && !(nameIn(id) === NEW_CORE && stays));
  const oldConnect = `praxis-connect@${OLD_SOURCE}`;
  const merlinLeft = [...all].some((id) => /^merlin(-|$)/.test(nameIn(id)) || id === `takeoff@${OLD_CATALOG}`);
  const last = all.has(oldConnect) && all.has(`moxley-connect@${CORE_SOURCE}`) && !merlinLeft ? [oldConnect] : [];
  return [...paid, ...free.sort((a, b) => (nameIn(a) === NEW_CORE) - (nameIn(b) === NEW_CORE)), ...last];
}

/** Every installed plugin in Claude's record, from any source, as [ "name@source", version ] pairs. */
function installedIds(record) {
  const ids = [];
  if (Array.isArray(record)) {
    for (const p of record) if (p && typeof p.id === "string") ids.push([p.id, p.version]);
  } else if (record && typeof record === "object" && record.plugins && typeof record.plugins === "object" && !Array.isArray(record.plugins)) {
    for (const [id, copies] of Object.entries(record.plugins)) {
      if (Array.isArray(copies) && copies.length) ids.push([id, copies[0]?.version]);
    }
  } else {
    throw new Error("expected Claude's list of installed plugins");
  }
  return ids;
}

/** Work the state out from what is installed, for a computer with no names.json. Any paid plugin from the new list
 *  means a move has at least begun; it is finished when no old one is left beside it. With none yet, a computer that
 *  has the new core and neither the old core nor an old paid plugin started on Moxley: it has nothing to move, so it
 *  is "moved". Beside either of those the new core alone begins nothing: "old". With no core at all nothing here is
 *  from before the rename, so it is "moved" too. */
export function stateFromInstalled(record) {
  const old = oldPaid(record).size > 0;
  if (installedNames(record).size) return old ? "moving" : "moved";
  return old || coresIn(record).has(OLD_CORE) ? "old" : "moved";
}

/** Which cores are here. The free core from before the rename counts from any source. */
const coresIn = (record) => new Set(installedIds(record).map(([id]) => id.split("@")[0]).filter((name) => name === OLD_CORE || name === NEW_CORE));

const savedNames = () => {
  const n = readJson(NAMES_FILE);
  return n && typeof n === "object" && (n.names === "moving" || n.names === "moved" || n.names === "old") ? n : null;
};

/** Where this computer stands: "old", "moving" or "moved". names.json decides when it is there and
 *  makes sense. A lost or odd file is not "old": the state is worked out from the install record
 *  (the one passed in, or this computer's own). Only when that cannot be read either is it "old".
 *  Reads only, never writes. */
export function namesState(record) {
  const saved = savedNames();
  if (saved) return saved.names;
  try {
    return stateFromInstalled(record ?? readJson(INSTALLED));
  } catch {
    return "old";
  }
}

/** Record that this computer is moving or has moved, with the account it was linked to at the time.
 *  The move writes this, and settleNames() below. There is no way back to "old" here: a computer that
 *  began a move never falls back. `since` is kept when the state does not change. Every field this
 *  script does not know stays as it was: another version may have put it there. */
export function writeNames(names, accountCode = device()?.account_code ?? null) {
  if (names !== "moving" && names !== "moved") throw new Error('the state is "moving" or "moved"');
  const before = savedNames();
  const kept = readJson(NAMES_FILE);
  writePrivate(NAMES_FILE, JSON.stringify({
    v: 1,
    ...(kept && typeof kept === "object" && !Array.isArray(kept) ? kept : {}),
    names,
    account_code: accountCode,
    since: before?.names === names && typeof before.since === "string" ? before.since : new Date().toISOString(),
  }, null, 2) + "\n");
}

/** Only for the way back (move.mjs): write down that this computer is on the old names again. Taking the file away
 *  would not say that: with new paid plugins still installed, the state would be worked out as moving or moved, and
 *  the next "update my Moxley tools" would install new ones again. The next move writes over it. */
export function writeOldAgain() {
  const kept = readJson(NAMES_FILE);
  writePrivate(NAMES_FILE, JSON.stringify({
    v: 1,
    ...(kept && typeof kept === "object" && !Array.isArray(kept) ? kept : {}),
    names: "old",
    since: new Date().toISOString(),
  }, null, 2) + "\n");
}

/** Write "moved" down for a computer whose install record says so and whose names.json says nothing,
 *  before the first list request: a computer that started on Moxley, or one that lost the file. It does
 *  is not a move. A state another version wrote and this one does not know is left alone. Not being able to write it changes nothing:
 *  the same answer is worked out again next time.
 *  "moving" is finished here too, once neither the old core nor an old paid plugin is left: the move of a
 *  free computer ends with a removal in Claude's own screen, and nothing tells this script about that. */
function settleNames(record) {
  const there = readJson(NAMES_FILE)?.names;
  if (typeof there === "string" && there && there !== "moving") return;
  const cores = coresIn(record);
  if (stateFromInstalled(record) !== "moved" || (there === "moving" && (cores.has(OLD_CORE) || !cores.has(NEW_CORE)))) return;
  try {
    writeNames("moved");
  } catch { /* worked out again next time */ }
}

// One sentence on where the computer stands, and the words that work next. The words are this connect
// plugin's own: whichever connect plugin prints them also answers them, from `catalog --rev 2`.
// Before a move nothing is said about names.
const STATE = {
  moving: "This computer is moving to Moxley and is not finished yet.",
  moved: "This computer is on Moxley.",
};
const NEXT_WORDS = {
  moving: "To go on, open a new chat and say: update my Moxley tools",
  moved: "To update its tools, open a new chat and say: update my Moxley tools",
};
export const stateLine = (state) => `${STATE[state]} ${NEXT_WORDS[state]}`;

// ── network ──────────────────────────────────────────────────────────────────
async function call(route, { method = "GET", body, secret, limitMs = 15_000 } = {}) {
  const headers = { accept: "application/json" };
  if (body) headers["content-type"] = "application/json";
  if (secret) headers.authorization = `Bearer ${secret}`;
  const res = await fetch(`${BASE}/${route}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(limitMs),
  });
  let data = {};
  try {
    data = await res.json();
  } catch { /* an empty or non-JSON answer */ }
  return { status: res.status, data };
}

const offline = (e) =>
  e?.name === "TimeoutError" || e?.name === "AbortError" || e?.cause?.code === "ENOTFOUND" ||
  e?.cause?.code === "ECONNREFUSED" || e?.cause?.code === "ECONNRESET" || e?.message === "fetch failed";

function computerName() {
  // On a Mac, the name the person gave it in System Settings ("Sam's MacBook Pro");
  // the host name is often just "Mac".
  if (platform() === "darwin") {
    try {
      const n = execFileSync("scutil", ["--get", "ComputerName"], { encoding: "utf8", timeout: 2000 }).trim();
      if (n) return n.slice(0, 100);
    } catch { /* fall back to the host name */ }
  }
  const host = hostname().replace(/\.local$/i, "").replace(/[-_]+/g, " ").trim();
  let user = "";
  try {
    user = userInfo().username;
  } catch { /* no user name on this system */ }
  return (host || (user ? `${user}'s computer` : "Computer")).slice(0, 100);
}

// ── link ─────────────────────────────────────────────────────────────────────
async function linkStart(name) {
  const known = await askAboutKey();
  if (known.d && !keyGone(known)) {
    say("This computer is already connected to a Moxley account.");
    say("To connect it to a different account, first run: unlink");
    return;
  }
  let r;
  try {
    r = await call("link-start", { method: "POST", body: { computer_name: name || computerName() } });
  } catch (e) {
    fail(offline(e) ? "Could not reach Moxley. Check the internet connection and try again." : `Could not start: ${e.message}`);
  }
  if (r.status !== 200 || !r.data.code || !r.data.poll_secret) {
    fail(r.data.message || `Moxley did not give a code (status ${r.status}). Try again in a minute.`);
  }
  const address = `${r.data.connect_url}?code=${encodeURIComponent(r.data.code)}`;
  writePrivate(PENDING, JSON.stringify({
    poll_secret: r.data.poll_secret,
    code: r.data.code,
    address,
    expires_at: r.data.expires_at,
    poll_seconds: r.data.poll_seconds || 3,
  }));
  say(`Code: ${r.data.code}`);
  say(`Open: ${address}`);
  say(`The code works for 10 minutes. Open the address above and sign in with your email. The code is already in the address, so type it only if the page asks; then press Check the code. Check the computer's name, then press Connect this computer.`);
}

async function linkWait() {
  const pending = readJson(PENDING);
  if (!pending?.poll_secret) {
    if (device()) return say("This computer is already connected to a Moxley account.");
    fail("There is no code waiting. Start again with: link");
  }
  const until = Math.min(Date.now() + WAIT_LIMIT_MS, Date.parse(pending.expires_at) || Infinity);
  const every = Math.max(1, Number(pending.poll_seconds) || 3) * 1000;
  let misses = 0;
  while (Date.now() < until) {
    let r;
    try {
      r = await call("link-poll", { method: "POST", body: { poll_secret: pending.poll_secret }, limitMs: 10_000 });
      misses = 0;
    } catch (e) {
      if (!offline(e) || ++misses > 5) fail("Lost the connection to Moxley while waiting. Start again with: link");
      await sleep(every);
      continue;
    }
    if (r.status === 200 && r.data.status === "ok" && r.data.device_secret) {
      writePrivate(DEVICE, JSON.stringify({
        v: 1,
        device_id: r.data.device_id,
        account_code: r.data.account_code,
        secret: r.data.device_secret,
        linked_at: new Date().toISOString(),
      }, null, 2) + "\n");
      removeIfThere(PENDING);
      const helper = installSelf();
      say(`Connected. This computer is now linked to the Moxley account ${r.data.account_code}.`);
      if (helper === "failed") {
        say(HELPER_FAILED);
        process.exitCode = 9;
      }
      return;
    }
    if (r.status === 200 && r.data.status === "waiting") {
      await sleep(every);
      continue;
    }
    removeIfThere(PENDING);
    fail(r.data.message || `The code was not approved (status ${r.status}). Start again with: link`);
  }
  if (Date.now() >= (Date.parse(pending.expires_at) || Infinity)) {
    removeIfThere(PENDING);
    fail("The code expired before it was approved. Start again with: link");
  }
  fail(`Still waiting for the code to be approved.${pending.address ? ` Open: ${pending.address}` : ""} Run link --wait again to keep waiting.`, 4);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** The revision a copy of this script says it is: the number on its own HELPER_REV line. A copy from
 *  before that line existed, or a file that is not this script at all, counts as revision 0. */
export function helperRev(text) {
  const m = /^[ \t]*(?:export[ \t]+)?(?:const|let|var)[ \t]+HELPER_REV[ \t]*=[ \t]*(\d+)/m.exec(String(text));
  return m ? Number(m[1]) : 0;
}

const readBytes = (path) => {
  try {
    return readFileSync(path);
  } catch {
    return null;
  }
};

// A short stop between the two tries of a refresh, without making installSelf() asynchronous.
const pause = (ms) => {
  try {
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
  } catch { /* no pause on this system: try again at once */ }
};

/** Keep a copy of this script at ~/.moxley/moxley-connect.mjs: the settings entry calls it there, and
 *  a plugin update can move or replace the plugin's own folder.
 *  The copy is never downgraded: a copy whose own revision is higher than this script's is left alone,
 *  so an older connect plugin still on this computer cannot take the names header away again.
 *  A same or lower revision is replaced, by temp file and rename, so Claude never reads half a file.
 *  A refresh that fails (Windows can refuse to replace a file in use) is tried once more. Then the
 *  command that asked for it says so and stops: Claude reads the paid list through this copy.
 *  Returns "same", "written", "newer" (left alone) or "failed". */
function installSelf() {
  try {
    const mine = readFileSync(fileURLToPath(import.meta.url));
    const copy = readBytes(SELF_COPY);
    if (copy && copy.equals(mine)) return "same";
    if (copy && helperRev(copy) > HELPER_REV) return "newer";
    ensureDir();
    const tmp = `${SELF_COPY}.tmp-${process.pid}`;
    for (let attempt = 1; attempt <= 2; attempt++) {
      try {
        writeFileSync(tmp, mine, { mode: 0o700 });
        if (!WIN) chmodSync(tmp, 0o700);
        renameSync(tmp, SELF_COPY);  // safe: on this computer only, outside the business folder: no sync program holds it
        return "written";
      } catch {
        try {
          removeIfThere(tmp);
        } catch { /* the temp file is not there, or cannot be removed */ }
        if (attempt === 1) pause(200);
      }
    }
  } catch { /* this script or its folder cannot be read or made: give up below */ }
  return "failed";
}

const HELPER_FAILED = "A small file Claude needs for the paid tools, ~/.moxley/moxley-connect.mjs, could not be written just now. Another program may hold it. Quit Claude fully, open it again, and say the same words once more.";

const realPath = (path) => {
  try {
    return realpathSync(path);
  } catch {
    return null;
  }
};

/** `helper`: bring the copy up to date, then say where it stands. `helper --check [<script>]`: only
 *  compare, with the connect plugin's own script named by its path, or with this script when none is.
 *  Exit 0 when the copy is that very script, 8 when it is missing or differs in any way, 2 when there
 *  is nothing to compare with: comparing the copy with itself would always say "the same". */
function helper(checkOnly, against) {
  const from = against ?? fileURLToPath(import.meta.url);
  const theirs = readBytes(from);
  if (!theirs) fail(`Could not read ${from}, so nothing was compared.`, 2);
  if (realPath(from) === realPath(SELF_COPY)) {
    fail("That is the helper copy itself, so there is nothing to compare it with. Name the connect plugin's own script: helper --check <plugin folder>/scripts/moxley-connect.mjs", 2);
  }
  if (!checkOnly) adoptKey();
  const result = checkOnly ? null : installSelf();
  const which = against === undefined ? "this script" : "the plugin's script";
  const Which = which[0].toUpperCase() + which.slice(1);
  const wanted = helperRev(theirs);
  const copy = readBytes(SELF_COPY);
  if (copy && copy.equals(theirs)) {
    return say(`The helper copy is the same as ${which} (revision ${wanted}).`);
  }
  if (!copy) {
    say(`There is no helper copy on this computer. ${Which} is revision ${wanted}.`);
  } else {
    const rev = helperRev(copy);
    say(`The helper copy is revision ${rev}. ${Which} is revision ${wanted}.`);
    if (rev === wanted) say("They carry the same revision but are not the same file.");
  }
  if (result === "newer") say("The helper copy is newer, so it was left as it is.");
  if (result === "failed") {
    say(HELPER_FAILED);
    return void (process.exitCode = 9);
  }
  process.exitCode = 8;
}

// ── settings ─────────────────────────────────────────────────────────────────
// On Windows the helper names the full home path with forward slashes, because Claude Code may run
// it in cmd, PowerShell or Git Bash, and %USERPROFILE% expands only in cmd.
export function settingsEntry(win = WIN, home = HOME) {
  const helper = win
    ? `node "${home.replace(/\\/g, "/")}/.moxley/moxley-connect.mjs" headers`
    : 'node "$HOME/.moxley/moxley-connect.mjs" headers';
  return {
    source: { source: "url", url: `${BASE}/${LIST}`, headersHelper: helper },
    autoUpdate: true,
  };
}

function readSettings() {
  if (!existsSync(SETTINGS)) return {};
  const raw = readFileSync(SETTINGS, "utf8");
  if (!raw.replace(/^\uFEFF/, "").trim()) return {};
  try {
    const s = parse(raw);
    if (s && typeof s === "object" && !Array.isArray(s)) return s;
  } catch { /* fall through */ }
  fail(`${SETTINGS} is not valid JSON, so nothing was changed. Fix that file first.`, 2);
}

/** Claude's settings file can hold keys, and some people keep it as a link into another folder. So a change keeps the
 *  file's own rights and goes to the place the link leads to. */
function writeSettings(s) {
  const target = existsSync(SETTINGS) ? realpathSync(SETTINGS) : SETTINGS;
  const mode = existsSync(target) ? statSync(target).mode & 0o777 : 0o600;
  const tmp = `${target}.tmp-${process.pid}`;
  writeFileSync(tmp, JSON.stringify(s, null, 2) + "\n", { mode });
  if (!WIN) chmodSync(tmp, mode);
  renameSync(tmp, target);  // safe: on this computer only, outside the business folder: no sync program holds it
}

function settings(write) {
  const entry = settingsEntry();
  const current = readSettings().extraKnownMarketplaces?.[CATALOG];
  const same = JSON.stringify(current) === JSON.stringify(entry);
  if (!write) {
    say(`File: ${SETTINGS}`);
    say(same ? "Already there, nothing to change:" : current ? "Will replace the existing moxley-tools entry with:" : "Will add, under extraKnownMarketplaces:");
    say(JSON.stringify({ [CATALOG]: entry }, null, 2));
    return;
  }
  adoptKey();
  if (!device()) fail("Connect this computer first (link), then add the settings entry.");
  // First, because the entry points at this copy: with no copy Claude could read no list at all.
  if (installSelf() === "failed") fail(`${HELPER_FAILED} The settings were not changed.`, 9);
  if (same) return say(`${SETTINGS} already has the moxley-tools entry. Nothing changed.`);
  const s = readSettings();
  mkdirSync(dirname(SETTINGS), { recursive: true });
  if (existsSync(SETTINGS)) copyFileSync(SETTINGS, SETTINGS_BACKUP);
  s.extraKnownMarketplaces = { ...(s.extraKnownMarketplaces || {}), [CATALOG]: entry };
  writeSettings(s);
  say(`Added the moxley-tools entry to ${SETTINGS}.`);
  if (existsSync(SETTINGS_BACKUP)) say(`The previous file is kept at ${SETTINGS_BACKUP}.`);
  say("Claude reads this setting when it starts.");
}

/** Takes this list's entry out, and the one from before the rename: they hold the same key. */
function removeSettingsEntry() {
  const s = readSettings();
  const there = [CATALOG, OLD_CATALOG].filter((name) => s.extraKnownMarketplaces?.[name]);
  if (!there.length) return there;
  copyFileSync(SETTINGS, SETTINGS_BACKUP);
  for (const name of there) delete s.extraKnownMarketplaces[name];
  if (!Object.keys(s.extraKnownMarketplaces).length) delete s.extraKnownMarketplaces;
  writeSettings(s);
  return there;
}

// ── headers, status, unlink ──────────────────────────────────────────────────
/** What Claude Code sends with its own requests for the paid list. No network call. */
function headers() {
  const d = device();
  if (!d) process.exit(1);
  process.stdout.write(JSON.stringify({ Authorization: `Bearer ${d.secret}` }));
}

async function status() {
  const { d, r, fault } = await askAboutKey();
  const inSettings = !!readSettings().extraKnownMarketplaces?.[CATALOG];
  if (!d) {
    say("This computer is not connected to a Moxley account. Say: connect this computer.");
    if (readJson(PENDING)) say("A code is waiting for approval. Run link --wait after approving it.");
    if (STATE[namesState()]) say(STATE[namesState()]);  // the words that work next are the ones above: connect first
    return void (process.exitCode = 3);
  }
  say(`Connected to the Moxley account ${d.account_code} since ${String(d.linked_at).slice(0, 10)}.`);
  say(inSettings ? "Claude Code settings: the Moxley catalog entry is in place." : "Claude Code settings: the Moxley catalog entry is missing. Run settings to see it.");
  if (STATE[namesState()]) say(stateLine(namesState()));
  if (fault) {
    say(offline(fault) ? "Could not reach Moxley just now, so the account was not checked." : `Check failed: ${fault.message}`);
    process.exitCode = 5;
  } else if (r.status === 200 && r.data.expires_at) {
    say(`Account active. This computer's pass is good until ${r.data.expires_at.slice(0, 10)}.`);
  } else {
    say(r.data.message || `Moxley answered ${r.status}.`);
    process.exitCode = 3;
  }
}

/** Keep the names of the tools this account may install in ~/.moxley/catalog.json, with the time
 *  they were read. The Moxley home reads that file, and never the network, to tell "part of your
 *  account, not installed on this computer" from "not activated". Names, versions and a time only:
 *  never the key, an address or a header. A failure to write is ignored, because the list on screen
 *  is what the person asked for. */
function saveCatalog(plugins) {
  try {
    writePrivate(CATALOG_FILE, JSON.stringify({
      v: 1,
      checked_at: new Date().toISOString(),
      plugins: plugins.slice(0, 50).map((p) => ({
        name: p.name.slice(0, 100),
        version: typeof p.version === "string" && p.version ? p.version.slice(0, 40) : null,
      })),
    }, null, 2) + "\n");
  } catch { /* the list is still printed */ }
}

/** Moxley said this account may not read the list. The saved names are no longer true, so drop them. */
function forgetCatalog() {
  try {
    removeIfThere(CATALOG_FILE);
  } catch { /* nothing to drop, or the file cannot be removed: the answer on screen stands */ }
}

const versionOf = (p) => (typeof p.version === "string" && p.version ? p.version : "(no version listed)");

/** What to do with each name Moxley listed. Pure: `plugins` is the list, `have` the Map from installedNames(),
 *  `state` is "old", "moving" or "moved". One rule: nothing is installed or updated on a computer that has not begun
 *  to move, because the new paid plugins need the new core, and the state says whether that core is there and checked.
 *  An installed tool always says "update", current or not: updating a current tool changes nothing.
 *  Each row: { name, version, action: "install" | "update" | "skip", why }. */
export function catalogDecisions(plugins, have, state) {
  return plugins.map((p) => ({
    name: p.name,
    version: versionOf(p),
    action: state === "old" ? "skip" : have.has(p.name) ? "update" : "install",
    why: state === "old" ? "not moved" : null,
  }));
}

/** Claude's list of installed plugins for `catalog --rev 2`: this computer's own record, a file
 *  named with --installed, or what is piped in with `--installed -`. A list that cannot be read
 *  stops the command (exit 2) before anything is asked or printed: guessing "nothing is installed"
 *  could put a plugin beside its twin. */
async function readInstalled(from) {
  const what = from === "-" ? "what was piped in" : from || INSTALLED;
  let record = null;
  try {
    if (from === "-") {
      let raw = "";
      for await (const c of process.stdin) raw += c;
      record = parse(raw);
    } else {
      record = parse(readFileSync(from || INSTALLED, "utf8"));
    }
    installedNames(record);
  } catch {
    fail(`Could not read Claude's list of installed plugins from ${what}, so nothing was decided. Pipe it in: claude plugin list --json | node moxley-connect.mjs catalog --rev 2 --installed -`, 2);
  }
  return record;
}

/** What this account may install, as one decision per tool, read from the same list Claude Code reads. Prints names
 *  and versions only, never the key or any header.
 *  A clear answer from Moxley (a list, an empty list, a refusal) updates ~/.moxley/catalog.json.
 *  No answer (offline, a server fault) leaves that file as it was. */
async function catalog(rev, installedFrom) {
  if (rev !== null && rev !== "2") {
    fail("This copy of the connect script knows catalog --rev 2 only. Update the Moxley connect plugin, then try again.", 2);
  }
  const d = device();
  if (!d) {
    say("This computer is not connected to a Moxley account, so there is no list to read.");
    return void (process.exitCode = 3);
  }
  // Read before Moxley is asked: with no install record there is nothing to decide by.
  const record = await readInstalled(installedFrom);
  settleNames(record);
  const state = namesState(record);
  const left = [...oldPaid(record).keys()];
  if (left.length && state === "moved") {
    say(`This computer is on Moxley, and ${left.length === 1 ? "one tool is" : "some tools are"} still here from before the new name: ${left.map((id) => id.split("@")[0]).join(", ")}. Remove ${left.length === 1 ? "it" : "them"} in Claude's Plugins screen, then say the same words again.`);
    return void (process.exitCode = 3);
  }
  let r;
  try {
    r = await call(LIST, { secret: d.secret, limitMs: CHECK_LIMIT_MS * 2 });
  } catch (e) {
    say(offline(e) ? "Could not reach Moxley just now, so the list was not read." : `Could not read the list: ${e.message}`);
    return void (process.exitCode = 5);
  }
  if (r.status !== 200) {
    if (r.status === 401 || r.status === 403) forgetCatalog();
    say(r.data.message || `Moxley answered ${r.status}, so the list was not read.`);
    return void (process.exitCode = 3);
  }
  const listed = Array.isArray(r.data.plugins)
    ? r.data.plugins.filter((p) => p && typeof p.name === "string" && p.name.trim())
    : [];
  if (state === "old" && mayBegin(record) && listed.length) {
    say(`${productOf(OLD_CORE)} is now called ${productOf(NEW_CORE)}, and the paid tools come under the new name. This computer has the free plugin only, so that one is moved first. Projects and files stay as they are.`);
    return void (process.exitCode = 10);
  }
  const rows = catalogDecisions(listed, installedNames(record), state);
  saveCatalog(listed.filter((p, i) => rows[i].action !== "skip"));
  if (!listed.length) {
    say("Nothing is set up for this account yet.");
    return void (process.exitCode = 3);
  }
  if (rows.every((row) => row.action === "skip")) {
    say("The tools on this computer still have their old name, and Moxley moves them with you on a call. They keep working until then, and nothing was changed. Email support@moxleyai.com to set a time.");
    return void (process.exitCode = 3);
  }
  for (const row of rows) say(`${row.action} ${row.name} ${row.version}`);
}

/** A computer with the free core under its old name and no old paid tool: nothing on it can break by taking the
 *  paid tools under their new names. One with an old paid tool is moved by a person, on a call. */
const mayBegin = (record) => coresIn(record).has(OLD_CORE) && !oldPaid(record).size;

/** `begin`: the free computer of somebody who has just bought. With "moving" written down, Moxley lists the new
 *  paid tools and this script installs them, beside the free core they still have. That core shows its own way
 *  out later, and settleNames() then writes "moved". */
async function begin(installedFrom) {
  const record = await readInstalled(installedFrom);
  const state = namesState(record);
  if (state !== "old") return say(stateLine(state));
  if (!mayBegin(record)) {
    say("This computer does not move by itself, so nothing was changed.");
    return void (process.exitCode = 3);
  }
  if (!installedIds(record).some(([id]) => id === `${NEW_CORE}@${CORE_SOURCE}`)) {
    say(`Moxley itself is not installed yet. Install it with: claude plugin install ${NEW_CORE}@${CORE_SOURCE}`);
    return void (process.exitCode = 3);
  }
  writeNames("moving");
  say("This computer now takes the paid tools under their new names.");
}

// names.json is kept on purpose: it says which plugin names this computer is on, which is true
// whatever account the computer is linked to, and a computer that has moved must never fall back.
function unlink(alsoSettings) {
  const had = !!device();
  for (const file of [DEVICE, OLD_DEVICE, PENDING]) removeIfThere(file);   // the old file holds the same key
  forgetCatalog();
  const removed = alsoSettings ? removeSettingsEntry() : [];
  say(had ? "This computer's Moxley key is deleted from this computer." : "This computer had no Moxley key.");
  if (removed.length) say(`Took ${removed.join(" and ")} out of ${SETTINGS}.`);
  if (had) say("To remove it from the account's list as well, use Remove on https://fieldapp.moxleyai.com/connect.");
}

// ── Moxley's own source and copies ───────────────────────────────────────────
// The paid tools depend on moxley@moxley-plugins. A computer whose Moxley came from the claude.ai
// account copy can lack the moxley-plugins source, and then every paid tool installs but fails to
// load (seen on a Windows computer, 2026-11-30). Both checks read JSON that Claude Code prints and the
// skill pipes in, so this script never runs `claude` itself and never changes anything.
export const CORE_SOURCE = "moxley-plugins";
export const OLD_SOURCE = "praxis-plugins";
export const CORE_SOURCE_ADD = "claude plugin marketplace add MoxleyAI/moxley-plugins";

/** From `claude plugin marketplace list --json`: is the moxley-plugins source known? */
export function coreSourceKnown(list) {
  if (!Array.isArray(list)) throw new Error("expected the JSON list from claude plugin marketplace list --json");
  return list.some((m) => m && m.name === CORE_SOURCE);
}

/** From `claude plugin list --json`: every installed copy of the core, under either name, by where it came from.
 *  Counts copies present, not the enabled flag, which does not reliably govern a synced copy. */
export function coreCopies(list) {
  if (!Array.isArray(list)) throw new Error("expected the JSON list from claude plugin list --json");
  return list
    .filter((p) => p && typeof p.id === "string" && [OLD_CORE, NEW_CORE].includes(p.id.split("@")[0]))
    .map((p) => ({ name: p.id.split("@")[0], from: p.id.slice(p.id.indexOf("@") + 1), version: p.version || "(no version)", enabled: p.enabled !== false }));
}

async function readStdinJson() {
  let raw = "";
  for await (const c of process.stdin) raw += c;
  try {
    return parse(raw);
  } catch {
    fail("Could not read the list Claude printed. Pipe the --json output of the claude command into this one.", 2);
  }
}

async function coreSource() {
  if (coreSourceKnown(await readStdinJson())) return say(`Moxley's own source (${CORE_SOURCE}) is in place.`);
  say(`Moxley's own source (${CORE_SOURCE}) is missing, so the paid tools cannot load on this computer yet.`);
  say(`Add it with: ${CORE_SOURCE_ADD}`);
  process.exitCode = 6;
}

/** The core this computer needs: the one that goes with the names it is on. Either name satisfies a tool of its
 *  own generation only, so a copy of the other one does not count. */
async function merlins() {
  const list = await readStdinJson();
  const copies = coreCopies(list);
  const line = (c) => `${c.name}@${c.from} ${c.version}${c.enabled ? "" : " (turned off)"}`;
  for (const core of [OLD_CORE, NEW_CORE]) {
    const mine = copies.filter((c) => c.name === core);
    if (mine.length === 1) say(`One copy of ${productOf(core)} is installed: ${line(mine[0])}.`);
    else if (mine.length) say(`${mine.length} copies of ${productOf(core)} are installed: ${mine.map(line).join(", ")}.`);
    if (mine.length > 1) process.exitCode = 7;
  }
  const [need, from] = namesState(list) === "old" ? [OLD_CORE, OLD_SOURCE] : [NEW_CORE, CORE_SOURCE];
  if (!copies.length) say(`No copy of ${productOf(need)} is installed.`);
  const here = new Set(list.map((p) => p?.id));
  const missing = [];
  if (!here.has(`${need}@${from}`)) missing.push(`${productOf(need)} from ${from} is not installed, and the paid tools need it. Install it with: claude plugin install ${need}@${from}`);
  // This plugin itself came from the old list, which gets no new version of it any more. Asked in the same go as the core.
  if (from === CORE_SOURCE && here.has(`moxley-connect@${OLD_SOURCE}`) && !here.has(`moxley-connect@${CORE_SOURCE}`)) missing.push(`Moxley connect from ${CORE_SOURCE} is not installed, and the old list gets no new versions of it. Install it with: claude plugin install moxley-connect@${CORE_SOURCE}`);
  if (missing.length) {
    missing.forEach((m) => say(m));
    return void (process.exitCode = 6);
  }
  // Only what is here: `claude plugin update` fails on a name that is not installed.
  for (const id of [...[OLD_CORE, "praxis-connect"].map((n) => `${n}@${OLD_SOURCE}`), ...[NEW_CORE, "moxley-connect"].map((n) => `${n}@${CORE_SOURCE}`)]) if (here.has(id)) say(`Update it with: claude plugin update ${id}`);
}

/** The early copies that may go. Prints commands only; the skill runs them. */
async function leftovers() {
  const ids = earlyCopies(await readStdinJson());
  if (!ids.length) return say("Nothing is left from an older list.");
  for (const id of ids) say(`Remove it with: claude plugin uninstall ${id} --keep-data`);
}

// ── claude-path ──────────────────────────────────────────────────────────────
// On a Windows PC the claude command was not on the PATH, so every `claude plugin ...` step
// failed. Find the command before the install steps run, and say how to fix the PATH. The skill
// carries Claude's own install commands; this script names no address beyond Moxley's.

/** Where is the claude command? Pure, so the tests can pass any computer's layout.
 *  Returns { state: "on-path" } | { state: "off-path", path, dir } | { state: "app-copy", path }
 *  | { state: "missing" }. "app-copy" is the copy the Claude desktop app keeps for itself on Windows
 *  (%LOCALAPPDATA%\Claude-Data\<id>\claude-code\<version>\<build>\claude.exe). A desktop-only PC
 *  has only that one (cloud PC, 2026-12-03). Its folder name changes with every app update, so it
 *  is used by full address for this chat and never added to the PATH. */
const listDir = (d) => { try { return readdirSync(d); } catch { return []; } };
const versionKey = (v) => v.split(".").map((n) => parseInt(n, 10) || 0);
const newer = (a, b) => { const x = versionKey(a), y = versionKey(b); for (let i = 0; i < Math.max(x.length, y.length); i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); } return false; };
export function findClaude({ win = WIN, home = HOME, pathEnv = process.env.PATH || "", exists = existsSync, list = listDir, localAppData = process.env.LOCALAPPDATA || join(home, "AppData", "Local") } = {}) {
  const sep = win ? ";" : ":";
  const names = win ? ["claude.exe", "claude.cmd", "claude"] : ["claude"];
  for (const dir of pathEnv.split(sep).filter(Boolean)) {
    for (const n of names) if (exists(join(dir, n))) return { state: "on-path" };
  }
  const slash = (p) => (win ? p.replace(/\\/g, "/") : p);
  const spots = win
    ? [[join(home, ".local", "bin"), "claude.exe"]]
    : [[join(home, ".local", "bin"), "claude"], [join(home, ".claude", "local"), "claude"]];
  for (const [dir, n] of spots) {
    if (exists(join(dir, n))) return { state: "off-path", path: slash(join(dir, n)), dir };
  }
  if (win) {
    let best = null;
    const data = join(localAppData, "Claude-Data");
    for (const id of list(data)) {
      const cc = join(data, id, "claude-code");
      for (const ver of list(cc)) {
        if (!/^\d+(\.\d+)*$/.test(ver)) continue;
        for (const build of list(join(cc, ver))) {
          const exe = join(cc, ver, build, "claude.exe");
          if (exists(exe) && (!best || newer(ver, best.ver))) best = { ver, exe };
        }
      }
    }
    if (best) return { state: "app-copy", path: slash(best.exe) };
  }
  return { state: "missing" };
}

function claudePath() {
  const found = findClaude();
  if (found.state === "on-path") return say("The claude command is ready: claude");
  if (found.state === "off-path") {
    say(`The claude command is installed but not on this computer's PATH. For now, use it by its full address: "${found.path}"`);
    if (WIN) {
      say("To fix the PATH for good, run this in PowerShell, then quit and reopen Claude:");
      say(`[Environment]::SetEnvironmentVariable('Path', [Environment]::GetEnvironmentVariable('Path','User') + ';${found.dir}', 'User')`);
    } else {
      say(`To fix the PATH for good, add this line to ~/.zshrc, then quit and reopen Claude: export PATH="${found.dir}:$PATH"`);
    }
    process.exitCode = 5;
    return;
  }
  if (found.state === "app-copy") {
    say(`The claude command is the copy inside the Claude app, not on this computer's PATH. For this chat, use it by its full address: "${found.path}"`);
    say("Nothing to fix: this copy moves with each Claude update, so it is not added to the PATH.");
    // Exit 0: the command works, so the step must not show as failed in the Claude app (cloud PC, 2026-12-03).
    return;
  }
  say("The claude command is not installed on this computer.");
  process.exitCode = 6;
}

// ── main ─────────────────────────────────────────────────────────────────────
const isMain = process.argv[1] && fileURLToPath(import.meta.url) === (await import("node:fs")).realpathSync(process.argv[1]);
if (isMain) {
  const [cmd, ...rest] = process.argv.slice(2);
  const flag = (f) => rest.includes(f);
  const nameAt = rest.indexOf("--name");
  try {
    if (cmd === "link") await (flag("--wait") ? linkWait() : linkStart(nameAt >= 0 ? rest[nameAt + 1] : undefined));
    else if (cmd === "settings") settings(flag("--write"));
    else if (cmd === "headers") headers();
    else if (cmd === "status") await status();
    else if (cmd === "catalog") {
      // A flag with nothing after it is a mistake, not "no flag": stop instead of guessing.
      for (const f of ["--rev", "--installed"]) if (flag(f) && rest[rest.indexOf(f) + 1] === undefined) fail(`${f} needs a value.`, 2);
      await catalog(flag("--rev") ? rest[rest.indexOf("--rev") + 1] : null, flag("--installed") ? rest[rest.indexOf("--installed") + 1] : undefined);
    } else if (cmd === "helper") helper(flag("--check"), flag("--check") ? rest[rest.indexOf("--check") + 1] : undefined);
    else if (cmd === "unlink") unlink(flag("--settings"));
    else if (cmd === "core-source") await coreSource();
    else if (cmd === "merlins") await merlins();
    else if (cmd === "leftovers") await leftovers();
    else if (cmd === "claude-path") claudePath();
    else if (cmd === "begin") {
      if (rest[rest.indexOf("--installed") + 1] === undefined) fail("--installed needs a value.", 2);
      await begin(flag("--installed") ? rest[rest.indexOf("--installed") + 1] : undefined);
    } else fail("Use one of: link, link --wait, settings, settings --write, headers, status, catalog --rev 2 [--installed <file>|-], begin [--installed <file>|-], helper, helper --check [<script>], core-source, merlins, leftovers, claude-path, unlink [--settings]", 2);
  } catch (e) {
    fail(`Something went wrong: ${e.message}`);
  }
}
