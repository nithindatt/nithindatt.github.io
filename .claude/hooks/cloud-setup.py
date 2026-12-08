#!/usr/bin/env python3
# generated from system: edit there
"""Cloud setup hook: in a cloud session, installs the committed git hooks so every commit runs the checks, as on the
laptop. A cloud session starts on a fresh machine where `scripts/install.py` has not run, so without this the secret
scan and the checks would not run at commit there.

It also installs the Playwright command-line tool, pinned, with npm install scripts off, and its Chromium headless
shell, in a detached background process so the session does not wait for it (owner's yes, 2026-09-29; only tools that
work in the cloud are installed there). Its log is kept outside the repository.

Runs at session start, registered in .claude/settings.json (owner's yes, 2026-09-29). Does nothing outside a cloud
session (CLAUDE_CODE_REMOTE is not "true"). Runs scripts/install.py only when the git hooks are missing, keeps its
output in a log file outside the repository, and prints one WARNING line only if the hooks are still missing
afterwards. It prints one WARNING line too when git is older than 2.38, the version the commit check needs to judge
a merge (`git merge-tree --write-tree`), and another when git is missing or its version cannot be read. With git
2.38 or later the check reports an agent's merge for three things: a component item that differs from git's own
merge (and was not a conflict there), a protected file that differs from it without the `Owner-yes:` line, and an
identity file turned to `kind: system`. On an older git it cannot compute that merge, so it reports every merge that
stages a component item or a protected file. The check only reports; it stops nothing.
Standard library only.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

TIMEOUT_SECONDS = 540
PLAYWRIGHT = "@playwright/cli@0.1.21"
GIT_MINIMUM = (2, 38)  # `git merge-tree --write-tree`, which the commit check runs on a merge


def hook_installed(root):
    try:
        found = subprocess.run(["git", "-C", root, "rev-parse", "--git-path", "hooks/pre-commit"],
                               capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    path = found.stdout.strip()
    return found.returncode == 0 and bool(path) and os.path.isfile(os.path.join(root, path))


def git_too_old():
    """The git version when it is older than GIT_MINIMUM, None when git is missing or its version cannot be read, else
    ''. The commit check needs `git merge-tree --write-tree` (git 2.38) to judge a merge; on an older git it reports a
    merge that stages a component item."""
    try:
        out = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"(\d+)\.(\d+)", out)
    if not found:
        return None
    return "" if (int(found.group(1)), int(found.group(2))) >= GIT_MINIMUM else found.group(0)


def install_playwright():
    """Run in the background: the pinned CLI, then its browser (system libraries too, where the session may add them)."""
    npm = shutil.which("npm")
    if not npm:
        print("WARNING: npm is missing, so Playwright CLI was not installed")
        return 1
    if run([npm, "install", "--global", "--ignore-scripts", PLAYWRIGHT]) != 0:
        return 1
    prefix = subprocess.run([npm, "prefix", "--global"], capture_output=True, text=True).stdout.strip()
    cli = shutil.which("playwright-cli") or shutil.which("playwright-cli", path=os.path.join(prefix, "bin"))
    if not cli:
        print("WARNING: playwright-cli is not on the path after its install")
        return 1
    browser = [cli, "install-browser", "chromium", "--only-shell"]
    if run(browser + ["--with-deps"]) != 0 and run(browser) != 0:
        return 1
    print("Playwright CLI ready")
    return 0


def run(step):
    print("$ " + " ".join(step), flush=True)
    try:
        code = subprocess.run(step, timeout=900).returncode
    except (OSError, subprocess.SubprocessError) as err:
        code = f"{type(err).__name__}: {err}"
    if code != 0:
        print(f"WARNING: the step failed ({code})", flush=True)
    return code


def start_playwright():
    if shutil.which("playwright-cli"):
        return
    log = os.path.join(tempfile.gettempdir(), "cloud-setup-playwright.log")
    try:
        with open(log, "w", encoding="utf-8") as out:
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "--playwright"], stdout=out,
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        print(f"Playwright CLI is being installed in the background; log: {log}")
    except OSError:
        print("WARNING: Playwright CLI could not be started installing; run: npm i -g --ignore-scripts " + PLAYWRIGHT)


def main():
    if os.environ.get("CLAUDE_CODE_REMOTE") != "true":
        return 0
    if "--playwright" in sys.argv:
        return install_playwright()
    start_playwright()
    old = git_too_old()
    if old is None:
        print("WARNING: git is missing here or its version could not be read, so the git hooks and the commit check "
              "may not run; use a cloud image with git 2.38 or later")
    elif old:
        print(f"WARNING: git {old} is older than 2.38, so the commit check cannot judge a merge that stages a component "
              f"item; use a cloud image with git 2.38 or later")
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    if hook_installed(root):
        return 0
    log = os.path.join(tempfile.gettempdir(), "cloud-setup-install.log")
    try:
        with open(log, "w", encoding="utf-8") as out:
            subprocess.run([sys.executable, os.path.join(root, "scripts", "install.py")], cwd=root,
                           stdout=out, stderr=subprocess.STDOUT, timeout=TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        pass
    if not hook_installed(root):
        print(f"WARNING: the git hooks could not be installed in this cloud session, so commits are not checked; "
              f"see {log} and run python3 scripts/install.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
