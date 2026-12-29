"""Reading changed Python files out of a git repository."""
import os
import subprocess


class GitError(Exception):
    pass


def git(repo, *args, binary=False):
    p = subprocess.run(['git', '-C', repo, *args], capture_output=True, text=not binary)
    if p.returncode != 0:
        err = p.stderr if isinstance(p.stderr, str) else p.stderr.decode(errors='replace')
        raise GitError(f'git {" ".join(args)}: {err.strip()[:300]}')
    return p.stdout


def root(path='.'):
    return git(path, 'rev-parse', '--show-toplevel').strip()


def default_base(repo):
    """where this branch split off the main line: merge-base with origin/HEAD, origin/main, main or master"""
    for ref in ('origin/HEAD', 'origin/main', 'origin/master', 'main', 'master'):
        try:
            if git(repo, 'rev-parse', '-q', '--verify', ref).strip():
                mb = git(repo, 'merge-base', 'HEAD', ref).strip()
                if mb and mb != git(repo, 'rev-parse', 'HEAD').strip(): return mb
        except GitError:
            continue
    return 'HEAD~1'


def read(repo, rev, path):
    """file contents at a revision (rev None = the working tree); None if it does not exist there"""
    if rev is None:
        p = os.path.join(repo, path)
        return open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else None
    try:
        return git(repo, 'show', f'{rev}:{path}', binary=True).decode('utf-8', errors='replace')
    except GitError:
        return None


def changed_python_files(repo, base, head=None):
    """[(status, old_path, new_path)] for .py files changed between base and head (head None = working tree).
    status: modified | added | deleted | renamed"""
    args = ['diff', '--name-status', '-M', base] + ([head] if head else []) + ['--', '*.py']
    out = []
    for line in git(repo, *args).splitlines():
        parts = line.split('\t')
        code = parts[0][:1]
        if code == 'M': out.append(('modified', parts[1], parts[1]))
        elif code == 'A': out.append(('added', None, parts[1]))
        elif code == 'D': out.append(('deleted', parts[1], None))
        elif code == 'R': out.append(('renamed', parts[1], parts[2]))
    if head is None:                                        # new files not yet added to git
        for p in git(repo, 'ls-files', '--others', '--exclude-standard', '--', '*.py').splitlines():
            out.append(('added', None, p))
    return out
