#!/usr/bin/env python3
"""
Run this on YOUR computer. It fetches NSE data (NSE blocks GitHub's servers, but not home connections),
commits the updated data/ folder, and pushes it. The push triggers the site deploy.

  python3 scripts/publish_local.py            # fetch, commit, push
  python3 scripts/publish_local.py --no-push  # fetch and commit only

Requires git and a GitHub login on this computer (for example, `git push` already works in this folder).
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fetch_data  # noqa: E402


def git(*args, check=True):
    # A neutral name/email if git has none configured, so the commit doesn't fail.
    from live_board import git_identity
    env = {**os.environ, **git_identity()}
    return subprocess.run(["git", *args], cwd=ROOT, check=check, text=True,
                          capture_output=True, env=env)


def main():
    push = "--no-push" not in sys.argv
    print("Fetching NSE data...")
    fetch_data.main()

    git("add", "data/")
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        print("No data changes to commit.")
        return
    msg = "Update FII/DII data"
    git("commit", "-m", msg)
    print("Committed:", msg)
    if push:
        git("pull", "--rebase", "-q")
        git("push")
        print("Pushed. The site will redeploy in about a minute.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(exc.stderr or exc, file=sys.stderr)
        sys.exit(1)
