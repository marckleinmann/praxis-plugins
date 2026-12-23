#!/usr/bin/env python3
"""Make the three starter projects, ChiefOfStaff, Executive and Marketing, in a business folder.

    python3 starter.py --where-json JSON_OR_PATH [--yes [--asked]]

--where-json takes the output of `setup.sh --where`, as adopt.py does. Without --yes it prints
the plan and writes nothing. With --yes, for each name in starter_names.py, in that order:

  - a folder of that name already in the business folder is never touched: it is reported as
    `exists` (and `registered` when the manifest already lists a project of that name);
  - otherwise it creates <business>/<Name>/ with brief.md, CONTINUITY.md and empty knowledge/,
    outputs/ and updates/ folders, then adds the project to the manifest through
    adopt.py's own register code (loaded as a module, so no second program runs).

The words are the Starter layout's in project-setup/SKILL.md. The Marketing brief and next move
depend on whether the Moxley Marketing add-on is installed (a name in
~/.claude/plugins/installed_plugins.json starting with `moxley-marketing@`, or with its other name).

It refuses unless the --where JSON says `"access": true`: Moxley cannot work in these folders until
a chat on one of them can reach the whole business folder. A JSON without that key refuses too.

Only an open first setup (`"first_setup": true` in that JSON) gets its folders unasked. For anyone
else --yes makes nothing and prints `ask_first`, what to ask; --asked says the person said yes.

Prints JSON: {"made": [...], "skipped": [{"name", "reason"}], "planned": [...]} and exits 0, or
{"refused": "<reason>"} with exit 2, writing nothing. A folder that cannot be made, or cannot be added
to the project list, is taken out again, and `problem` then says so: setup is not finished.
Standard library only.

Moxley setup runs it in its report step, for every install.
"""
import argparse
import contextlib
import datetime
import importlib.util
import io
import json
import os
import sys
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, os.pardir, "lib"))
import safe_files  # noqa: E402  (the plugin's lib folder: saving and deleting while a sync program holds a file)

HERE = os.path.dirname(os.path.abspath(__file__))


def load_beside(filename, modname):
    """A script in this folder, loaded by its path (Python run with -I leaves the folder off the path)."""
    spec = importlib.util.spec_from_file_location(modname, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NAMES = load_beside('starter_names.py', 'merlin_starter_names').NAMES
adopt = load_beside('adopt.py', 'merlin_adopt')


def emit(obj, code=0):
    print(json.dumps(obj, indent=2, ensure_ascii=False))
    sys.exit(code)


def read_where(arg):
    try:
        text = adopt.stdin_text() if arg == '-' else (open(arg, encoding='utf-8').read() if os.path.isfile(arg) else arg)
        w = json.loads(text)
    except ValueError:
        emit({'refused': 'the --where JSON could not be read'}, 2)
    if not isinstance(w, dict):
        emit({'refused': 'the --where JSON could not be read'}, 2)
    return w


def marketing_installed():
    path = os.path.join(os.path.expanduser('~'), '.claude', 'plugins', 'installed_plugins.json')
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return False
    plugins = data.get('plugins') if isinstance(data, dict) else None
    names = ('merlin-marketing', 'moxley-marketing')     # its two names while the product changes its name
    return isinstance(plugins, dict) and any(str(k).split('@', 1)[0] in names for k in plugins)


def brief(name, today, mk):
    if name == 'ChiefOfStaff':
        purpose = ('Start here. The place for anything that covers more than one project, or when you don\'t know '
                   'where it belongs.')
        does = 'Creates your projects, answers questions across all of them, and shows what is on your plate.'
        isnt = 'The place where a project\'s own work gets done. That happens in a chat on that project.'
        rules = 'Nothing is sent, posted or deleted without your yes.'
    elif name == 'Marketing':
        purpose = 'Posts, ads, photos and the website: everything that brings in work.'
        does = ('The image and ad tools are on in this project: edit a photo, make an image, make an ad.' if mk else
                'Holds your posts, ads, photos and website work. The image and ad tools of Moxley for Marketing '
                'work here once it is installed.')
        isnt = 'Client work and private company records.'
        rules = 'Nothing is posted or sent without your yes.'
    else:
        purpose = 'The private company records: taxes, registration, insurance, the bank, the accountant.'
        does = 'Keeps the company records in one place, so Claude can find a document or a date when you ask.'
        isnt = 'Client work or marketing.'
        rules = ('These files are private. Nothing from them goes into another project or any message without '
                 'the owner\'s yes.')
    return ('# %s\n\n**Purpose:** %s\n**Client:** internal\n**Status:** Active\n**Started:** %s\n\n'
            '## What it does\n%s\n\n## What it is NOT\n%s\n\n## How it is done today\nnot decided yet\n\n'
            '## Existing material\nnot decided yet\n\n## Tools\nnot decided yet\n\n## People\nnot decided yet\n\n'
            '## Rules to always follow\n%s\n\n## What success looks like\nnot decided yet\n'
            % (name, purpose, today, does, isnt, rules))


def next_move(name, mk):
    if name == 'ChiefOfStaff':
        return ('Tell Claude in this folder about one job, client or area of work you want a project for. '
                'Say: set up a project.')
    if name == 'Marketing':
        if mk:
            return ('Open the Marketing tab in your Moxley home to see your posts, calendar and photos. '
                    'Then tell Claude in this folder what you want to post this week.')
        return 'Tell Claude in this folder what you want to post this week.'
    return ('Put your latest tax return, business registration and insurance papers in this folder\'s '
            'knowledge/ folder. Then tell Claude they are there.')


def continuity(name, today, mk):
    return ('# CONTINUITY.md · %s\n\n**Last updated:** %s (project created)\n\n## Current state\n'
            'Created %s by Moxley setup as a starter project. Brief written. No work yet.\n\n## Recent decisions\n\n'
            '## Open loops\n\n'
            '## Risks and blockers\n\n## Best next move\n%s\n\n## Session log\n'
            % (name, today, today, next_move(name, mk)))


def registered_names(manifest):
    """The names on the project list, read the way adopt.py reads them."""
    try:
        return {p['name'] for p in adopt.registered(adopt.read_lines(manifest), manifest)}
    except (adopt.Refusal, OSError) as e:
        emit({'refused': str(e)}, 2)


def register(w, name):
    """adopt.py's --register for one name. Returns None when it worked, else the reason."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            layout, business, manifest, hq = adopt.check_where(w)
            adopt.register(w, layout, business, manifest, hq, name)
    except adopt.Refusal as e:
        return str(e)
    except OSError as e:
        return 'could not write a file: %s' % e
    try:
        return None if 'registered' in json.loads(out.getvalue() or '{}') else out.getvalue().strip()[:300]
    except ValueError:
        return out.getvalue().strip()[:300] or 'no answer from the register step'


def write_new(path, text):
    with open(path, 'x', encoding='utf-8', newline='\n') as f:
        f.write(text)


def main(argv):
    adopt.utf8_out()
    ap = argparse.ArgumentParser(prog='starter')
    ap.add_argument('--where-json', required=True, metavar='JSON_OR_PATH')
    ap.add_argument('--yes', action='store_true')
    ap.add_argument('--asked', action='store_true', help='the person was asked about the missing folders and said yes')
    a = ap.parse_args(argv)
    w = read_where(a.where_json)
    business, manifest = w.get('business'), w.get('manifest')
    if w.get('layout') not in ('hq', 'flat') or not business or not manifest or not os.path.isdir(business):
        emit({'refused': 'no business folder is set up yet: run Moxley setup first'}, 2)
    if w.get('unfinished_move'):
        emit({'refused': 'a move of Moxley\'s files into the HQ folder is not finished'}, 2)
    if not os.path.isfile(manifest):
        emit({'refused': 'Moxley\'s settings file (manifest.yaml) is missing'}, 2)
    if w.get('access') is not True:
        emit({'refused': 'Moxley cannot reach your whole business folder yet, and it needs to. Say yes to folder '
                         'access in Moxley setup first. No folder was made'}, 2)
    mk = marketing_installed()
    regs = registered_names(manifest)
    today = datetime.date.today().isoformat()
    planned, skipped, made, failed = [], [], [], []
    for name in NAMES:
        folder = os.path.join(business, name)
        if os.path.lexists(folder):
            skipped.append({'name': name, 'reason': 'registered' if name in regs else 'exists'})
            continue
        if name in regs:
            skipped.append({'name': name, 'reason': 'registered'})
            continue
        planned.append({'name': name, 'folder': folder})
    if not a.yes:
        emit({'planned': planned, 'skipped': skipped, 'made': []})
    if planned and w.get('first_setup') is not True and not a.asked:
        emit({'ask_first': 'Nothing was made: this business was set up before, so its owner decides. Ask them one '
                           'question that names the folders in planned. Only on their yes, run this again with '
                           '--yes --asked.', 'planned': planned, 'skipped': skipped, 'made': []})
    for p in planned:
        name, folder = p['name'], p['folder']
        try:
            os.mkdir(folder)
        except OSError as e:
            failed.append({'name': name, 'reason': 'the folder could not be made: %s' % (e.strerror or e)})
            continue
        mine = [(safe_files.remove_empty, folder)]
        try:
            for sub in ('knowledge', 'outputs', 'updates'):
                os.mkdir(os.path.join(folder, sub))
                mine.append((safe_files.remove_empty, os.path.join(folder, sub)))
            for fn, text in (('brief.md', brief(name, today, mk)), ('CONTINUITY.md', continuity(name, today, mk))):
                write_new(os.path.join(folder, fn), text)
                mine.append((safe_files.remove_or_stop, os.path.join(folder, fn)))
            why = register(w, name)
            why = 'it could not be added to the project list: ' + why if why else None
        except OSError as e:
            why = 'the folder could not be made: %s' % (e.strerror or e)
        if why:
            # Half a folder, or one no list names, would read as one of the user's own and never be put
            # right. Take out only what this run put there.
            for undo, path in reversed(mine):
                with contextlib.suppress(OSError):
                    undo(path, 5.0)      # a sync program holds a new file for a moment: try again that long
            if os.path.lexists(folder):
                why = '%s. Part of it could not be deleted, because another program has it open: delete the folder %s, ' \
                      'then run setup again' % (why.rstrip('.'), folder)
            failed.append({'name': name, 'reason': why})
            continue
        made.append({'name': name, 'folder': folder})
    out = {'planned': [], 'skipped': skipped + failed, 'made': made}
    if failed:
        out = {'problem': 'Setup is not finished: %s.' % '; '.join('%s: %s' % (f['name'], f['reason'].rstrip('.')) for f in failed), **out}
    emit(out)


if __name__ == '__main__':
    main(sys.argv[1:])
