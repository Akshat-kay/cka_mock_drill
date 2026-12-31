"""Virtual files, pane state and line-mode editing. Never open a host file."""
import posixpath
import re

from .engine import DrillError

MAX_FILE = 65536


def setup(s, sc, number):
    root = f'/course/{number}'
    s['root'] = root
    s['files'] = {root + '/' + k: v for k, v in sc.get('files', {}).items()}
    s['files'][root + '/question.txt'] = sc['brief'] + '\n'
    s['panes'] = {}
    s['active'] = None
    s['cwd'] = root
    s['events'] = []


def location(s):
    return s['panes'][s['active']] if s.get('active') else s


def path(s, name):
    result = posixpath.normpath(posixpath.join(location(s)['cwd'], name))
    root = s['root']
    if not re.fullmatch(r'[a-zA-Z0-9_./-]{1,180}', name):
        raise DrillError('Use letters, digits, slash, period, underscore or hyphen')
    if '..' in name.split('/') or not (
            result == root or posixpath.dirname(result) == root):
        raise DrillError(f'Virtual files are limited to {root}')
    return result


def read(s, name):
    p = path(s, name)
    if p not in s['files']:
        raise DrillError('No virtual file ' + p)
    return s['files'][p]


def writable(s, name):
    p = path(s, name)
    if p == s['root'] or p.endswith('/question.txt'):
        raise DrillError('This path is read-only')
    if len(s['files']) >= 32 and p not in s['files']:
        raise DrillError('Limit of 32 virtual files per question')
    return p


def write(s, name, text):
    p = writable(s, name)
    if len(text) > MAX_FILE or any(ord(c) < 32 and c not in '\n\t' for c in text):
        raise DrillError('Use plain text up to 64 KiB')
    s['files'][p] = text


def tmux(s, args):
    sessions = s['panes']
    op, *flags = args or ['new']
    current = s['active']
    if op in ('ls', 'list-sessions') and not flags:
        return '\n'.join(f"{name}: 1 window, {v['count']} panes" +
                         (' (attached)' if current == name else '')
                         for name, v in sessions.items()) or 'no sessions'
    if op in ('new', 'new-session', 'attach', 'attach-session', 'a'):
        create = op.startswith('new')
        if not flags:
            name = str(len(sessions)) if create else next(reversed(sessions), None)
        elif len(flags) == 2 and flags[0] == ('-s' if create else '-t'):
            name = flags[1]
        else:
            raise DrillError('tmux new -s NAME | tmux attach -t NAME')
        if not name or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', name):
            raise DrillError('Specify an existing session or a valid name')
        if create:
            if name in sessions or len(sessions) >= 8:
                raise DrillError('Duplicate name or session limit reached')
            sessions[name] = {'count': 1, 'index': 0, 'cwd': s['root']}
        if name not in sessions:
            raise DrillError('No such session')
        s['active'] = name
        return 'Attached to ' + name + ' (simulated)'
    if not current:
        raise DrillError('Start a session with tmux new -s work')
    v = sessions[current]
    if op in ('detach', 'detach-client') and not flags:
        s['active'] = None
        return 'Detached from ' + current
    if op in ('split-window', 'splitw') and flags in ([], ['-h'], ['-v']):
        if v['count'] >= 8:
            raise DrillError('Pane limit reached')
        v['index'] = v['count']
        v['count'] += 1
    elif op == 'select-pane' and len(flags) == 2 and flags[0] == '-t':
        if flags[1] not in map(str, range(v['count'])):
            raise DrillError('No such pane')
        v['index'] = int(flags[1])
    elif op != 'list-panes' or flags:
        raise DrillError('Use tmux ls, split-window, list-panes, select-pane -t N or detach')
    return '\n'.join(f"{n}: shell" + (' (active)' if n == v['index'] else '')
                     for n in range(v['count']))


def tools(s, tokens):
    name, *args = tokens
    if name in ('vi', 'vim'):
        return edit(s, args)
    if name == 'tmux':
        return tmux(s, args)
    if name == 'ps' and args in ([], ['aux'], ['-aux'], ['-ef'], ['-e'], ['-A']):
        rows = ['PID   COMMAND (simulated)', '1     init', '10    kubedrill shell']
        pid = 11
        for session, info in s['panes'].items():
            rows.append(f'{pid:<6}tmux {session}')
            pid += 1
            for n in range(info['count']):
                rows.append(f'{pid:<6}shell {session}:{n}')
                pid += 1
        return '\n'.join(rows + [f'{pid:<6}ps'])
    if name == 'pwd' and not args:
        return location(s)['cwd']
    if name == 'cd' and len(args) <= 1 and (not args or path(s, args[0]) == s['root']):
        location(s)['cwd'] = s['root']
        return ''
    if name == 'ls':
        paths = [x for x in args if x not in ('-l', '-a', '-la', '-al')]
        if not paths or len(paths) == 1 and path(s, paths[0]) == s['root']:
            return '\n'.join(sorted(posixpath.basename(p) for p in s['files']))
    if name == 'cat' and len(args) == 1:
        return read(s, args[0]).removesuffix('\n')
    if name == 'echo':
        return ' '.join(args)
    raise DrillError('Unsupported simulation command. Type help for examples.')


def edit(s, args, ask=None, display=print):
    """Tiny vi command subset. No shell escapes, regex evaluation or native editor."""
    scripted = []
    while len(args) >= 2 and args[0] == '-c':
        scripted.append(args[1])
        args = args[2:]
    if len(args) != 1 or args[0].startswith('-'):
        raise DrillError('Use vi FILE or vim -c COMMAND -c wq FILE')
    filename = writable(s, args[0])
    original = s['files'].get(filename, '')
    lines = original.splitlines()
    cursor = 0
    dirty = False
    if ask is None and not scripted:
        raise DrillError('Open vi inside shell, or use vi -c COMMAND -c wq FILE')
    if ask:
        display(f'{filename} | Line vi: i, o, cc, dd, N, gg, G, p, :%s/old/new/g, :wq, :q!')
        display('Finish inserted lines with Esc or a single dot on its own line, then Enter.')
    redraw = True
    while True:
        if scripted:
            command = scripted.pop(0)
        elif ask:
            if redraw:
                display('\n'.join(f"{'>' if i == cursor else ' '} {i+1:3}  {line}"
                                  for i, line in enumerate(lines)) or '[empty]')
            command = ask('vi> ').strip()
        else:
            raise DrillError('Finish scripted edits with -c wq')
        redraw = True
        cmd = command.removeprefix(':')
        if cmd in ('wq', 'x', 'w', 'q', 'q!'):
            if cmd == 'q' and dirty:
                if not ask:
                    raise DrillError('Unsaved changes')
                display('Unsaved changes. Use :wq to save or :q! to discard.')
                redraw = False
                continue
            if cmd in ('w', 'wq', 'x'):
                saved = '\n'.join(lines) + ('\n' if lines else '')
                write(s, filename, saved)
                dirty = False
                if ask:
                    display(f'{filename} written')
                if cmd == 'w':
                    continue
            return f'{filename} written' if not ask else 'Editor closed'
        if cmd in ('gg', 'G') or cmd.isdecimal() and len(cmd) < 7:
            cursor = 0 if cmd == 'gg' else len(lines)-1 if cmd == 'G' else int(cmd)-1
        elif cmd in ('j', 'k'):
            cursor += 1 if cmd == 'j' else -1
        elif cmd == 'dd' and lines:
            lines.pop(cursor)
            dirty = True
        elif cmd in ('i', 'a', 'o', 'O', 'cc') and ask:
            at = cursor + int(cmd in ('a', 'o') and bool(lines))
            added = []
            remaining = MAX_FILE - len('\n'.join(lines))
            while True:
                line = ask('insert> ')
                if line in ('.', 'Esc', 'ESC', '<Esc>', '\x1b'):
                    break
                remaining -= len(line) + 1
                if remaining < 0:
                    raise DrillError('Virtual file too large')
                added.append(line)
            lines[at:at + int(cmd == 'cc')] = added
            cursor = at + len(added) - 1
            dirty = True
        elif cmd in ('p', 'set nu', 'set number', '%p'):
            pass
        elif (match := re.fullmatch(r'(%?)s([/|#])(.+?)\2(.*?)\2([gp]*)', cmd)):
            whole, _, old, new, flags = match.groups()
            targets = range(len(lines)) if whole else [cursor] if lines else []
            if not any(old in lines[i] for i in targets):
                if not ask:
                    raise DrillError('Pattern not found')
                display('Pattern not found')
                continue
            size = sum(len(line)+1 for line in lines)
            for i in targets:
                size += (len(new)-len(old)) * (lines[i].count(old) if 'g' in flags else int(old in lines[i]))
                if size > MAX_FILE:
                    raise DrillError('Virtual file too large')
                lines[i] = lines[i].replace(old, new, -1 if 'g' in flags else 1)
            dirty = True
        elif ask:
            display('Use i, o, cc, dd, a line number, :%s/old/new/g, :wq or :q!')
            redraw = False
        else:
            raise DrillError('Unsupported vi command')
        cursor = max(0, min(cursor, len(lines)-1))
