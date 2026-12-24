#!/usr/bin/env node
// move.mjs: what the person who moves a paid computer by hand runs on the call. No skill names it.
//
//   claude plugin list --json | node move.mjs check --installed -
//                                    before anything changes: what is here, and what stops the move
//   ... | node move.mjs check --step installed --installed -
//                                    after the new plugins are installed: is every twin here, and which switch differs
//   ... | node move.mjs check --step remove <plugin> --installed -
//                                    before one old plugin goes: may it go now, and with which command
//   ... | node move.mjs check --step remove <plugin> --without-twin --installed -
//                                    the same for an account that has ended: the paid plugins go and none replaces them
//   ... | node move.mjs check --step done --installed -
//                                    after the last one: is anything old left
//   ... | node move.mjs save --installed -
//                                    copy the settings files and the list of old plugins to a dated folder
//   ... | node move.mjs state moving --installed -     (or: state moved)
//                                    write where this computer stands; refused while the matching check has a stop
//   node move.mjs back <folder>      put the settings back from that folder, write "old", print the steps that remain
//
// Exit codes: 0 nothing stops it, 7 at least one STOP line, 2 it could not read what it needs or was asked wrongly.
// `check` changes nothing. It never runs `claude`, never removes a plugin and never prints a key. It prints the
// commands a person runs, one per line, after "RUN". A command that belongs to one project has an "IN" line under it
// with the folder to run it in. A removal is printed only when nothing stops it.
//
// The other lines: STOP (do not go on), LOOK (a person has to look, no file can say), and plain facts.

import { copyFileSync, chmodSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, renameSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { homedir, platform } from "node:os";
import { basename, delimiter, join } from "node:path";
import { fileURLToPath } from "node:url";
import { CORE_SOURCE, NEW_CORE, OLD_CORE, OLD_SOURCE, TWINS, helperRev, namesState, writeNames, writeOldAgain } from "./moxley-connect.mjs";

const WIN = platform() === "win32";
const PAID = "moxley-tools";
const OLD_PAID = "praxis-construction";
const OLD_LISTS = [OLD_PAID, OLD_SOURCE];         // where the old plugins come from; a moved computer has neither
const OLD_CONNECT = "praxis-connect";
const NEW_CONNECT = `${NEW_CORE}-connect`;
const LEFTOVER = "takeoff";                       // an old paid plugin with no twin: its work is in the construction plugin
const [CONSTRUCTION, BUILDER, CONTRACTOR, , TRAINING] = TWINS.map(([old]) => old);
const TWIN = new Map([...TWINS, [OLD_CONNECT, NEW_CONNECT], [OLD_CORE, NEW_CORE]]);
const OLD_NAMES = new Set([...TWIN.keys(), LEFTOVER]);
const JOB_LABEL = `com.praxis.${TRAINING}.texts`;
/** The one order the old plugins go in: what leans on another goes before it. */
export const ORDER = [BUILDER, CONTRACTOR, ...TWINS.map(([old]) => old).filter((n) => ![BUILDER, CONTRACTOR, CONSTRUCTION].includes(n)), LEFTOVER, CONSTRUCTION, OLD_CONNECT, OLD_CORE];

/** An empty file says nothing, as in the connect script. Notepad and PowerShell may put a mark first. */
const parse = (text) => (text.replace(/^\uFEFF/, "").trim() ? JSON.parse(text.replace(/^\uFEFF/, "")) : {});
const readJson = (path) => {
  try {
    return parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
};
const readText = (path) => {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return null;
  }
};
/** The paid tools and the free ones each have their own list. */
const newList = (name) => ([NEW_CORE, NEW_CONNECT].includes(name) ? CORE_SOURCE : PAID);
const isObject = (v) => !!v && typeof v === "object" && !Array.isArray(v);
const nameOf = (id) => id.split("@")[0];
const sourceOf = (id) => id.slice(nameOf(id).length + 1);

/** A plugin folder's own manifest: its version and the names it requires. `ok` is false when it cannot be read,
 *  and then nothing is known about what it needs. A manifest with no requirement is fine. */
export function manifestOf(dir) {
  const m = dir ? readJson(join(dir, ".claude-plugin", "plugin.json")) : null;
  if (!isObject(m) || typeof m.name !== "string") return { ok: false, needs: [] };
  if (m.dependencies !== undefined && m.dependencies !== null && !Array.isArray(m.dependencies)) return { ok: false, needs: [] };
  const needs = [];
  for (const d of m.dependencies || []) {
    const name = typeof d === "string" ? d : isObject(d) ? d.name : null;
    if (typeof name !== "string" || !name) return { ok: false, needs: [] };
    needs.push(nameOf(name));
  }
  return { ok: true, name: m.name, version: typeof m.version === "string" ? m.version : null, needs };
}

/** Everything the checks decide by, read once. Reads only. `listed` is what `claude plugin list --json` printed. */
export function gather(listed, { home = homedir(), env = process.env, processes = runningProcesses } = {}) {
  const claude = join(home, ".claude");
  const problems = [];
  if (env.CLAUDE_CONFIG_DIR && env.CLAUDE_CONFIG_DIR !== claude) problems.push(`Claude keeps its files in ${env.CLAUDE_CONFIG_DIR} here, and this tool reads ${claude} only.`);
  const copies = [];
  const add = (c) => {
    const at = copies.find((x) => x.id === c.id && x.scope === c.scope && (x.project || "") === (c.project || "") && (x.path || "") === (c.path || ""));
    if (at) Object.assign(at, { enabled: c.enabled ?? at.enabled, kind: at.kind || c.kind, errors: c.errors || at.errors });
    else copies.push(c);
  };

  // 1. Claude's own record: every copy at every level, switched on or off.
  const recordPath = join(claude, "plugins", "installed_plugins.json");
  const record = readJson(recordPath);
  if (!isObject(record?.plugins)) problems.push(`Claude's record of installed plugins could not be read: ${recordPath}`);
  else {
    for (const [id, list] of Object.entries(record.plugins)) {
      for (const c of Array.isArray(list) ? list : [list]) {
        if (isObject(c)) add({ id, scope: c.scope || "user", project: c.projectPath || null, path: c.installPath || null, version: c.version || null, enabled: null });
      }
    }
  }
  // 2. What Claude itself lists: also the copies the record does not hold. Its own built-in parts are left out:
  //    they have no folder and need nothing.
  if (!Array.isArray(listed)) problems.push("The list from `claude plugin list --json` was not piped in or is not a list.");
  else {
    for (const c of listed) {
      if (isObject(c) && typeof c.id === "string" && !c.id.endsWith("@builtin")) add({ id: c.id, scope: c.scope || "user", project: c.projectPath || null, path: c.installPath || null, version: c.version || null, enabled: typeof c.enabled === "boolean" ? c.enabled : null, errors: Array.isArray(c.errors) && c.errors.length ? c.errors.map(String) : null });
    }
  }
  // 3. Projects, and the switches written in each settings file.
  const known = Object.keys(isObject(readJson(join(home, ".claude.json"))?.projects) ? readJson(join(home, ".claude.json")).projects : {});
  const projects = [...new Set([...known, ...copies.map((c) => c.project).filter(Boolean)])].filter((p) => p !== home && existsSync(p));
  const switches = [];
  const watched = new Set(String(env.CLAUDE_CODE_PLUGIN_DIRS || "").split(delimiter).filter(Boolean));
  const files = [["user", null, join(claude, "settings.json")], ...projects.flatMap((p) => [["project", p, join(p, ".claude", "settings.json")], ["local", p, join(p, ".claude", "settings.local.json")]])];
  for (const [scope, project, file] of files) {
    if (!existsSync(file)) continue;
    const s = readJson(file);
    if (!isObject(s)) {
      problems.push(`A settings file could not be read: ${file}`);
      continue;
    }
    if (isObject(s.enabledPlugins)) for (const [id, on] of Object.entries(s.enabledPlugins)) switches.push({ scope, project, file, id, on: on !== false });
    for (const d of String(isObject(s.env) ? s.env.CLAUDE_CODE_PLUGIN_DIRS || "" : "").split(delimiter).filter(Boolean)) watched.add(d);
  }
  // 4. Folders Claude loads plugins from without installing them.
  const folder = (dir, kind) => {
    const m = manifestOf(dir);
    const seen = copies.find((c) => c.path === dir);    // Claude lists a watched folder too, as "<name>@inline"
    if (seen) seen.kind = kind;
    else if (m.ok || existsSync(join(dir, ".claude-plugin"))) add({ id: `${m.name || basename(dir)}@${kind}`, scope: kind, project: null, path: dir, version: m.version ?? null, enabled: true, kind });
  };
  for (const d of watched) folder(d, "folder");
  for (const base of [claude, ...projects.map((p) => join(p, ".claude"))]) {
    for (const d of list(join(base, "skills"))) if (existsSync(join(base, "skills", d, ".claude-plugin"))) folder(join(base, "skills", d), "skills-folder");
  }
  for (const c of copies) {
    c.name = nameOf(c.id);
    const m = manifestOf(c.path);
    // A plugin of another maker may have no file of its own: its catalog entry says the rest. That is something to
    // look at. One of ours always has the file, so without it the copy is broken.
    c.noFile = !m.ok && !/^(praxis|moxley)-/.test(sourceOf(c.id)) && !isFolder(c) && !existsSync(join(c.path || "", ".claude-plugin", "plugin.json"));
    c.readable = m.ok;
    c.needs = m.needs;
    c.goneProject = !!c.project && !existsSync(c.project);
    if (m.ok && m.version) c.version = m.version;
    if (c.enabled === null) c.enabled = switches.find((s) => s.scope === "user" && s.id === c.id)?.on ?? null;
  }
  // 5. Account copies: a folder here does not mean the copy loads, so these are only ever something to look at.
  const synced = [];
  for (const d of list(join(claude, "plugins", "synced"))) {
    if (d.startsWith(".")) continue;
    const m = readJson(join(claude, "plugins", "synced", d, "manifest.json"));
    for (const p of Array.isArray(m?.plugins) ? m.plugins : []) if (typeof p?.name === "string") synced.push(p.name);
  }
  // 6. The connect files.
  const helper = readText(join(home, ".moxley", "moxley-connect.mjs"));
  const newConnect = copies.find((c) => c.name === NEW_CONNECT && c.readable && sourceOf(c.id) === newList(NEW_CONNECT));
  const theirs = newConnect ? readText(join(newConnect.path, "scripts", "moxley-connect.mjs")) : null;
  // 7. The texting job of the training plugin, on a Mac.
  const plist = join(env.TRAINING_LAUNCH_AGENTS || join(home, "Library", "LaunchAgents"), `${JOB_LABEL}.plist`);
  const training = env.TRAINING_STATE_DIR || join(home, `.${OLD_CORE}`, "training");
  const jobScript = readText(join(training, "texts-job.sh"));
  const lastLine = (readText(join(training, "texts.log")) || "").trim().split("\n").at(-1) || "";
  const job = existsSync(plist) ? { on: true, names: jobScript === null ? null : [TWIN.get(TRAINING), TRAINING].find((n) => jobScript.includes(`${n}@`)) || null, last: lastLine } : { on: false };
  // 8. What is running now out of one of these plugins' own folders: the page servers, and anything else they started.
  //    Read from the list of processes, because not every server writes its number down where this could find it.
  const names = [...OLD_NAMES, ...TWIN.values()];
  const flat = (p) => (WIN ? p.toLowerCase() : p).replaceAll("\\", "/");
  const cache = `${flat(join(claude, "plugins", "cache"))}/`;
  const servers = [];
  const running = processes();
  for (const { pid, command: said } of running || []) {
    const command = flat(said);
    if (command.includes("move.mjs")) continue;    // this check, and the shell that runs it
    const at = command.indexOf(cache);
    const inCache = at < 0 ? null : command.slice(at + cache.length).split("/")[1];
    const own = copies.find((c) => c.path && names.includes(c.name) && command.includes(`${flat(c.path)}/`));
    const name = names.includes(inCache) ? inCache : own?.name;
    if (name) servers.push({ pid, name });
  }
  return {
    home, problems, copies, switches, synced, job, servers, sawRunning: !!running?.length, projects: projects.length,
    connected: [".moxley", ".praxis"].some((d) => typeof readJson(join(home, d, "device.json"))?.secret === "string"),
    lists: OLD_LISTS.filter((n) => isObject(readJson(join(claude, "plugins", "known_marketplaces.json"))?.[n])),
    state: namesState(isObject(record?.plugins) ? record : { plugins: {} }),
    helper: helper === null ? null : { rev: helperRev(helper), same: theirs === null ? null : helper === theirs, theirs: theirs === null ? null : helperRev(theirs) },
  };
}

function list(dir) {
  try {
    return readdirSync(dir);
  } catch {
    return [];
  }
}
/** Every running process of this computer, as { pid, command }, or null when the system will not say. */
function runningProcesses() {
  try {
    const out = WIN
      ? execFileSync("powershell.exe", ["-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }"], { encoding: "utf8", timeout: 30_000, maxBuffer: 1 << 26 })
      : execFileSync("ps", ["-axww", "-o", "pid=,command="], { encoding: "utf8", timeout: 10_000, maxBuffer: 1 << 26 });
    return out.split(/\r?\n/).map((l) => /^\s*(\d+)\s+(.+)$/.exec(l)).filter(Boolean).map((m) => ({ pid: Number(m[1]), command: m[2] }));
  } catch {
    return null;
  }
}

const where = (c) => {
  const level = { user: "for this user", project: "for one project", local: "for one project, this computer only", folder: "from a watched folder", "skills-folder": "from a skills folder" }[c.kind || c.scope] || c.scope;
  return `${c.id} ${c.version || "(no version)"}, ${level}${c.project ? `, ${c.project}` : ""}${c.enabled === false ? ", switched off" : ""}`;
};
const isFolder = (c) => c.kind === "folder" || c.kind === "skills-folder" || c.id.endsWith("@inline");
const quote = (p) => `"${p}"`;
/** A command, with the folder it has to run in on a line of its own. */
const inProject = (c, command) => (c.project ? `${command}\nIN    ${quote(c.project)}` : command);
/** A copy that came from the claude.ai account and that Claude lists, so it is really there. */
const isAccount = (c) => c.id.endsWith("@synced");
/** An installed plugin that Claude lists with an error does not load, also when it is switched on (seen in Claude Code
 *  2.1.336: a catalog that stopped naming it, a core that is missing, a hooks file that cannot be read). */
const loads = (c) => c.enabled !== false && !c.errors;
const noLoad = (c) => `${c.name} is installed and Claude does not load it: ${c.errors[0]}`;
/** Which new plugin is on where its old one is off, or the other way round, as the command that makes them the same.
 *  It compares what is in effect, for the user and in every project that names the old plugin, because Claude refuses
 *  a command that would change nothing. Installing a plugin switches it on for the user. */
export function switchLines(f) {
  const lines = [];
  for (const [old, fresh] of TWIN) {
    const copy = f.copies.find((c) => c.name === fresh && !isFolder(c) && !isAccount(c) && sourceOf(c.id) === newList(fresh));
    if (!copy || !f.copies.some((c) => c.name === old)) continue;
    const at = (name, scope, project) => f.switches.find((s) => s.scope === scope && (s.project || "") === (project || "") && (name === fresh ? s.id === copy.id : nameOf(s.id) === name) && !isAccount(s))?.on;
    const user = at(old, "user") ?? true;
    if ((at(fresh, "user") ?? true) !== user) lines.push(`claude plugin ${user ? "enable" : "disable"} ${copy.id} --scope user`);
    for (const project of new Set(f.switches.filter((s) => s.project && nameOf(s.id) === old && !isAccount(s)).map((s) => s.project))) {
      const want = at(old, "local", project) ?? at(old, "project", project);
      const have = at(fresh, "local", project) ?? at(fresh, "project", project) ?? user;    // after the line above has run
      const scope = at(old, "local", project) !== undefined || at(fresh, "local", project) !== undefined ? "local" : "project";
      if (want !== have) lines.push(inProject({ project }, `claude plugin ${want ? "enable" : "disable"} ${copy.id} --scope ${scope}`));
    }
  }
  return lines;
}

/** The decisions. Pure: from the facts to { stop, look, run, facts }. */
export function decide(f, step, target, expect = new Map(), withoutTwin = false) {
  const stop = [...f.problems], look = [], run = [];
  // A copy recorded for a project folder that is gone loads nowhere, and no command can reach it.
  const here = f.copies.filter((c) => !c.goneProject);
  for (const c of f.copies.filter((x) => x.goneProject && OLD_NAMES.has(x.name))) look.push(`${where(c)}: that folder is not there. Is it on a drive that is unplugged? Connect it, then run this again. When the folder is gone for good, this copy loads nowhere: leave it.`);
  const of = (name) => here.filter((c) => c.name === name);
  const oldPaidNames = [...TWINS.map(([old]) => old), LEFTOVER];
  const oldPaid = oldPaidNames.filter((n) => of(n).length);
  const unreadable = here.filter((c) => !c.readable && !c.noFile);
  if (step === "start") for (const c of here.filter((x) => x.noFile)) look.push(`${where(c)} has no file that says what it needs. If its maker says it needs ${OLD_CORE}, stop.`);
  const needing = (name, except = []) => here.filter((c) => c.needs.includes(name) && !except.includes(c.name));
  const bothFree = () => {
    for (const n of [NEW_CORE, NEW_CONNECT]) if (!of(n).some((c) => c.readable && c.enabled !== false)) stop.push(`${n} is not installed and on, or its own file cannot be read.`);
    for (const n of TWIN.values()) if (of(n).some((c) => c.errors) && !of(n).some((c) => c.readable && loads(c))) stop.push(noLoad(of(n).find((c) => c.errors)));
  };
  const newReady = (old) => {
    const fresh = TWIN.get(old);
    const mine = of(fresh).filter((c) => sourceOf(c.id) === newList(fresh));
    const good = mine.filter((c) => c.readable && c.enabled !== false);
    if (!mine.length) stop.push(`${fresh} from ${newList(fresh)} is not installed.`);
    else if (!mine.some((c) => c.readable)) stop.push(`${fresh} is installed, but its own file cannot be read, so it will not load.`);
    else if (good.length && !good.some(loads)) stop.push(noLoad(good[0]));
    else if (!good.length && of(old).some((c) => c.enabled !== false)) stop.push(`${fresh} is switched off, and ${old} is on.`);
  };
  const helperGood = () => {
    if (!f.helper) stop.push("There is no helper copy in ~/.moxley. Run the helper command.");
    else if (f.helper.same === false) stop.push(`The helper copy is revision ${f.helper.rev} and not the script of ${NEW_CONNECT} (revision ${f.helper.theirs}). Run the helper command.`);
  };
  for (const [name, least] of expect) for (const c of of(name)) if (!atLeast(c.version, least)) stop.push(`${where(c)}: older than ${least}. Update it first.`);

  if (step === "start") {
    if (!f.connected) stop.push("This computer is not connected to an account.");
    if (!oldPaid.length) stop.push("No old paid plugin is installed. There is nothing to move by hand: this computer takes the free path.");
    for (const c of of(OLD_CORE).filter(isFolder)) stop.push(`${OLD_CORE} loads from a folder, over any installed copy: ${c.path}. Take that folder out of the settings first.`);
    if (!of(OLD_CORE).length) stop.push(`${OLD_CORE} is not in Claude's list. Look at the Plugins screen before going on: every old paid plugin needs it.`);
    for (const c of unreadable) stop.push(`${where(c)}: its own file cannot be read, so what it needs is not known.`);
    for (const c of needing(OLD_CORE).filter((x) => !OLD_NAMES.has(x.name))) look.push(`${where(c)} needs ${OLD_CORE}. Replace it before ${OLD_CORE} goes.`);
    if (f.state === "moved") stop.push("This computer is already written down as moved.");
    for (const c of here.filter((x) => OLD_NAMES.has(x.name) && x.errors)) stop.push(`${noLoad(c)}. Make it work first, or the move has nothing to compare with.`);
  }
  if (step === "installed") {
    for (const old of TWIN.keys()) if (of(old).length) newReady(old);
    if (!of(NEW_CONNECT).length && !of(OLD_CONNECT).length) stop.push(`${NEW_CONNECT} is not installed.`);
    helperGood();
    if (f.state !== "moving") stop.push(`This computer is written down as "${f.state}", not "moving".`);
    run.push(...switchLines(f));
  }
  if (step === "remove") {
    // An account that has ended cannot get the new paid plugins. Its old ones may go without a twin. The connect plugin
    // and the core never go this way: the free path moves those.
    if (withoutTwin && !oldPaidNames.includes(target)) stop.push(`${target} never goes without its twin.`);
    if (withoutTwin && f.state !== "old") stop.push(`This computer is written down as "${f.state}". --without-twin is for a computer that has not begun to move.`);
    if (!withoutTwin && f.state !== "moving") stop.push(`This computer is written down as "${f.state}", not "moving".`);
    const mine = of(target);
    if (!mine.length) stop.push(`${target} is not installed.`);
    for (const c of unreadable.filter((x) => x.name !== target)) stop.push(`${where(c)}: its own file cannot be read, so what it needs is not known.`);
    if (TWIN.has(target) && !withoutTwin) newReady(target);
    if (!withoutTwin) bothFree();
    for (const c of needing(target, [target])) stop.push(`${where(c)} still needs ${target}.`);
    const before = ORDER.slice(0, ORDER.indexOf(target)).filter((n) => of(n).length && (target === OLD_CORE || target === OLD_CONNECT || (target === CONSTRUCTION && [BUILDER, CONTRACTOR, LEFTOVER].includes(n))));
    for (const n of before) stop.push(`${n} goes before ${target}, and it is still here.`);
    if (target === TRAINING && f.job.on && withoutTwin) stop.push("The texting job is still on. Switch it off first: it would look for this plugin every 15 minutes.");
    else if (target === TRAINING && f.job.on) {
      if (f.job.names !== TWIN.get(TRAINING)) stop.push(`The texting job still runs from ${f.job.names || "an unknown plugin"}. Switch it on from ${TWIN.get(TRAINING)} first.`);
      else look.push(`The texting job names ${TWIN.get(TRAINING)}. Its last line is: ${f.job.last || "(none yet)"}. Go on only when that line is from after the switch.`);
    }
    if (target === OLD_CONNECT) helperGood();
    for (const c of mine.filter((x) => isAccount(x) && x.enabled !== false)) stop.push(`${where(c)}: the copy from the claude.ai account is on, and no command here removes it. Switch it off in the Plugins screen. If another computer uses that account, stop here and move that one first.`);
    for (const c of mine.filter(isFolder)) stop.push(`${target} loads from a folder, and no command removes that: ${c.path}. Take the folder out of the settings.`);
    if (!withoutTwin && switchLines(f).length) {
      stop.push("A new plugin is on where the old one is off, or the other way round. Run the lines above first.");
      run.push(...switchLines(f));
    }
    if (target === OLD_CORE && f.synced.includes(OLD_CORE)) look.push(`An account copy of ${OLD_CORE} is on record. Look at the Plugins screen: is one on? Claude's own list does not always show it.`);
    for (const s of f.servers.filter((x) => x.name === target)) look.push(`Process ${s.pid} runs from ${target}. Stop that process right after the removal.`);
    if (!stop.length) for (const c of mine.filter((x) => !isFolder(x) && !isAccount(x))) run.push(inProject(c, `claude plugin uninstall ${c.id} --scope ${c.scope} --keep-data`));
  }
  if (step === "done") {
    // For a few hours the old lists held new names too. Such a copy never gets another update.
    for (const c of here.filter((x) => [...TWIN.values()].includes(x.name) && OLD_LISTS.includes(sourceOf(x.id)))) {
      stop.push(`Still here from an old list: ${where(c)}.`);
      run.push(inProject(c, `claude plugin uninstall ${c.id} --scope ${c.scope} --keep-data`));
    }
    for (const c of here.filter((x) => OLD_NAMES.has(x.name) && !(isAccount(x) && x.enabled === false))) stop.push(`Still here: ${where(c)}.`);
    for (const c of needing(OLD_CORE).filter((x) => !OLD_NAMES.has(x.name))) stop.push(`${where(c)} needs ${OLD_CORE}, which is gone.`);
    bothFree();
    helperGood();
    if (f.job.on && f.job.names !== TWIN.get(TRAINING)) stop.push(`The texting job still runs from ${f.job.names || "an unknown plugin"}.`);
    for (const s of f.servers) if (OLD_NAMES.has(s.name)) stop.push(`Process ${s.pid} still runs from ${s.name}. Stop that process.`);
    // Taking a list away takes its plugins away too, so a list goes only when nothing on this computer comes from it.
    if (!stop.length) for (const n of f.lists) if (!f.copies.some((c) => sourceOf(c.id) === n)) run.push(`claude plugin marketplace remove ${n}`);
    const left = f.switches.filter((s) => OLD_NAMES.has(nameOf(s.id)));
    if (left.length) look.push(`${left.length} old switch ${left.length === 1 ? "line is" : "lines are"} left in the settings. They do nothing and stay: ${[...new Set(left.map((s) => s.id))].join(", ")}.`);
  }
  if ((step === "remove" || step === "done") && !f.sawRunning) look.push("This computer did not say which programs run. Restart it before going on: that ends every old page server.");
  if (step === "start" || step === "done") {
    look.push(`The Plugins screen, for a copy that came from the claude.ai account or from the desktop app. No file shows whether one is on.${f.synced.includes(OLD_CORE) ? ` An account copy of ${OLD_CORE} is on record here.` : ""}`);
  }
  return { stop: [...new Set(stop)], look, run: [...new Set(run)] };
}

const atLeast = (have, least) => {
  const n = (v) => String(v || "0").split(/[-+]/)[0].split(".").map((x) => parseInt(x, 10) || 0);
  const a = n(have), b = n(least);
  for (let i = 0; i < Math.max(a.length, b.length); i++) if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0);
  return true;
};

/** The plain list at the top of the first and last check. */
function facts(f) {
  const lines = [];
  const ours = f.copies.filter((c) => OLD_NAMES.has(c.name) || [...TWIN.values()].includes(c.name) || c.needs.some((n) => TWIN.has(n) || [...TWIN.values()].includes(n)));
  lines.push(`State: ${f.state}. Connected: ${f.connected ? "yes" : "no"}. Helper copy: ${f.helper ? `revision ${f.helper.rev}` : "none"}. Projects read: ${f.projects}.`);
  lines.push(`Plugins that matter here: ${ours.length || "none"}.`);
  for (const c of ours) lines.push(`  ${where(c)}${c.needs.length ? `, needs ${c.needs.join(" and ")}` : ""}`);
  const keys = f.switches.filter((s) => s.scope !== "user" && (OLD_NAMES.has(nameOf(s.id)) || [...TWIN.values()].includes(nameOf(s.id))));
  for (const s of keys) lines.push(`  Switch in one project: ${s.id} ${s.on ? "on" : "off"}, ${s.file}`);
  lines.push(f.job.on ? `Texting job: on, from ${f.job.names || "an unknown plugin"}.` : "Texting job: none.");
  for (const s of f.servers) lines.push(`Running: process ${s.pid}, from ${s.name}.`);
  return lines;
}

// ── save and back ────────────────────────────────────────────────────────────
const stamp = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}-${String(d.getHours()).padStart(2, "0")}${String(d.getMinutes()).padStart(2, "0")}${String(d.getSeconds()).padStart(2, "0")}`;

const isSaved = (n) => /^move-\d{4}-\d\d-\d\d-\d{6}$/.test(n);
const backupsOf = (home) => join(home, `.${OLD_CORE}`, "backups");
/** The newest folder `save` made on this computer, or null. */
const lastSaved = (home) => {
  const n = list(backupsOf(home)).filter((x) => isSaved(x) && existsSync(join(backupsOf(home), x, "saved.json"))).sort().at(-1);
  return n ? join(backupsOf(home), n) : null;
};

/** The way back: the settings files that may change, and which old plugins were here. The folder is only for this
 *  user, beside the core's own files and never in the business folder, because a settings file can hold keys. This
 *  computer's own key is not copied: the move never touches it. No plugin is copied: old ones come back from their
 *  catalogs, and `--keep-data` leaves their data folders where they are. */
export function save(f) {
  mkdirSync(backupsOf(f.home), { recursive: true, mode: 0o700 });
  const dir = join(backupsOf(f.home), `move-${stamp()}`);
  mkdirSync(join(dir, "settings"), { recursive: true, mode: 0o700 });
  if (!WIN) chmodSync(dir, 0o700);
  const saved = [];
  const files = [join(f.home, ".claude", "settings.json"), ...new Set(f.switches.filter((s) => s.scope !== "user" && OLD_NAMES.has(nameOf(s.id))).map((s) => s.file))];
  for (const [i, file] of files.entries()) {
    if (!existsSync(file)) continue;
    const to = join(dir, "settings", `${i}.json`);
    copyFileSync(realpathSync(file), to);          // a settings file may be a link: copy what it points at
    if (!WIN) chmodSync(to, 0o600);
    if (!readFileSync(file).equals(readFileSync(to))) throw new Error(`the copy of ${file} is not the same as the file`);
    saved.push({ file, copy: join("settings", `${i}.json`) });
  }
  const plugins = f.copies
    .filter((c) => (OLD_NAMES.has(c.name) || c.needs.includes(OLD_CORE)) && !isFolder(c) && !isAccount(c) && !c.goneProject)
    .map(({ id, scope, project, version, enabled }) => ({ id, scope, project, version, enabled }));
  writeFileSync(join(dir, "saved.json"), JSON.stringify({ v: 1, saved_at: new Date().toISOString(), settings: saved, plugins }, null, 2) + "\n", { mode: 0o600 });
  return { dir, files: saved.length, plugins: plugins.length };
}

/** Put the settings files back, write down that this computer is on the old names, and say what a person still runs.
 *  Each file it replaces is kept beside it. One that cannot be put back is named, and the rest goes on. */
export function back(dir) {
  const s = readJson(join(dir, "saved.json"));
  if (!isObject(s) || !Array.isArray(s.settings) || !Array.isArray(s.plugins)) throw new Error(`${dir} is not a folder that \`save\` made`);
  for (const x of s.settings) if (readJson(join(dir, x.copy)) === null) throw new Error(`the saved copy of ${x.file} cannot be read, so nothing was changed`);
  const mark = `.before-way-back-${stamp()}`;
  const done = [], failed = [];
  for (const x of s.settings) {
    try {
      const file = existsSync(x.file) ? realpathSync(x.file) : x.file;
      if (existsSync(file)) copyFileSync(file, `${file}${mark}`);
      const tmp = `${file}.tmp-${process.pid}`;
      copyFileSync(join(dir, x.copy), tmp);
      renameSync(tmp, file);  // safe: written whole before it takes the name; a refusal is caught and named below
      done.push(x.file);
    } catch (e) {
      failed.push(`${x.file} (${e.code || e.message})`);
    }
  }
  writeOldAgain();
  const order = [...ORDER].reverse();
  const place = (p) => (order.includes(nameOf(p.id)) ? order.indexOf(nameOf(p.id)) : order.length);
  const sources = new Set([OLD_SOURCE, OLD_PAID, ...s.plugins.map((p) => sourceOf(p.id))]);
  // A list that was taken away is back in the settings now. Claude reads them only when it starts.
  const known = readJson(join(homedir(), ".claude", "plugins", "known_marketplaces.json"));
  const restart = OLD_LISTS.some((n) => !isObject(known?.[n]));
  const run = [...sources].map((x) => `claude plugin marketplace update ${x}`);
  for (const p of [...s.plugins].sort((a, b) => place(a) - place(b))) {
    if (nameOf(p.id) === LEFTOVER) continue;       // its work is in the construction plugin
    run.push(inProject(p, `claude plugin install ${p.id} --scope ${p.scope}`));
    if (p.enabled === false) run.push(inProject(p, `claude plugin disable ${p.id} --scope ${p.scope}`));
  }
  return { done, failed, restart, run };
}

// ── main ─────────────────────────────────────────────────────────────────────
const isMain = process.argv[1] && fileURLToPath(import.meta.url) === (await import("node:fs")).realpathSync(process.argv[1]);
if (isMain) {
  const say = (line) => process.stdout.write(`${line}\n`);
  const fail = (line) => {
    process.stderr.write(`${line}\n`);
    process.exit(2);
  };
  const USAGE = "Use one of: check, check --step installed, check --step remove <plugin> [--without-twin], check --step done, save, state moving, state moved, back <folder>. All but back need --installed - with the output of: claude plugin list --json";
  const [cmd, ...rest] = process.argv.slice(2);
  const after = (flag) => (rest.includes(flag) ? rest[rest.indexOf(flag) + 1] : undefined);
  const wayBack = (dir) => `The way back: node "${fileURLToPath(import.meta.url)}" back "${dir}"`;
  const print = (d) => {
    for (const l of d.look) say(`LOOK  ${l}`);
    for (const l of d.run) say(`RUN   ${l}`);
    for (const l of d.stop) say(`STOP  ${l}`);
    say(d.stop.length ? `${d.stop.length} ${d.stop.length === 1 ? "thing stops" : "things stop"} this step. Nothing was changed.` : "Nothing stops this step.");
    process.exitCode = d.stop.length ? 7 : 0;
  };
  try {
    if (cmd === "back") {
      if (!rest[0]) fail(USAGE);
      const { done, failed, restart, run } = back(rest[0]);
      for (const f of done) say(`Put back: ${f}`);
      for (const f of failed) say(`LOOK  Not put back: ${f}. The saved copy is in ${rest[0]}.`);
      if (restart) say("LOOK  Claude no longer knows the old lists. Quit Claude fully, open it again and start a new chat before the lines below.");
      say("This computer is written down as being on the old names again. Now run these, in this order, with every other chat closed. One that says it is already installed is fine:");
      for (const l of run) say(`RUN   ${l}`);
      say(`Then start a new chat. The new plugins may stay installed: ${NEW_CORE} is quiet while ${OLD_CORE} runs this computer.`);
    } else if (["check", "save", "state"].includes(cmd)) {
      const step = cmd === "check" ? after("--step") ?? "start" : cmd === "state" ? { moving: "start", moved: "done" }[rest[0]] : "start";
      const target = step === "remove" ? rest[rest.indexOf("remove") + 1] : undefined;
      if (!["start", "installed", "remove", "done"].includes(step)) fail(USAGE);
      if (step === "remove" && !OLD_NAMES.has(target)) fail(`Name one of the old plugins: ${ORDER.join(", ")}.`);
      const from = after("--installed");
      if (!from) fail(USAGE);
      let listed = null;
      try {
        listed = parse(readFileSync(from === "-" ? 0 : from, "utf8"));
      } catch { /* said below, as a stop */ }
      const expect = new Map();
      for (let i = 0; i < rest.length; i++) if (rest[i] === "--expect") { const [n, v] = String(rest[i + 1]).split("="); if (!n || !v) fail("--expect needs <plugin>=<version>."); expect.set(n, v); }
      const f = gather(listed);
      const d = decide(f, step, target, expect, rest.includes("--without-twin"));
      if (cmd === "check") {
        if (step !== "remove") for (const l of facts(f)) say(l);
        print(d);
      } else if (cmd === "save") {
        if (f.problems.length) print({ stop: f.problems, look: [], run: [] });
        else {
          const r = save(f);
          say(`Saved ${r.files} settings ${r.files === 1 ? "file" : "files"} and the list of ${r.plugins} plugins to ${r.dir}. Only this user can read it. A settings file can hold keys: never copy it into the business folder.`);
          say(wayBack(r.dir));
        }
      } else {
        const saved = lastSaved(f.home);
        if (rest[0] === "moving" && !saved) d.stop.push("There is no way back yet. Run save first.");
        if (d.stop.length) print({ ...d, run: [] });
        else {
          writeNames(rest[0]);
          say(`This computer is now written down as ${rest[0]}.`);
          if (rest[0] === "moving") say(wayBack(saved));
        }
      }
    } else fail(USAGE);
  } catch (e) {
    fail(`Something went wrong: ${e.message}`);
  }
}
