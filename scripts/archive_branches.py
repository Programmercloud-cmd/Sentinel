"""Archive verified branch tips before removing obsolete remote branches.

Run from a clean authenticated clone AFTER the consolidation PR is merged:
  python -m scripts.archive_branches             # print plan only
  python -m scripts.archive_branches --apply     # push tags, verify, then delete

Never rewrites main, never force-updates a tag, and never deletes a moved branch.
"""
import argparse
import subprocess

REMOTE = "origin"
ORIGINAL = "a682b0839d5b566a07a09a8526afdc9ca4b8e1cb"


def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()


def remote_refs(*patterns):
    result = {}
    for line in git("ls-remote","--refs",REMOTE,*patterns).splitlines():
        sha, ref = line.split()
        result[ref] = sha
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    args = parser.parse_args()
    if git("status","--porcelain"):
        raise SystemExit("Use a clean checkout.")
    git("fetch",REMOTE,"--prune","--tags")
    if git("remote","get-url",REMOTE).rstrip("/").removesuffix(".git").lower().split("github.com")[-1].lstrip(":/") != "programmercloud-cmd/sentinel":
        raise SystemExit("Unexpected origin; refusing to archive branches.")
    refs = remote_refs("refs/heads/*")
    main_ref = "refs/heads/main"
    main_sha = refs[main_ref]
    if main_sha == ORIGINAL:
        raise SystemExit("Consolidation has not been merged into main.")
    git("merge-base","--is-ancestor",ORIGINAL,main_sha)
    # The canonical branch must contain the removal commit, not merely any new commit.
    git("merge-base","--is-ancestor","e7e940f8e152d13b7af814844f4955966cd320c7",main_sha)
    # Limit deletion to known historical branches, never arbitrary new branches.
    known = {"UI/Agent","chaimaa","chaimaa-full-year","demo/rehearsal","feature/agent-v1",
             "feature/agent-v2","feature/agent-v3","feature/agent-v4","feature/devin-led-investigation",
             "jacob/v1","plan/jacob","consolidation/generic-sentinel"}
    selected = {ref:sha for ref,sha in refs.items() if ref.removeprefix("refs/heads/") in known}
    for ref, sha in selected.items():
        if ref.endswith("/consolidation/generic-sentinel"):
            git("merge-base","--is-ancestor",sha,main_sha)
    tags = {"refs/tags/archive/hackathon-main": ORIGINAL}
    tags.update({f"refs/tags/archive/{ref.removeprefix('refs/heads/')}":sha for ref,sha in selected.items()})
    current = remote_refs("refs/tags/archive/*")
    for tag,sha in tags.items():
        if tag in current and current[tag] != sha:
            raise SystemExit(f"Archive tag already points elsewhere: {tag}")
        print(f"{tag} -> {sha}")
    for ref,sha in selected.items():
        print(f"Delete {ref} after verified archival ({sha})")
    if not args.apply:
        print("Dry run only. Pass --apply after review.")
        return
    missing = [f"{sha}:{tag}" for tag,sha in tags.items() if tag not in current]
    if missing:
        git("push","--atomic",REMOTE,*missing)
    verified = remote_refs("refs/tags/archive/*")
    if any(verified.get(tag)!=sha for tag,sha in tags.items()):
        raise SystemExit("Archive verification failed. No branches deleted.")
    if remote_refs("refs/heads/main").get(main_ref)!=main_sha:
        raise SystemExit("main moved. Re-run the archival plan.")
    if selected:
        # Exact branch leases protect against concurrent updates.
        leases = [f"--force-with-lease={ref}:{sha}" for ref,sha in selected.items()]
        git("push","--atomic",*leases,REMOTE,*[":"+ref for ref in selected])
    remaining = remote_refs("refs/heads/*")
    if any(ref in remaining for ref in selected):
        raise SystemExit("Some branches remain. Inspect GitHub.")
    print("Verified archive tags and removed historical branches.")


if __name__ == "__main__":
    main()
