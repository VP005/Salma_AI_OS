from pathlib import Path
import shutil
import subprocess

PROTECTED_BRANCHES = {"main", "master"}

def find_git() -> str | None:
    return shutil.which("git")

def _run_git(repo_dir: str, args: list[str], timeout: int = 30) -> dict:
    git_exe = find_git()
    if not git_exe:
        return {"ok": False, "reason": "git_not_found"}
    repo = Path(repo_dir)
    if not (repo / ".git").exists():
        return {"ok": False, "reason": "not_a_git_repo", "repo": str(repo)}
    proc = subprocess.run(
        [git_exe, "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": (proc.stdout or "").strip(),
        "stderr": (proc.stderr or "").strip(),
    }

def git_status(repo_dir: str) -> dict:
    branch = _run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
    status = _run_git(repo_dir, ["status", "--short"])
    remote = _run_git(repo_dir, ["remote", "-v"])
    return {
        "ok": branch["ok"] and status["ok"],
        "branch": branch.get("stdout", ""),
        "changes": status.get("stdout", "").splitlines() if status.get("stdout") else [],
        "remotes": remote.get("stdout", "").splitlines() if remote.get("stdout") else [],
        "errors": [e for e in (branch.get("stderr"), status.get("stderr")) if e],
    }

def git_pull_safe(repo_dir: str, remote: str = "origin", branch: str = "", dry_run: bool = True) -> dict:
    info = git_status(repo_dir)
    if not info["ok"]:
        return info
    target_branch = branch or info["branch"]
    args = ["pull", "--ff-only", remote, target_branch]
    if dry_run:
        return {"ok": True, "dry_run": True, "command": ["git", *args]}
    return _run_git(repo_dir, args, timeout=60)

def git_push_safe(
    repo_dir: str,
    remote: str = "origin",
    branch: str = "",
    commit_message: str = "",
    stage_all: bool = False,
    allow_protected: bool = False,
    dry_run: bool = True,
) -> dict:
    info = git_status(repo_dir)
    if not info["ok"]:
        return info
    target_branch = branch or info["branch"]
    if target_branch in PROTECTED_BRANCHES and not allow_protected:
        return {"ok": False, "reason": "protected_branch", "branch": target_branch}

    planned = []
    if stage_all:
        planned.append(["add", "-A"])
    if commit_message.strip():
        planned.append(["commit", "-m", commit_message.strip()])
    planned.append(["push", remote, target_branch])

    if dry_run:
        return {"ok": True, "dry_run": True, "branch": target_branch, "commands": planned}

    results = []
    for cmd in planned:
        res = _run_git(repo_dir, cmd, timeout=60)
        results.append({"cmd": cmd, **res})
        if not res["ok"]:
            return {"ok": False, "failed_at": cmd, "steps": results}
    return {"ok": True, "branch": target_branch, "steps": results}
