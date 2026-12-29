# ddiff

**What a Python change does to behaviour, not just to text.** `git diff` shows which lines changed. ddiff
shows which functions now *compute something different*, and stays quiet about renames, reformatting,
extracted helpers and other restructuring.

```
$ ddiff git
== shop.py (modified)
   total: values changed
       what it returns changed: now also uses `operator -`; no longer uses `operator +`
```

## Install

```
pip install .            # from this folder; gives the `ddiff` command (Python 3.9+, no dependencies)
```

## Three ways to use it

**1. Review a branch or a pull request**

```
ddiff git                              # your branch (incl. uncommitted edits) vs where it split off main
ddiff git --base main --head HEAD      # two revisions
ddiff git --format markdown            # a summary ready to paste into a pull-request comment
ddiff old.py new.py                    # two files
```

It reports at the *public* level by default: which public functions or methods behave differently, and through
which private helper. A private change that cancels out (a field renamed consistently, code moved between
helpers) is not reported. Per-function details, showing where each change was made, are included as well.

**2. Guard an edit (for coding agents, or yourself)**

```
ddiff guard --allow parse_date          # "I only meant to change parse_date"
```

Checks your uncommitted edit against HEAD. Passes if behaviour changed only in the allowed functions (new
functions and pure restructuring are fine); fails with exit code 1 and names every other function that now
computes something different, plus module-level changes (imports, constants). Names can be `func`,
`Class.method`, `path/file.py::func`, with `*` globs. Add `--format json` for machine-readable output.

Tell your coding agent: *"After every edit, run `ddiff guard --allow <the functions you meant to change>`.
If it fails, either undo the unintended change or explain why it was intended."*

**3. In GitHub, on every pull request**

Copy `examples/ddiff-workflow.yml` into `.github/workflows/` (and point it at wherever you publish this
repository). It posts the summary as a comment and keeps it updated.

## What it can and cannot see

ddiff reads the code; it does not run it. It compares, for every function, what each output (return value,
raised exception, arguments passed to calls, stored attributes, default values) is computed from, and which
paths can run. It cannot see:
- a swapped order of operands (`a / b` vs `b / a`) or of tuple elements;
- changes in other files that a function calls into;
- behaviour that depends on runtime values (it does not know what `x` is).

## How well it works (measured, December 2026)

**As a pull-request reviewer**, run end to end (`ddiff git`) on 299 real merged "refactor"/"cleanup" pull
requests from 30 popular Python projects (pandas, pytest, transformers, pydantic, airflow, requests, ...):
- finished on all 299, never crashed; median 0.5 s per pull request, 90% under 4.4 s, slowest 121 s;
- 5 of 934 files could not be parsed (newer Python syntax than the Python running ddiff) and were reported as such;
- visible part of the comment: median 20 lines (90% under 66); per-function details are collapsed underneath;
- it said "no public behaviour change" for 6 pull requests; every one checked by hand was right (a loop turned
  into a comprehension, an `else: if` flattened into `elif`, an import cleanup, a comment change). Most "refactor"
  pull requests do change what some public function computes, and ddiff reports those.

**As an agent's refactor guard**, on 200 real bug fixes from BugsInPy used as the "intended edit":
- the intended edit alone passes 190 of 200 (95%); 9 of the 10 failures are fixes that really change
  module-level code (a constant or class attribute: allow it with `--allow-module`), 1 file was too large to
  check within the time limit;
- the intended edit plus a harmless refactor of another function passes 198 of 199;
- the intended edit plus an accidental change in another function: 890 of 941 accidents caught (95%), with the
  accidentally changed function named 93% of the time. By kind: deleted call 100%, flipped comparison 98%,
  dropped `not` 95%, changed string 94%, `and`/`or` swapped 90%, changed number 89%;
- median 0.4 s per check.

**On known bugs**: it flags 440 of 469 bug-introducing edits in BugsInPy (94%), with about 0.2% false alarms on
harmless function-level rewrites, and false alarms in 16 of 242 files carrying harmless module-level refactors
(renamed private fields and functions, extracted helpers).

Treat its output as a list of things to look at, not as a verdict.
