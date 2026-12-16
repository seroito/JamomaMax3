#!/usr/bin/env python3
"""Check GitHub Actions workflows for mistakes that fail silently (found 2026-12-11: the vcpkg binary
cache was never saved and its key lacked the image version, and every run still went green; 2026-12-13: a
package check in the middle of a Windows step failed and the run still went green).

Usage:  check_workflow.py WORKFLOW.yml...
        check_workflow.py --self-test

Reported (exit status 1):
  CACHE-PATH  an actions/cache path with "." or ".." segments: the save step only warns ("Relative pathing
              '.' and '..' is not allowed") and stores nothing
  ENV         ${{ env.X }} for an X the workflow never sets (env: of workflow, job or step, or a line
              "X=..." written to GITHUB_ENV): the runner's own variables (e.g. ImageVersion) are not in the
              env context, so the expression is empty
  PWSH-EXIT   a step that can run on Windows in PowerShell (shell pwsh/powershell, or no shell: Windows' default)
              with more than one command, without $PSNativeCommandUseErrorActionPreference = $true: PowerShell
              goes on after a failing program and only the LAST command's exit code decides the step (the
              Jamoma057 package checks, 2026-12-13); use shell: bash (-e: stops at the first failure) or set it
  WIN-PRINT   a step that can run on Windows starts one of the project's Python scripts that does not call
              sys.stdout.reconfigure(errors='replace'): its console cannot show every character, and printing a file
              name such as jcom.filter≈ ends the script with a UnicodeEncodeError (route_cords.py, 2026-12-16)
"""
import os
import re
import sys

import yaml


def walk(node, found):
    """Collect env keys and GITHUB_ENV writes anywhere in the workflow."""
    if isinstance(node, dict):
        env = node.get('env')
        if isinstance(env, dict):
            found.update(env)
        run = node.get('run')
        if isinstance(run, str):
            for line in run.splitlines():
                if 'GITHUB_ENV' in line:
                    m = re.search(r'["\']?([A-Za-z_][A-Za-z0-9_]*)=', line)
                    if m:
                        found.add(m.group(1))
        for v in node.values():
            walk(v, found)
    elif isinstance(node, list):
        for v in node:
            walk(v, found)


def steps(doc):
    for job in (doc.get('jobs') or {}).values():
        for step in job.get('steps') or []:
            yield step


NATIVE_ERRORS = '$PSNativeCommandUseErrorActionPreference = $true'


def commands(run):
    """The commands of a run block: non-empty lines that are not comments and do not continue the line before."""
    n, cont = 0, False
    for line in run.splitlines():
        t = line.strip()
        if t and not t.startswith('#') and not cont:
            n += 1
        cont = t.endswith(('`', '\\', '|', '{', '(')) if t else cont
    return n


def windows_steps(doc):
    """(step, its commands, its shell) of every run: step that can run on Windows."""
    shell_default = ((doc.get('defaults') or {}).get('run') or {}).get('shell')
    for name, job in (doc.get('jobs') or {}).items():
        runs_on = str(job.get('runs-on', ''))
        matrix = str((job.get('strategy') or {}).get('matrix', ''))
        if 'windows' not in (runs_on + (matrix if '${{' in runs_on else '')).lower():
            continue
        job_shell = ((job.get('defaults') or {}).get('run') or {}).get('shell') or shell_default
        for step in job.get('steps') or []:
            run = step.get('run')
            cond = str(step.get('if', ''))
            if not isinstance(run, str) or re.search(r"runner\.os\s*==\s*'(Linux|macOS)'", cond):
                continue
            yield step, run, str(step.get('shell') or job_shell or 'pwsh')


def pwsh_problems(doc):
    out = []
    for step, run, shell in windows_steps(doc):
        if shell.split()[0] in ('pwsh', 'powershell') and commands(run) > 1 and NATIVE_ERRORS not in run:
            out.append(f'PWSH-EXIT   step "{step.get("name", run.splitlines()[0])}": {commands(run)} commands in '
                       f'PowerShell, only the last one\'s exit code counts (shell: bash, or {NATIVE_ERRORS})')
    return out


def print_problems(doc, source):
    """source(path) = the text of a script of the project, or None"""
    out = []
    names = {m for _, run, _ in windows_steps(doc) for m in re.findall(r'\bpython3?(?:\.exe)?\s+(?:-\w+\s+)*([\w./\\-]+\.py)\b', run)}
    for name in sorted(names):
        code = source(name.replace('\\', '/'))
        if code is not None and 'sys.stdout.reconfigure(' not in code:
            out.append(f"WIN-PRINT   {name}: no sys.stdout.reconfigure(errors='replace')")
    return out


def script(workflow, name):
    path = os.path.join(os.path.dirname(os.path.abspath(workflow)), '..', '..', name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        return f.read()


def check(path):
    text = open(path, encoding='utf-8').read()
    return check_text(text, path)


def check_text(text, path):
    doc = yaml.safe_load(text)
    problems = pwsh_problems(doc) + print_problems(doc, lambda name: script(path, name))
    for step in steps(doc):
        if str(step.get('uses', '')).startswith('actions/cache'):
            for p in str((step.get('with') or {}).get('path', '')).splitlines():
                if any(seg in ('.', '..') for seg in re.split(r'[\\/]', p.strip())):
                    problems.append(f'CACHE-PATH  {p.strip()}')
    defined = set()
    walk(doc, defined)
    for name in sorted(set(re.findall(r'\$\{\{[^}]*?\benv\.([A-Za-z_][A-Za-z0-9_]*)', text))):
        if name not in defined:
            problems.append(f'ENV         env.{name} is never set by the workflow')
    for p in problems:
        print(f'{path}: {p}')
    return len(problems)


SELF_TEST = """
jobs:
  build:
    strategy:
      matrix:
        os: [windows-latest, ubuntu-latest]
    runs-on: ${{ matrix.os }}
    steps:
      - name: Package checks (Windows), PowerShell by default
        if: runner.os == 'Windows'
        run: |
          python -I a.py
          python -I b.py
      - name: Linux only
        if: runner.os == 'Linux'
        run: |
          a
          b
      - name: bash
        if: runner.os == 'Windows'
        shell: bash
        run: |
          a
          b
      - name: pwsh with native errors
        shell: pwsh
        run: |
          $PSNativeCommandUseErrorActionPreference = $true
          a
          b
      - name: one command over two lines
        shell: pwsh
        run: |
          cmake -S . `
            -B build
"""


def self_test():
    found = pwsh_problems(yaml.safe_load(SELF_TEST))
    ok = len(found) == 1 and 'Package checks' in found[0]
    print(f'self-test: {len(found)} PWSH-EXIT found (expected 1): {"ok" if ok else "FAILED"}')
    code = {'a.py': 'print(name)', 'b.py': "sys.stdout.reconfigure(errors='replace')"}
    prints = print_problems(yaml.safe_load(SELF_TEST), code.get)
    good = len(prints) == 1 and 'a.py' in prints[0]
    print(f'self-test: {len(prints)} WIN-PRINT found (expected 1): {"ok" if good else "FAILED"}')
    ok = ok and good
    return 0 if ok else 1


def main():
    if sys.argv[1:] == ['--self-test']:
        return self_test()
    if len(sys.argv) < 2 or any(a.startswith('-') for a in sys.argv[1:]):
        print(__doc__)
        return 2
    n = sum(check(p) for p in sys.argv[1:])
    print(f'{n} problem(s)')
    return 1 if n else 0


if __name__ == '__main__':
    sys.exit(main())
