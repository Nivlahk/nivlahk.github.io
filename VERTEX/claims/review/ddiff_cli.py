"""ddiff command line.

  ddiff OLD.py NEW.py                      compare two files
  ddiff git [--base REF] [--head REF]      compare Python files changed between two revisions
                                           (default: where this branch split off main, against your working tree)
  ddiff guard --allow NAMES [--base REF]   check your uncommitted edit changed behaviour only in NAMES

Common options: --view public|function|both   --format text|markdown|json   --timeout SECONDS
"""
import argparse
import os
import sys

from . import __version__, analyze, gitio, guard, report


def _files_mode(a):
    old = open(a.old, encoding='utf-8', errors='replace').read()
    new = open(a.new, encoding='utf-8', errors='replace').read()
    fr = analyze.analyse_pair(a.new, 'modified', old, new, a.view, a.timeout)
    return {'view': a.view, 'files': [fr]}


def _git_mode(a):
    repo = gitio.root(a.repo)
    base = a.base or gitio.default_base(repo)
    files = []
    for status, op, np in gitio.changed_python_files(repo, base, a.head):
        old = gitio.read(repo, base, op) if op else None
        new = gitio.read(repo, a.head, np) if np else None
        if a.include_tests is False and _is_test(np or op): continue
        files.append(analyze.analyse_pair(np or op, status, old, new, a.view, a.timeout))
    return {'view': a.view, 'base': base, 'head': a.head or 'working tree', 'files': files}


def _is_test(p):
    b = os.path.basename(p)
    return b.startswith('test_') or b.endswith('_test.py') or b == 'conftest.py' or '/tests/' in f'/{p}' or '/test/' in f'/{p}'


def _emit(result, fmt):
    if fmt == 'json': print(report.to_json(result))
    elif fmt == 'markdown': print(report.markdown(result))
    else: print(report.text(result))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in ('git', 'guard', 'diff', '-h', '--help', '--version') and len(argv) >= 2 and not argv[0].startswith('-'):
        argv = ['diff'] + argv
    p = argparse.ArgumentParser(prog='ddiff', description='What a Python change does to behaviour, not just to text.')
    p.add_argument('--version', action='version', version=f'ddiff {__version__}')
    sub = p.add_subparsers(dest='cmd')

    def common(sp, view='both'):
        sp.add_argument('--view', choices=['public', 'function', 'both'], default=view)
        sp.add_argument('--format', choices=['text', 'markdown', 'json'], default='text')
        sp.add_argument('--timeout', type=int, default=60, help='seconds per file before falling back (default 60)')

    d = sub.add_parser('diff', help='compare two files'); d.add_argument('old'); d.add_argument('new'); common(d)
    g = sub.add_parser('git', help='compare Python files between two git revisions')
    g.add_argument('--base', help='base revision (default: where this branch split off main)')
    g.add_argument('--head', help='head revision (default: the working tree)')
    g.add_argument('--repo', default='.')
    g.add_argument('--include-tests', action='store_true', default=False, help='also analyse test files')
    g.add_argument('--fail-on-change', action='store_true', help='exit 1 if any public behaviour changed')
    common(g)
    gd = sub.add_parser('guard', help='check an edit changed behaviour only in the allowed functions')
    gd.add_argument('--allow', default='', help='comma-separated names: func, Class.method, path.py::func, globs ok')
    gd.add_argument('--allow-module', action='store_true', help='allow module-level changes (imports, constants)')
    gd.add_argument('--base', default='HEAD', help='compare against this revision (default HEAD)')
    gd.add_argument('--head', help='head revision (default: the working tree)')
    gd.add_argument('--repo', default='.')
    gd.add_argument('--format', choices=['text', 'json'], default='text')
    gd.add_argument('--timeout', type=int, default=60)

    a = p.parse_args(argv)
    try:
        if a.cmd == 'diff':
            _emit(_files_mode(a), a.format); return 0
        if a.cmd == 'git':
            r = _git_mode(a); _emit(r, a.format)
            if a.fail_on_change and any(f.get('public') and f['public']['items'] for f in r['files']): return 1
            return 0
        if a.cmd == 'guard':
            repo = gitio.root(a.repo)
            pairs = []
            for status, op, np in gitio.changed_python_files(repo, a.base, a.head):
                pairs.append((np or op, status, gitio.read(repo, a.base, op) if op else None,
                              gitio.read(repo, a.head, np) if np else None))
            allow = [x.strip() for x in a.allow.split(',') if x.strip()]
            r = guard.check(pairs, allow, a.allow_module, a.timeout)
            print(report.to_json(r) if a.format == 'json' else guard.text(r))
            return 0 if r['ok'] else 1
    except gitio.GitError as e:
        print(f'ddiff: {e}', file=sys.stderr); return 2
    except FileNotFoundError as e:
        print(f'ddiff: {e}', file=sys.stderr); return 2
    p.print_help(); return 2


if __name__ == '__main__':
    sys.exit(main())
