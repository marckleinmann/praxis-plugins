#!/usr/bin/env node
// praxis-connect.mjs: connects this computer to a Praxis account, so the paid
// Merlin for Construction plugins can install and check access.
//
//   node praxis-connect.mjs link              ask Praxis for a code; print the code and the address to open
//   node praxis-connect.mjs link --wait       wait (up to 9 minutes) for the code to be approved, then save the key
//   node praxis-connect.mjs settings          show the exact Claude Code settings entry this computer needs
//   node praxis-connect.mjs settings --write  add that entry to ~/.claude/settings.json (only after the person's yes)
//   node praxis-connect.mjs headers           print the catalog headers for Claude Code (exit 1 when not connected)
//   node praxis-connect.mjs status            say whether this computer is connected and the account is active,
//                                             and which plugin names it is on (old, moving to Moxley, moved)
//   node praxis-connect.mjs catalog           list the tools this account may install, one "name version" line each;
//                                             on a computer that is moving or has moved, one line and exit 3
//   node praxis-connect.mjs catalog --rev 2 [--installed <file> | --installed -]
//                                             one decision per tool: "install <name> <version>", "update <name> <version>"
//                                             or "skip <name>: <why>". Reads Claude's list of installed plugins from
//                                             this computer, from <file>, or from what is piped in with "-" (exit 2
//                                             when that list cannot be read; 3 with one sentence when there is nothing
//                                             to do; 10 when the free core has to be moved first)
//   claude plugin list --json | node praxis-connect.mjs begin --installed -
//                                             write down that a computer with the free core and no paid tool moves to
//                                             Moxley now, so its paid tools come under the new names (exit 3 when it
//                                             is not such a computer, or Moxley itself is not installed yet)
//   node praxis-connect.mjs moves             ask Praxis whether moves to Moxley are open: "open", or "not yet" (exit 4)
//   node praxis-connect.mjs helper            bring the copy in ~/.praxis up to date and say its revision (exit 8 when
//                                             it still differs from this script)
//   node praxis-connect.mjs helper --check [<script>]
//                                             only compare that copy with <script>, the connect plugin's own
//                                             scripts/praxis-connect.mjs, or with this script when none is named (exit 8
//                                             when they differ). Run from the copy itself, it needs <script> (exit 2)
//   node praxis-connect.mjs unlink            forget this computer's key; with --settings, also take the entry out
//   claude plugin marketplace list --json | node praxis-connect.mjs core-source
//                                             say whether Merlin's own source (praxis-plugins) is known (exit 6 when not)
//   claude plugin list --json | node praxis-connect.mjs merlins
//                                             list the installed copies of the core under both its names, and the
//                                             commands that update what is here (exit 6 when the one this computer
//                                             needs is missing from praxis-plugins, 7 when one is here twice)
//   node praxis-connect.mjs claude-path       say whether the claude command is on the PATH, and the fix (exit 5 or 6)
//
// The computer's key lives in ~/.praxis/device.json, readable only by this user (mode 0600).
// No command ever prints it, except `headers`, whose output goes straight to Claude Code.
// `catalog` sends the key to Praxis to read the list, and prints only names and versions.
// It also keeps those names in ~/.praxis/catalog.json with the time they were read, so the Merlin
// home can say "part of your account, not installed on this computer". That file never holds the key.
//
// The plugins are being renamed from merlin-... to moxley-.... ~/.praxis/names.json says where this
// computer stands: no file means the old names, "moving" means a move has begun, "moved" means no old
// paid plugin is left, and "old" means a move was taken back. Every request this script makes itself tells Praxis it knows the new names
// (X-Catalog-Names: moxley). `headers` adds that line for Claude Code only once a move has begun, so
// Claude's Plugins screen offers nothing new before a move and nothing old after one.
// A computer that starts on Moxley, with no old core and no old paid plugin, never moves: it is "moved"
// from its first list request on, and `catalog --rev 2` writes that down.
// The file belongs to one Claude configuration folder (CLAUDE_CONFIG_DIR), as the plugins do. It has nothing
// to do with the account: another account on this computer finds the same plugins.
// Commands that only read (headers, status, catalog, moves, helper --check) never touch the copy in
// ~/.praxis. link --wait, settings --write and helper bring it up to date, and never put an older
// script over a newer one.
// No dependencies beyond Node 18 or later.

import { chmodSync, copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { homedir, hostname, platform, userInfo } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const BASE = (process.env.PRAXIS_ACCESS_URL ||
  "https://kygwvipemaghfgeukqzn.supabase.co/functions/v1/construction-access").replace(/\/+$/, "");
const CATALOG = "praxis-construction";
const WIN = platform() === "win32";
const HOME = homedir();
const DIR = join(HOME, ".praxis");
const DEVICE = join(DIR, "device.json");
const PENDING = join(DIR, "link-pending.json");
const CATALOG_FILE = join(DIR, "catalog.json");
const SELF_COPY = join(DIR, "praxis-connect.mjs");
const CLAUDE_DIR = process.env.CLAUDE_CONFIG_DIR || join(HOME, ".claude");
const NAMES_FILE = join(DIR, CLAUDE_DIR === join(HOME, ".claude") ? "names.json" : `names-${createHash("sha256").update(CLAUDE_DIR).digest("hex").slice(0, 12)}.json`);
const INSTALLED = join(CLAUDE_DIR, "plugins", "installed_plugins.json");
const SETTINGS = join(CLAUDE_DIR, "settings.json");
const SETTINGS_BACKUP = `${SETTINGS}.bak-praxis-connect`;
const WAIT_LIMIT_MS = Number(process.env.PRAXIS_WAIT_LIMIT_MS || 9 * 60_000);
const CHECK_LIMIT_MS = 5_000;

// The revision of this script as the copy in ~/.praxis. Raise it by one in every release that changes
// this file: installSelf() reads this line out of the copy already there and never puts a lower
// number over a higher one. Keep the line in this exact shape, at the start of a line.
// The two connect plugins carry this script in two wordings, so in two numbers: the old name has the odd ones,
// the new name the next even one, written by the rename script. Raise it by two.
// This is not the "--rev 2" of `catalog`, which says which instructions are asking.
export const HELPER_REV = 1;

// What this script tells Praxis about the plugin names it knows (hand-over HO12).
const NAMES_HEADER = "X-Catalog-Names";
const NAMES_BOTH = "moxley";       // list the old names and the new ones
const NAMES_NEW = "moxley-only";   // list the new names only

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

function readJson(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

function removeIfThere(path) {
  if (existsSync(path)) unlinkSync(path);  // safe: on this computer only, outside the business folder: no sync program holds it
}

const device = () => {
  const d = readJson(DEVICE);
  return d && typeof d.secret === "string" && d.secret.length >= 40 ? d : null;
};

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
// The core this connect plugin goes with. Each of the two connect plugins has its own name here.
const MY_CORE = "merlin@praxis-plugins".split("@")[0];
const productOf = (core) => core[0].toUpperCase() + core.slice(1);
const NEW_OF = new Map(TWINS);
const OLD_OF = new Map(TWINS.map(([old, fresh]) => [fresh, old]));
export const twinOf = (name) => NEW_OF.get(name) || OLD_OF.get(name) || null;
/** A new name is any moxley-... name, in the table or not: a later plugin may have no old twin. */
const isNewName = (name) => /^moxley(-|$)/.test(name);
// Old names that have no new twin. Praxis lists none of them to a computer that has moved
// (HO12, rule 2), so this script does not act on one there either. Not part of the twin table:
// a leftover copy does not hold a computer in "moving".
const OLD_ONLY = new Set(["takeoff"]);

/** The paid plugins installed on this computer, as a Map of name to version. Pure: it takes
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

/** Work the state out from what is installed, for a computer with no names.json. Any new paid
 *  plugin means a move has at least begun; it is finished when no old paid plugin is left beside it.
 *  With no new paid plugin yet, a computer that has the new core and neither the old core nor an
 *  old paid plugin started on Moxley: it has nothing to move, so it is "moved". Beside either of
 *  those the new core alone begins nothing: "old". A core counts from any source. With no core at
 *  all nothing says which names this computer is on, so each connect plugin answers for its own. */
export function stateFromInstalled(record, own = MY_CORE) {
  const have = installedNames(record);
  const oldPaid = TWINS.some(([old]) => have.has(old));
  if ([...have.keys()].some(isNewName)) return oldPaid ? "moving" : "moved";
  const cores = coresIn(record);
  if (!cores.size && !oldPaid) return own === NEW_CORE ? "moved" : "old";
  return cores.has(NEW_CORE) && !cores.has(OLD_CORE) && !oldPaid ? "moved" : "old";
}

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
 *  Praxis would then list no old name to install. The next move writes over it. */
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
 *  not ask whether moves are open, because installing on a new computer is not a move. A state another
 *  version wrote and this one does not know is left alone. Not being able to write it changes nothing:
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
// On the old names nothing is said: until the new plugins are out, no customer has heard of a new name.
const STATE = {
  moving: "This computer is moving to Moxley and is not finished yet.",
  moved: "This computer is on Moxley.",
};
const NEXT_WORDS = {
  moving: "To go on, open a new chat and say: update my Praxis tools",
  moved: "To update its tools, open a new chat and say: update my Praxis tools",
};
export const stateLine = (state) => `${STATE[state]} ${NEXT_WORDS[state]}`;

// ── network ──────────────────────────────────────────────────────────────────
// Every request this script makes itself says it knows the new names, so Praxis lists both sets
// and this script decides what to show and install. A server that does not know the header ignores it.
async function call(route, { method = "GET", body, secret, limitMs = 15_000 } = {}) {
  const headers = { accept: "application/json", [NAMES_HEADER]: NAMES_BOTH };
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
  if (device()) {
    say("This computer is already connected to a Praxis account.");
    say("To connect it to a different account, first run: unlink");
    return;
  }
  let r;
  try {
    r = await call("link-start", { method: "POST", body: { computer_name: name || computerName() } });
  } catch (e) {
    fail(offline(e) ? "Could not reach Praxis. Check the internet connection and try again." : `Could not start: ${e.message}`);
  }
  if (r.status !== 200 || !r.data.code || !r.data.poll_secret) {
    fail(r.data.message || `Praxis did not give a code (status ${r.status}). Try again in a minute.`);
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
    if (device()) return say("This computer is already connected to a Praxis account.");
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
      if (!offline(e) || ++misses > 5) fail("Lost the connection to Praxis while waiting. Start again with: link");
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
      say(`Connected. This computer is now linked to the Praxis account ${r.data.account_code}.`);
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

/** Keep a copy of this script at ~/.praxis/praxis-connect.mjs: the settings entry calls it there, and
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

const HELPER_FAILED = "A small file Claude needs for the paid tools, ~/.praxis/praxis-connect.mjs, could not be written just now. Another program may hold it. Quit Claude fully, open it again, and say the same words once more.";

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
    fail("That is the helper copy itself, so there is nothing to compare it with. Name the connect plugin's own script: helper --check <plugin folder>/scripts/praxis-connect.mjs", 2);
  }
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
    ? `node "${home.replace(/\\/g, "/")}/.praxis/praxis-connect.mjs" headers`
    : 'node "$HOME/.praxis/praxis-connect.mjs" headers';
  return {
    source: { source: "url", url: `${BASE}/marketplace.json`, headersHelper: helper },
    autoUpdate: true,
  };
}

function readSettings() {
  if (!existsSync(SETTINGS)) return {};
  const raw = readFileSync(SETTINGS, "utf8");
  if (!raw.trim()) return {};
  try {
    const s = JSON.parse(raw);
    if (s && typeof s === "object" && !Array.isArray(s)) return s;
  } catch { /* fall through */ }
  fail(`${SETTINGS} is not valid JSON, so nothing was changed. Fix that file first.`, 2);
}

function settings(write) {
  const entry = settingsEntry();
  const current = readSettings().extraKnownMarketplaces?.[CATALOG];
  const same = JSON.stringify(current) === JSON.stringify(entry);
  if (!write) {
    say(`File: ${SETTINGS}`);
    say(same ? "Already there, nothing to change:" : current ? "Will replace the existing praxis-construction entry with:" : "Will add, under extraKnownMarketplaces:");
    say(JSON.stringify({ [CATALOG]: entry }, null, 2));
    return;
  }
  if (!device()) fail("Connect this computer first (link), then add the settings entry.");
  // First, because the entry points at this copy: with no copy Claude could read no list at all.
  if (installSelf() === "failed") fail(`${HELPER_FAILED} The settings were not changed.`, 9);
  if (same) return say(`${SETTINGS} already has the praxis-construction entry. Nothing changed.`);
  const s = readSettings();
  mkdirSync(dirname(SETTINGS), { recursive: true });
  if (existsSync(SETTINGS)) copyFileSync(SETTINGS, SETTINGS_BACKUP);
  s.extraKnownMarketplaces = { ...(s.extraKnownMarketplaces || {}), [CATALOG]: entry };
  const tmp = `${SETTINGS}.tmp-${process.pid}`;
  writeFileSync(tmp, JSON.stringify(s, null, 2) + "\n");
  renameSync(tmp, SETTINGS);  // safe: on this computer only, outside the business folder: no sync program holds it
  say(`Added the praxis-construction entry to ${SETTINGS}.`);
  if (existsSync(SETTINGS_BACKUP)) say(`The previous file is kept at ${SETTINGS_BACKUP}.`);
  say("Claude reads this setting when it starts.");
}

function removeSettingsEntry() {
  const s = readSettings();
  if (!s.extraKnownMarketplaces?.[CATALOG]) return false;
  copyFileSync(SETTINGS, SETTINGS_BACKUP);
  delete s.extraKnownMarketplaces[CATALOG];
  if (!Object.keys(s.extraKnownMarketplaces).length) delete s.extraKnownMarketplaces;
  writeFileSync(SETTINGS, JSON.stringify(s, null, 2) + "\n");
  return true;
}

// ── headers, status, unlink ──────────────────────────────────────────────────
/** What Claude Code sends with its own requests for the paid catalog. On a computer still on the old
 *  names this prints exactly what it always printed. Once a move has begun it adds the names header,
 *  so Claude is listed the new names too; once the move is done, the new names only.
 *  No network call, and no fault in reading the state may stop it: any fault ends in the old bytes. */
function headers() {
  const d = device();
  if (!d) process.exit(1);
  const out = { Authorization: `Bearer ${d.secret}` };
  try {
    const state = namesState();
    if (state === "moving") out[NAMES_HEADER] = NAMES_BOTH;
    else if (state === "moved") out[NAMES_HEADER] = NAMES_NEW;
  } catch { /* the state could not be read: print what was always printed */ }
  process.stdout.write(JSON.stringify(out));
}

async function status() {
  const d = device();
  const inSettings = !!readSettings().extraKnownMarketplaces?.[CATALOG];
  if (!d) {
    say("This computer is not connected to a Praxis account. Say: connect this computer.");
    if (readJson(PENDING)) say("A code is waiting for approval. Run link --wait after approving it.");
    if (STATE[namesState()]) say(STATE[namesState()]);  // the words that work next are the ones above: connect first
    return void (process.exitCode = 3);
  }
  say(`Connected to the Praxis account ${d.account_code} since ${String(d.linked_at).slice(0, 10)}.`);
  say(inSettings ? "Claude Code settings: the Praxis catalog entry is in place." : "Claude Code settings: the Praxis catalog entry is missing. Run settings to see it.");
  if (STATE[namesState()]) say(stateLine(namesState()));
  try {
    const r = await call("pass", { secret: d.secret, limitMs: CHECK_LIMIT_MS });
    if (r.status === 200 && r.data.expires_at) {
      say(`Account active. This computer's pass is good until ${r.data.expires_at.slice(0, 10)}.`);
    } else {
      say(r.data.message || `Praxis answered ${r.status}.`);
      process.exitCode = 3;
    }
  } catch (e) {
    say(offline(e) ? "Could not reach Praxis just now, so the account was not checked." : `Check failed: ${e.message}`);
    process.exitCode = 5;
  }
}

/** Keep the names of the tools this account may install in ~/.praxis/catalog.json, with the time
 *  they were read. The Merlin home reads that file, and never the network, to tell "part of your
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
        // Only `catalog --rev 2` passes a twin. Without one the entry is exactly what it always was.
        ...(typeof p.twin === "string" && p.twin ? { twin: p.twin.slice(0, 100) } : {}),
      })),
    }, null, 2) + "\n");
  } catch { /* the list is still printed */ }
}

/** Praxis said this account may not read the list. The saved names are no longer true, so drop them. */
function forgetCatalog() {
  try {
    removeIfThere(CATALOG_FILE);
  } catch { /* nothing to drop, or the file cannot be removed: the answer on screen stands */ }
}

const versionOf = (p) => (typeof p.version === "string" && p.version ? p.version : "(no version listed)");

/** What to do with each name Praxis listed, for `catalog --rev 2`. Pure: `plugins` is the list,
 *  `have` the Map from installedNames(), `state` is "old", "moving" or "moved".
 *  Two rules hold in every case: never a new name beside its installed old twin unless a move is in
 *  progress, and never an old name when the computer has moved, or is moving and its new twin is installed.
 *  - A new name is acted on only once a move has begun. Before that it is skipped: the new paid
 *    plugins need the new core, and the state says whether that core is installed and checked.
 *  - An old name is updated while it is still installed and its twin is not. It is never installed
 *    fresh during a move, so one run never asks for both twins to be installed.
 *  - An old name with no new twin (takeoff) follows the rules for old names.
 *  - Any other name with no twin, such as a tool that was not renamed, is installed or updated as always.
 *  An installed tool always says "update", current or not: updating a current tool changes nothing.
 *  Each row: { name, version, action: "install" | "update" | "skip", why, twin }, where twin is the
 *  other name only when Praxis listed it too. */
export function catalogDecisions(plugins, have, state) {
  const listed = new Set(plugins.map((p) => p.name));
  return plugins.map((p) => {
    const twin = twinOf(p.name);
    const here = have.has(p.name);
    const twinHere = !!twin && have.has(twin);
    let why = null;
    if (isNewName(p.name)) {
      if (state === "old") why = twinHere ? "twin installed" : "not moved";
    } else if (twin || OLD_ONLY.has(p.name)) {
      if (state === "moved") why = "moved";
      else if (twinHere && state !== "old") why = "twin installed";   // "old" beside a new twin: a move was taken back
      else if (state === "moving" && !here) why = "moving";
    }
    return {
      name: p.name,
      version: versionOf(p),
      action: why ? "skip" : here ? "update" : "install",
      why,
      twin: twin && listed.has(twin) ? twin : null,
    };
  });
}

/** The entries `catalog --rev 2` keeps in catalog.json: the names this computer should have, never
 *  a skipped one, and never both names of a pair. In the one case where both are acted on (a move
 *  under way, the old one still installed, the new one about to be), the installed one stands for
 *  the pair. The other name rides along as `twin`, so the home can tell the two are one tool. */
function catalogEntries(rows, plugins) {
  const byName = new Map(plugins.map((p) => [p.name, p]));
  const kept = new Map(rows.filter((r) => r.action !== "skip").map((r) => [r.name, r]));
  return [...kept.values()]
    .filter((r) => {
      const other = r.twin && kept.get(r.twin);
      if (!other) return true;
      if (r.action !== other.action) return r.action === "update";
      return !isNewName(r.name);
    })
    .map((r) => ({ name: r.name, version: byName.get(r.name).version, twin: r.twin }));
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
      record = JSON.parse(raw);
    } else {
      record = JSON.parse(readFileSync(from || INSTALLED, "utf8"));
    }
    installedNames(record);
  } catch {
    fail(`Could not read Claude's list of installed plugins from ${what}, so nothing was decided. Pipe it in: claude plugin list --json | node praxis-connect.mjs catalog --rev 2 --installed -`, 2);
  }
  return record;
}

/** List what this account may install: one `name version` line per tool, read from the same
 *  catalog Claude Code reads. Prints names and versions only, never the key or any header.
 *  A clear answer from Praxis (a list, an empty list, a refusal) updates ~/.praxis/catalog.json.
 *  No answer (offline, a server fault) leaves that file as it was.
 *
 *  Plain `catalog` is what the instructions from before the rename call. On a computer still on
 *  the old names it prints and saves the old names only, exactly as before; this script's own
 *  request is listed the new names too, so they are taken out here. On a computer that is moving
 *  or has moved it prints where the computer stands and the words that work next, asks Praxis nothing
 *  and writes nothing, so those instructions install nothing.
 *  `catalog --rev 2` is for instructions that know about the move: one decision per name. */
async function catalog(rev, installedFrom) {
  if (rev !== null && rev !== "2") {
    fail("This copy of the connect script knows catalog --rev 2 only. Update the Praxis connect plugin, then try again.", 2);
  }
  const plainState = rev ? "old" : namesState();
  if (plainState !== "old") {
    say(stateLine(plainState));
    return void (process.exitCode = 3);
  }
  const d = device();
  if (!d) {
    say("This computer is not connected to a Praxis account, so there is no list to read.");
    return void (process.exitCode = 3);
  }
  // Read before Praxis is asked: with no install record there is nothing to decide by.
  const record = rev ? await readInstalled(installedFrom) : undefined;
  if (rev) {
    settleNames(record);
    const left = TWINS.map(([old]) => old).filter((old) => installedNames(record).has(old));
    if (left.length && namesState(record) === "moved") {
      say(`This computer is on Moxley, and ${left.length === 1 ? "one tool is" : "some tools are"} still here under the old name: ${left.join(", ")}. Remove ${left.length === 1 ? "it" : "them"} in Claude's Plugins screen, then say the same words again.`);
      return void (process.exitCode = 3);
    }
  }
  let r;
  try {
    r = await call("marketplace.json", { secret: d.secret, limitMs: CHECK_LIMIT_MS * 2 });
  } catch (e) {
    say(offline(e) ? "Could not reach Praxis just now, so the list was not read." : `Could not read the list: ${e.message}`);
    return void (process.exitCode = 5);
  }
  if (r.status !== 200) {
    if (r.status === 401 || r.status === 403) forgetCatalog();
    say(r.data.message || `Praxis answered ${r.status}, so the list was not read.`);
    return void (process.exitCode = 3);
  }
  const listed = Array.isArray(r.data.plugins)
    ? r.data.plugins.filter((p) => p && typeof p.name === "string" && p.name.trim())
    : [];
  if (rev) {
    const state = namesState(record);
    if (state === "old" && mayBegin(record) && listed.some((p) => OLD_OF.has(p.name))) {
      say(`${productOf(OLD_CORE)} is now called ${productOf(NEW_CORE)}, and the paid tools come under the new name. This computer has the free plugin only, so that one is moved first. Projects and files stay as they are.`);
      return void (process.exitCode = 10);
    }
    const rows = catalogDecisions(listed, installedNames(record), state);
    saveCatalog(catalogEntries(rows, listed));
    if (!listed.length) {
      say("Nothing is set up for this account yet.");
      return void (process.exitCode = 3);
    }
    if (rows.every((row) => row.action === "skip")) {
      say("None of the tools on this account fits the names this computer is on, so nothing was installed. Email support@praxisatwork.com and Praxis will sort it out.");
      return void (process.exitCode = 3);
    }
    for (const row of rows) say(row.action === "skip" ? `skip ${row.name}: ${row.why}` : `${row.action} ${row.name} ${row.version}`);
    return;
  }
  // Old instructions on a computer on the old names: the old names only, on screen and in the file.
  const plugins = listed.filter((p) => !isNewName(p.name)).map((p) => ({ name: p.name, version: p.version }));
  saveCatalog(plugins);
  if (!plugins.length) {
    say("Nothing is set up for this account yet.");
    return void (process.exitCode = 3);
  }
  for (const p of plugins) say(`${p.name} ${versionOf(p)}`);
}

/** A computer with the free core under its old name and no old paid tool: nothing on it can break by taking the
 *  paid tools under their new names. One with an old paid tool is moved by a person, on a call. */
const mayBegin = (record) => coresIn(record).has(OLD_CORE) && !TWINS.some(([old]) => installedNames(record).has(old));

/** `begin`: the free computer of somebody who has just bought. With "moving" written down, Praxis lists the new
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

/** Ask Praxis whether moves to Moxley are open. This needs no key and tells nothing about any
 *  account. Only a clear yes counts: any other answer, a fault, no answer in time or no connection
 *  all mean "not yet". Nothing else depends on this command yet. */
async function moves() {
  let open = false;
  try {
    const r = await call("moves", { limitMs: CHECK_LIMIT_MS });
    open = r.status === 200 && r.data?.moves_open === true;
  } catch { /* no answer: not yet */ }
  if (open) return say("open");
  say("not yet");
  process.exitCode = 4;
}

// names.json is kept on purpose: it says which plugin names this computer is on, which is true
// whatever account the computer is linked to, and a computer that has moved must never fall back.
function unlink(alsoSettings) {
  const had = !!device();
  removeIfThere(DEVICE);
  removeIfThere(PENDING);
  forgetCatalog();
  const removed = alsoSettings ? removeSettingsEntry() : false;
  say(had ? "This computer's Praxis key is deleted from this computer." : "This computer had no Praxis key.");
  if (removed) say(`Took the praxis-construction entry out of ${SETTINGS}.`);
  if (had) say("To remove it from the account's list as well, use Remove on https://app.praxisatwork.com/connect.");
}

// ── Merlin's own source and copies ───────────────────────────────────────────
// The paid tools depend on merlin@praxis-plugins. A computer whose Merlin came from the claude.ai
// account copy can lack the praxis-plugins source, and then every paid tool installs but fails to
// load (seen on a Windows computer, 2026-11-30). Both checks read JSON that Claude Code prints and the
// skill pipes in, so this script never runs `claude` itself and never changes anything.
export const CORE_SOURCE = "praxis-plugins";
export const CORE_SOURCE_ADD = "claude plugin marketplace add marckleinmann/praxis-plugins";

/** From `claude plugin marketplace list --json`: is the praxis-plugins source known? */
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
    return JSON.parse(raw);
  } catch {
    fail("Could not read the list Claude printed. Pipe the --json output of the claude command into this one.", 2);
  }
}

async function coreSource() {
  if (coreSourceKnown(await readStdinJson())) return say(`Merlin's own source (${CORE_SOURCE}) is in place.`);
  say(`Merlin's own source (${CORE_SOURCE}) is missing, so the paid tools cannot load on this computer yet.`);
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
  const need = namesState(list) === "old" ? OLD_CORE : NEW_CORE;
  if (!copies.length) say(`No copy of ${productOf(need)} is installed.`);
  if (!copies.some((c) => c.name === need && c.from === CORE_SOURCE)) {
    say(`${productOf(need)} from ${CORE_SOURCE} is not installed, and the paid tools need it. Install it with: claude plugin install ${need}@${CORE_SOURCE}`);
    return void (process.exitCode = 6);
  }
  // Only what is here: `claude plugin update` fails on a name that is not installed.
  const here = new Set(list.map((p) => p?.id));
  for (const id of [OLD_CORE, NEW_CORE, "praxis-connect", "moxley-connect"].map((n) => `${n}@${CORE_SOURCE}`)) if (here.has(id)) say(`Update it with: claude plugin update ${id}`);
}

// ── claude-path ──────────────────────────────────────────────────────────────
// On a Windows PC the claude command was not on the PATH, so every `claude plugin ...` step
// failed. Find the command before the install steps run, and say how to fix the PATH. The skill
// carries Claude's own install commands; this script names no address beyond Praxis's.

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
    } else if (cmd === "moves") await moves();
    else if (cmd === "helper") helper(flag("--check"), flag("--check") ? rest[rest.indexOf("--check") + 1] : undefined);
    else if (cmd === "unlink") unlink(flag("--settings"));
    else if (cmd === "core-source") await coreSource();
    else if (cmd === "merlins") await merlins();
    else if (cmd === "claude-path") claudePath();
    else if (cmd === "begin") {
      if (rest[rest.indexOf("--installed") + 1] === undefined) fail("--installed needs a value.", 2);
      await begin(flag("--installed") ? rest[rest.indexOf("--installed") + 1] : undefined);
    } else fail("Use one of: link, link --wait, settings, settings --write, headers, status, catalog, catalog --rev 2 [--installed <file>|-], begin [--installed <file>|-], moves, helper, helper --check [<script>], core-source, merlins, claude-path, unlink [--settings]", 2);
  } catch (e) {
    fail(`Something went wrong: ${e.message}`);
  }
}
