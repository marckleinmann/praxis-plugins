#!/usr/bin/env python3
"""Keep one installed plugin to one project folder.

    python3 plugin_scope.py --project FOLDER [--plugin merlin-marketing] [--home HOME]
    python3 plugin_scope.py --project FOLDER [--plugin merlin-marketing] [--home HOME] --yes

Finds the plugin's full installed name (`<plugin>@<marketplace>`) in
HOME/.claude/plugins/installed_plugins.json, under the name given or, when that one is not
installed, under its other name (each add-on is getting a new one), then plans two changes to Claude's settings:

1. FOLDER/.claude/settings.json: `enabledPlugins` gets `"<full name>": true`, so chats opened
   on that project folder load the plugin.
2. HOME/.claude/settings.json: `enabledPlugins` gets `"<full name>": false`, so chats anywhere
   else do not.

Without --yes it prints the plan as JSON and writes nothing. With --yes it first copies each
settings file that exists to `settings.json.bak-merlin-scope` beside it, then writes the
project file, then the user file, so a failure never leaves the plugin off everywhere. Each
file is merged: every other key stays as it was. Each write goes through a temporary file
renamed into place, and is read back.

Refused, with nothing written, when the plugin is installed under more than one name, when the
project folder is missing, or when a settings file is not a JSON object. A plugin that is not
installed prints `not-installed` and writes nothing. HOME defaults to the user's home folder.

Exit 0 on success, 1 on a refusal (the JSON says why), 2 on a usage error. Standard library only.
"""

import argparse
import json
import os
import sys
import tempfile
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, os.pardir, "lib"))
import safe_files  # noqa: E402  (the plugin's lib folder: saving and deleting while a sync program holds a file)

BACKUP_SUFFIX = '.bak-merlin-scope'


# The two names our plugins start with, in a form the rename script leaves alone.
OLD, NEW = 'merlin-', 'moxley-'


class Refusal(Exception):
    pass


def other_name(plugin):
    for a, b in ((OLD, NEW), (NEW, OLD)):
        if plugin.startswith(a):
            return b + plugin[len(a):]
    return None


def emit(obj, code=0):
    print(json.dumps(obj, indent=2, ensure_ascii=False))
    return code


def settings_paths(home, project, pathmod=os.path):
    """(the user's settings file, the project's settings file)."""
    return (pathmod.join(home, '.claude', 'settings.json'),
            pathmod.join(project, '.claude', 'settings.json'))


def installed_name(home, plugin):
    """The plugin's full installed name, or None. Refused when it is installed under more than one."""
    path = os.path.join(home, '.claude', 'plugins', 'installed_plugins.json')
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Refusal('Could not read the list of installed plugins (%s): %s. Nothing was written.' % (path, e))
    plugins = data.get('plugins') if isinstance(data, dict) else None
    names = sorted(k for k in (plugins or {}) if isinstance(k, str) and k.split('@', 1)[0] == plugin) \
        if isinstance(plugins, dict) else []
    if len(names) > 1:
        raise Refusal('%s is installed more than once, as %s. Keep one, then run this again. Nothing was '
                      'written.' % (plugin, ', '.join(names)))
    return names[0] if names else None


def read_settings(path):
    """The settings file as a dict ({} when it does not exist). Refused when it is not a JSON object."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            text = f.read()
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise Refusal('Could not read %s: %s. Nothing was written.' % (path, e))
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError as e:
        raise Refusal('%s is not valid JSON (%s). Fix or remove it, then run this again. Nothing was '
                      'written.' % (path, e))
    if not isinstance(data, dict):
        raise Refusal('%s does not hold a JSON object. Nothing was written.' % path)
    ep = data.get('enabledPlugins')
    if ep is not None and not isinstance(ep, dict):
        raise Refusal('%s has an enabledPlugins entry that is not a list of names and switches. Nothing was '
                      'written.' % path)
    return data


def merged(data, name, value):
    """DATA with enabledPlugins[NAME] set to VALUE; every other key kept in its place."""
    out = dict(data)
    ep = dict(out.get('enabledPlugins') or {})
    ep[name] = value
    out['enabledPlugins'] = ep
    return out


def state(data, name):
    v = (data.get('enabledPlugins') or {}).get(name)
    return 'on' if v is True else 'off' if v is False else 'not set'


def write_atomic(path, data):
    path = os.path.realpath(path)   # a linked settings file stays a link; its target is written
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix='.settings.json.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
            f.flush()
            os.fsync(f.fileno())
        safe_files.replace_file(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            safe_files.remove_quietly(tmp)
        raise


def backup(path):
    if not os.path.isfile(path):
        return None
    dst = path + BACKUP_SUFFIX
    with open(path, 'rb') as src, open(dst, 'wb') as out:
        out.write(src.read())
    return dst


def run(home, project, plugin, yes):
    name = installed_name(home, plugin) or installed_name(home, other_name(plugin))
    if name is None:
        return emit({'status': 'not-installed', 'plugin': plugin,
                     'message': '%s is not installed on this computer. Nothing to change.' % plugin})
    if not os.path.isdir(project):
        raise Refusal('%s is not a folder. Nothing was written.' % project)
    user_file, project_file = settings_paths(home, project)
    plan = [(project_file, True), (user_file, False)]
    rows, todo = [], []
    for path, value in plan:
        data = read_settings(path)
        now = state(data, name)
        after = 'on' if value else 'off'
        rows.append({'file': path, 'exists': os.path.isfile(path), 'now': now, 'after': after})
        if now != after:
            todo.append((path, data, value))
    out = {'plugin': name, 'changes': rows, 'nothing_to_do': not todo}
    if not yes or not todo:
        out['status'] = 'already-set' if not todo else 'preview'
        return emit(out)
    backups = []
    for path, data, value in todo:
        b = backup(path)
        if b:
            backups.append(b)
        write_atomic(path, merged(data, name, value))
        if (read_settings(path).get('enabledPlugins') or {}).get(name) is not value:
            raise Refusal('Wrote %s but cannot read the change back from it. Check the file.' % path)
    out['status'] = 'written'
    out['backups'] = backups
    return emit(out)


def main(argv):
    ap = argparse.ArgumentParser(prog='plugin_scope')
    ap.add_argument('--project', required=True, metavar='FOLDER')
    ap.add_argument('--plugin', default='merlin-marketing')
    ap.add_argument('--home', default=None)
    ap.add_argument('--yes', action='store_true')
    a = ap.parse_args(argv)
    home = a.home or os.path.expanduser('~')
    try:
        return run(home, os.path.abspath(a.project), a.plugin, a.yes)
    except Refusal as e:
        return emit({'refused': str(e)}, 1)
    except OSError as e:
        return emit({'refused': 'Could not read or write a file: %s' % e}, 1)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
