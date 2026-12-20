#!/usr/bin/env python3
"""Preview/init a docs repository or inspect one source revision. Python 3.9+."""

import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys


def git(root, *args, allow=(0,)):
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    proc = subprocess.run(["git", "--literal-pathspecs", "-C", str(root), *args],
                          capture_output=True, env=env)
    if proc.returncode not in allow:
        raise ValueError(proc.stderr.decode("utf-8", "replace").strip()
                         or f"git {args[0]} failed ({proc.returncode})")
    return proc


def directory(value):
    return Path(value).expanduser().resolve()


def require_root(root):
    result = git(root, "rev-parse", "--show-toplevel")
    top = Path(os.fsdecode(result.stdout.rstrip(b"\r\n"))).resolve()
    if not root.samefile(top):
        raise ValueError(f"Use the repository root, not a subdirectory of {top}")


def plan_init(args):
    root = directory(args.root)
    if root == Path.home().resolve() or root == root.parent:
        raise ValueError("Use a dedicated directory for documentation")
    if root.exists() and not root.is_dir():
        raise ValueError("Target is not a directory")
    existing = os.path.lexists(root / ".git")
    if existing:
        require_root(root)
    else:
        # Also detect Git ancestors across mount points and broken worktrees.
        for parent in (root, *root.parents):
            if os.path.lexists(parent / ".git"):
                raise ValueError(f"Refusing nested repository under {parent}")
            if (parent / "HEAD").is_file() and (parent / "objects").is_dir():
                raise ValueError(f"Possible bare repository at {parent}")
    populated = root.is_dir() and any(p.name != ".git" for p in root.iterdir())
    ignore = root / ".gitignore"
    if ignore.is_symlink() or (ignore.exists() and not ignore.is_file()):
        raise ValueError("Expected a regular .gitignore file")
    before = ignore.read_bytes() if ignore.exists() else b""
    patterns = Path(__file__).resolve().parents[1] / "assets" / "gitignore"
    current = before.decode("utf-8-sig").splitlines()
    missing = [line for line in patterns.read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#") and line not in current]
    result = dict(root=str(root), mode="apply" if args.apply else "preview",
                  existing_repo=existing, populated=populated, add_ignore=missing)
    if args.apply:
        if not existing:
            root.mkdir(parents=True, exist_ok=True)
            git(root, "init", "-q")
            require_root(root)
        if missing:
            prefix = b"\n" if before and not before.endswith(b"\n") else b""
            header = [] if "# rsi-docs defaults" in current else ["# rsi-docs defaults"]
            with ignore.open("ab") as output:
                output.write(prefix + ("\n".join(header + missing) + "\n").encode("utf-8"))
    return result, 0


def paths_from(proc):
    return [os.fsdecode(p) for p in proc.stdout.split(b"\0") if p]


def inspect_source(args):
    root = directory(args.repo)
    require_root(root)
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", args.commit):
        raise ValueError("Use a commit ID (at least 7 hexadecimal digits)")
    paths = []
    for raw in args.paths:
        part = PureWindowsPath(raw)
        if not raw or part.anchor or ".." in part.parts or "\\" in raw:
            raise ValueError("Use repository-relative paths with / separators")
        paths.append(raw.rstrip("/"))

    def revision(name):
        return git(root, "rev-parse", "--verify", name + "^{commit}").stdout.decode().strip()

    base, head = revision(args.commit), revision("HEAD")
    branch = git(root, "symbolic-ref", "-q", "--short", "HEAD",
                 allow=(0, 1)).stdout.decode("utf-8", "replace").strip() or None
    missing = [p for p in paths if p != "." and
               not git(root, "ls-tree", "-z", "--name-only", base, "--", p).stdout]
    if missing:
        raise ValueError(f"Paths absent at recorded commit: {missing}")

    def diff(*versions):
        return paths_from(git(root, "diff", "--no-ext-diff", "--no-textconv",
                              "--no-renames", "--name-only", "-z", *versions, "--", *paths))

    changes = dict(committed=diff(base, head), staged=diff("--cached", head),
                   unstaged=diff(), untracked=paths_from(git(
                       root, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths)))
    ancestor = git(root, "merge-base", "--is-ancestor", base, head, allow=(0, 1)).returncode == 0
    review = (not ancestor or
              (args.branch is not None and branch != args.branch) or any(changes.values()))
    result = dict(status="review" if review else "no-diff", repo=str(root), paths=paths,
                  recorded=base, head=head, recorded_branch=args.branch, branch=branch,
                  ancestor=ancestor, **changes)
    return result, 1 if review else 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Preview or create a dedicated documentation repository")
    init.add_argument("root", nargs="?", default=os.environ.get("SOFTWARE_DOCS_ROOT") or "~/docs",
                      help="Docs directory (default: SOFTWARE_DOCS_ROOT or ~/docs)")
    init.add_argument("--apply", action="store_true", help="Create repo if absent and append missing ignore rules")
    check = commands.add_parser("check", help="Compare one source with the recorded commit, without changing it")
    check.add_argument("repo", help="Local checkout root")
    check.add_argument("commit", help="Recorded commit ID")
    check.add_argument("--branch", help="Recorded branch name")
    check.add_argument("--path", action="append", dest="paths", default=[],
                       help="Repeat for each literal repository-relative path (default: whole repo)")
    args = cli.parse_args()
    try:
        result, code = plan_init(args) if args.command == "init" else inspect_source(args)
    except (OSError, ValueError) as exc:
        result, code = {"status": "unavailable", "error": str(exc)}, 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
