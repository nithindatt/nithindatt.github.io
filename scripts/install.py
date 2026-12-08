#!/usr/bin/env python3
# generated from system: edit there
"""Install script: sets up this clone in any environment (the laptop, in Git Bash on Windows until WSL2 is in use and
inside WSL2 after; a cloud session; later an own server) from the committed files. Safe to run twice: each step checks before it acts.

Steps:
  1. Prove the repository: the clone's root and remote match the identity file .agents/repository.yml.
  2. Check the programs every repository needs: git and Python 3.8 or later.
  3. Install pre-commit at the pinned version, for this user only, if it is missing.
  4. Install the git hooks (pre-commit install) so every commit runs the checks.
  5. Keep LF line endings and allow long paths in this clone (git config --local core.autocrlf false and
     core.longpaths true, so deep paths work on Windows); .gitattributes does the rest.
  6. If npm is present, switch install scripts off (npm config set ignore-scripts true).
  7. Run every check once on every file.
It installs nothing else. Account steps (Bitwarden, two-factor, WSL2, Claude Code) stay in the setup-from-zero
runbook, because they are the owner's. Standard library only.

Usage: python3 scripts/install.py [--check]   (--check reports what would change and changes nothing)
Prints PASS, FAIL or BLOCKED at the end (a --check dry run prints a NOTICE instead, since no check runs).
"""
import os
import re
import shutil
import subprocess
import sys

PRE_COMMIT = "pre-commit==4.6.2"


def run(args, check=True):
    return subprocess.run(args, capture_output=True, text=True, check=check)


def identity():
    values = {}
    if not os.path.exists(".agents/repository.yml"):
        return values
    for line in open(".agents/repository.yml", encoding="utf-8"):
        key, _, value = line.partition(":")
        values[key.strip()] = value.strip()
    return values


def prove():
    values = identity()
    remote = run(["git", "remote", "get-url", "origin"], check=False).stdout.strip()
    expected = values.get("remote", "")
    if expected == "none":
        return run(["git", "remote"]).stdout.strip() == "", "remote: none, and git remote prints nothing"
    if not expected:
        return False, "no identity file .agents/repository.yml, or it has no remote line"
    if not remote or not re.search(r"(^|[/:])" + re.escape(expected) + r"(\.git)?$", remote):
        return False, f"origin is '{remote}', the identity file says '{expected}'"
    return True, f"{values.get('name')} ({values.get('kind')}), remote {expected}"


def main(argv):
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    check_only = "--check" in argv
    root = run(["git", "rev-parse", "--show-toplevel"], check=False).stdout.strip()
    if not root:
        print("BLOCKED: not inside a git clone")
        return 2
    os.chdir(root)
    ok, detail = prove()
    print(("1. Repository proved: " if ok else "1. Repository proof failed: ") + detail)
    if not ok:
        print("BLOCKED")
        return 2
    if sys.version_info < (3, 8) or not shutil.which("git"):
        print("2. BLOCKED: needs git and Python 3.8 or later")
        return 2
    print("2. git and Python 3 present")
    pre_commit = [sys.executable, "-m", "pre_commit"]
    have = run(pre_commit + ["--version"], check=False).returncode == 0
    if not have and shutil.which("pre-commit"):
        pre_commit, have = ["pre-commit"], True
    if have:
        print("3. pre-commit present: " + run(pre_commit + ["--version"]).stdout.strip())
    elif check_only:
        print(f"3. would install {PRE_COMMIT}")
    else:
        attempts = [[sys.executable, "-m", "pip", "install", "--user", PRE_COMMIT]]
        if shutil.which("pipx"):
            attempts.insert(0, ["pipx", "install", PRE_COMMIT])
        for attempt in attempts:
            if run(attempt, check=False).returncode == 0:
                break
        else:
            print(f"3. BLOCKED: could not install {PRE_COMMIT}. On Ubuntu: sudo apt install pipx; on Windows: "
                  f"python -m pip install --user {PRE_COMMIT}. Then run this again")
            return 2
        pre_commit = ["pre-commit"] if attempt[0] == "pipx" else pre_commit
        if attempt[0] == "pipx" and not shutil.which("pre-commit"):
            print("3. BLOCKED: pre-commit installed by pipx but not on PATH. Run: pipx ensurepath, then open a new shell")
            return 2
        have = True
        print(f"3. installed {PRE_COMMIT}")
    hook = run(["git", "rev-parse", "--git-path", "hooks/pre-commit"]).stdout.strip()
    msg_hook = run(["git", "rev-parse", "--git-path", "hooks/commit-msg"]).stdout.strip()
    if all(os.path.exists(h) and "pre-commit" in open(h, encoding="utf-8", errors="replace").read()
           for h in (hook, msg_hook)):
        print("4. git hooks already installed")
    elif check_only:
        print("4. would run: pre-commit install")
    else:
        if run(pre_commit + ["install"], check=False).returncode:
            print("4. BLOCKED: pre-commit install failed; run it by hand to see why")
            return 2
        print("4. git hooks installed")
    wanted = {"core.autocrlf": "false", "core.longpaths": "true"}
    missing = {k: v for k, v in wanted.items()
               if run(["git", "config", "--local", k], check=False).stdout.strip() != v}
    if not missing:
        print("5. line endings kept LF and long paths allowed (already set)")
    elif check_only:
        print("5. would run: " + "; ".join(f"git config --local {k} {v}" for k, v in missing.items()))
    else:
        for key, value in missing.items():
            run(["git", "config", "--local", key, value])
        print("5. set in this clone: " + ", ".join(f"{k} {v}" for k, v in missing.items()))
    npm = shutil.which("npm")  # the full path: on Windows npm is npm.cmd
    if npm:
        current = run([npm, "config", "get", "ignore-scripts"], check=False).stdout.strip()
        if current == "true":
            print("6. npm install scripts already off")
        elif check_only:
            print("6. would run: npm config set ignore-scripts true")
        else:
            run([npm, "config", "set", "ignore-scripts", "true"])
            print("6. npm install scripts switched off")
    else:
        print("6. npm not present: nothing to switch off")
    if check_only or not have:
        print("7. checks not run" + (" (--check)" if check_only else ": pre-commit missing"))
        print("NOTICE: dry run, nothing changed and no check ran" if check_only else "BLOCKED")
        return 0 if check_only else 2
    result = run(pre_commit + ["run", "--all-files"], check=False)
    print("7. checks: " + ("all passed" if result.returncode == 0 else "failures below"))
    if result.returncode:
        print(result.stdout[-4000:])
        print("FAIL")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
