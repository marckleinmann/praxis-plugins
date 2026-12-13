#!/usr/bin/env python3
"""Make the two starter projects, Marketing and Executive, in a business folder.

    python3 starter.py --where-json JSON_OR_PATH [--yes]

--where-json takes the output of `setup.sh --where`, as adopt.py does. Without --yes it prints
the plan and writes nothing. With --yes, for each of Marketing and Executive, in that order:

  - a folder of that name already in the business folder is never touched: it is reported as
    `exists` (and `registered` when the manifest already lists a project of that name);
  - otherwise it creates <business>/<Name>/ with brief.md, CONTINUITY.md and empty knowledge/,
    outputs/ and updates/ folders, then adds the project to the manifest through
    adopt.py's own register code (loaded as a module, so no second program runs).

The words are the Starter layout's in project-setup/SKILL.md. The Marketing brief and next move
depend on whether the Merlin Marketing add-on is installed (a name in
~/.claude/plugins/installed_plugins.json starting with `merlin-marketing@`).

Prints JSON: {"made": [...], "skipped": [{"name", "reason"}], "planned": [...]} and exits 0, or
{"refused": "<reason>"} with exit 2, writing nothing. Standard library only.

Added 2026-12-11 (free-home-first-view): a free user's setup makes both projects by
default, with no question. Merlin setup runs it in its report step when Praxis connect is not
installed.
"""
import argparse
import contextlib
import datetime
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ('Marketing', 'Executive')


def emit(obj, code=0):
    print(json.dumps(obj, indent=2))
    sys.exit(code)


def read_where(arg):
    text = sys.stdin.read() if arg == '-' else (open(arg, encoding='utf-8').read() if os.path.isfile(arg) else arg)
    try:
        w = json.loads(text)
    except ValueError:
        emit({'refused': 'the --where JSON could not be read'}, 2)
    return w, text


def marketing_installed():
    path = os.path.join(os.path.expanduser('~'), '.claude', 'plugins', 'installed_plugins.json')
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return False
    plugins = data.get('plugins') if isinstance(data, dict) else None
    return isinstance(plugins, dict) and any(str(k).startswith('merlin-marketing@') for k in plugins)


def brief(name, today, mk):
    if name == 'Marketing':
        purpose = 'Posts, ads, photos and the website: everything that brings in work.'
        does = ('The image and ad tools are on in this project: edit a photo, make an image, make an ad.' if mk else
                'Holds your posts, ads, photos and website work. The image and ad tools of Merlin for Marketing '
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
    if name == 'Marketing':
        if mk:
            return ('Open the Marketing tab in your Merlin home to see your posts, calendar and photos. '
                    'Then tell Claude in this folder what you want to post this week.')
        return 'Tell Claude in this folder what you want to post this week.'
    return ('Put your latest tax return, business registration and insurance papers in this folder\'s '
            'knowledge/ folder. Then tell Claude they are there.')


def continuity(name, today, mk):
    return ('# CONTINUITY.md · %s\n\n**Last updated:** %s (project created)\n\n## Current state\n'
            'Created %s by Merlin setup as a starter project. Brief written. No work yet.\n\n## Recent decisions\n\n'
            '## Open loops\n\n'
            '## Risks and blockers\n\n## Best next move\n%s\n\n## Session log\n'
            % (name, today, today, next_move(name, mk)))


def registered_names(manifest):
    out = set()
    try:
        with open(manifest, encoding='utf-8') as f:
            for line in f:
                s = line.strip()
                if s.startswith('- name:'):
                    out.add(s[len('- name:'):].strip().strip('"\''))
    except OSError:
        pass
    return out


def load_adopt():
    spec = importlib.util.spec_from_file_location('merlin_adopt', os.path.join(HERE, 'adopt.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def register(adopt, w, name):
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
    ap = argparse.ArgumentParser(prog='starter')
    ap.add_argument('--where-json', required=True, metavar='JSON_OR_PATH')
    ap.add_argument('--yes', action='store_true')
    a = ap.parse_args(argv)
    w, raw = read_where(a.where_json)
    business, manifest = w.get('business'), w.get('manifest')
    if w.get('layout') not in ('hq', 'flat') or not business or not manifest or not os.path.isdir(business):
        emit({'refused': 'no business folder is set up yet: run Merlin setup first'}, 2)
    if w.get('unfinished_move'):
        emit({'refused': 'a move of Merlin\'s files into the HQ folder is not finished'}, 2)
    if not os.path.isfile(manifest):
        emit({'refused': 'Merlin\'s settings file (manifest.yaml) is missing'}, 2)
    mk = marketing_installed()
    regs = registered_names(manifest)
    today = datetime.date.today().isoformat()
    planned, skipped, made = [], [], []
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
    adopt = load_adopt()
    for p in planned:
        name, folder = p['name'], p['folder']
        os.mkdir(folder)
        for sub in ('knowledge', 'outputs', 'updates'):
            os.mkdir(os.path.join(folder, sub))
        write_new(os.path.join(folder, 'brief.md'), brief(name, today, mk))
        write_new(os.path.join(folder, 'CONTINUITY.md'), continuity(name, today, mk))
        why = register(adopt, w, name)
        if why:
            skipped.append({'name': name, 'reason': 'folder made, not added to the project list: ' + why})
            continue
        made.append({'name': name, 'folder': folder})
    emit({'planned': [], 'skipped': skipped, 'made': made})


if __name__ == '__main__':
    main(sys.argv[1:])
