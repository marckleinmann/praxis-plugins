"""Which core speaks on this computer, in Python. The start-up hook says why there is such a rule.

Two cores can sit on one computer while the product changes its name. The old one never goes quiet. The new
one is quiet while the old one is installed and switched on for the folder, or sits in a watched folder.

The same rule is in hooks/session-start.sh, for the hooks, and in the connect plugin. One table of cases holds
the copies together (build/tests/merlin-home/which-core-cases.json): a change here is a change there too.
Reads only. Standard library only.
"""
import glob
import json
import os

# In a form the rename script leaves alone: both cores have to know both names.
NEW_CORE = 'moxley'
OLD_CORE = 'merlin'
OLD_WORD = 'Mer' + 'lin'
QUIET_LINE = OLD_WORD + ' still runs this computer.'
SAVED_OPTION = 'option-data-dir'     # in ~/.merlin: the old core's own setting, kept for the new core


def _home(*parts):
    return os.path.join(os.path.expanduser('~'), *parts)


def _read(path):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _dict(value):
    return value if isinstance(value, dict) else {}


def own_name(root):
    """The name in the plugin folder's manifest, or None: the source folder has no manifest."""
    return _dict(_read(os.path.join(root, '.claude-plugin', 'plugin.json'))).get('name')


def _settings(project):
    """The settings files that count for a folder, the nearest first."""
    return [_dict(_read(p)) for p in (os.path.join(project, '.claude', 'settings.local.json'),
                                      os.path.join(project, '.claude', 'settings.json'),
                                      _home('.claude', 'settings.json'))]


def watched_folders(settings=None):
    """The folders Claude loads a plugin from without installing it."""
    settings = _settings(os.getcwd()) if settings is None else settings
    dirs = [os.environ.get('CLAUDE_CODE_PLUGIN_DIRS')] + [_dict(s.get('env')).get('CLAUDE_CODE_PLUGIN_DIRS') for s in settings]
    return [d for text in dirs if isinstance(text, str) for d in text.split(os.pathsep) if d]


def _watched(name, settings):
    return any(own_name(d) == name for d in watched_folders(settings))


def switched_on(full, copies, settings=None):
    """Whether an installed plugin is on: the nearest settings file that names it decides, and with no line
    anywhere a copy installed for the user is on."""
    settings = _settings(os.getcwd()) if settings is None else settings
    on = next((v for v in (_dict(s.get('enabledPlugins')).get(full) for s in settings) if isinstance(v, bool)), None)
    return any(_dict(c).get('scope') in (None, 'user', 'managed') for c in copies) if on is None else on


def _loads(copy):
    """Whether the plugin's files are where the list says. A line can stay behind when its folder is gone: a
    removal that stopped halfway, a folder cleaned by hand. A copy that names no folder counts."""
    path = _dict(copy).get('installPath')
    return not isinstance(path, str) or not path or os.path.isfile(os.path.join(path, '.claude-plugin', 'plugin.json'))


def _installed(name):
    """{full name: its copies that can load} for each of our sources the plugin is installed from. None when
    Claude's list is there and cannot be read. A list that is not there names nothing."""
    path = _home('.claude', 'plugins', 'installed_plugins.json')
    if not os.path.lexists(path):
        return {}
    plugins = _dict(_read(path)).get('plugins')
    if not isinstance(plugins, dict):
        return None
    found = {k: [c for c in v if _loads(c)] for k, v in plugins.items() if k.startswith((name + '@praxis-', name + '@moxley-')) and isinstance(v, list)}
    return {k: v for k, v in found.items() if v}


def is_here(name, project=None):
    """Whether a plugin is installed or watched here, switched on or not. None when that cannot be told."""
    if _watched(name, _settings(project or os.getcwd())):
        return True
    found = _installed(name)
    return None if found is None else bool(found)


def speaks(root, project=None):
    """'yes', 'no' (quiet) or 'unsure' (it prints, and writes nothing shared) for the core in ROOT, in a chat on
    the folder PROJECT."""
    if own_name(root) != NEW_CORE:
        return 'yes'
    settings = _settings(project or os.environ.get('CLAUDE_PROJECT_DIR') or os.getcwd())
    found = _installed(OLD_CORE)
    answer = 'yes' if found is not None else 'unsure'
    for full, copies in (found or {}).items():
        if switched_on(full, copies, settings):
            answer = 'no'
    if _watched(OLD_CORE, settings):
        answer = 'no'
    if answer == 'no' and os.path.abspath(root).startswith(_home('.codex') + os.sep):
        return 'unsure'      # Claude's list says nothing about which core Codex runs
    return answer


def old_synced():
    """True when a claude.ai account's copy of the old core is on record. That does not say that it loads."""
    for path in glob.glob(os.path.join(glob.escape(_home('.claude', 'plugins', 'synced')), '*', 'manifest.json')):
        plugins = _dict(_read(path)).get('plugins')
        if any(_dict(p).get('name') == OLD_CORE for p in (plugins if isinstance(plugins, list) else [])):
            return True
    return False
