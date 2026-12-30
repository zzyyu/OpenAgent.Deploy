"""Resolve released OpenAgent Linux AMD64 images and publish verified deployment tags."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
IMAGES = json.loads((ROOT / "images.json").read_text())
ACR = "crpi-9lrelt9wwc6e2nch.cn-chengdu.personal.cr.aliyuncs.com"
DEST = ACR + "/zzyyu-openagent"
SOURCE = "ghcr.io/philfanzhou"
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def report(message):
    print(message, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print("- " + message, file=out)


def reg(*args, login=None, password=None, missing_ok=False):
    # Only the ACR client gets a credential file. All verification is anonymous.
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR")}
    with tempfile.TemporaryDirectory() as empty:
        env.update(REGCTL_CONFIG=login or empty + "/config.json", DOCKER_CONFIG=empty)
        for attempt in range(3):
            p = subprocess.run(["regctl", *args], input=password, text=True,
                               env=env, capture_output=True, timeout=720)
            if not p.returncode:
                return p.stdout.strip()
            if missing_ok and any(x in p.stderr.lower() for x in
                                  ("http 404", "manifest unknown", "manifest_unknown")):
                return None
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
        if password is not None:
            raise RuntimeError("ACR authentication failed. Check the deployment secrets.")
        raise RuntimeError(p.stderr.strip()[:500])


def versions(releases, first):
    # Include all new releases even if several arrive between scheduled runs.
    rows = {}
    for r in releases:
        tag = r["tag_name"]
        if r["draft"] or not r["published_at"] or not tag.startswith("v"):
            continue
        if VERSION.fullmatch(tag[1:]):
            rows[tag[1:]] = (r["published_at"], r["prerelease"] or "-" in tag)
    if first not in rows:
        raise ValueError("Release baseline missing: " + first)
    return sorted(((v, pre) for v, (ts, pre) in rows.items() if ts >= rows[first][0]),
                  key=lambda item: rows[item[0]][0])


def releases(project):
    result = subprocess.check_output([
        "gh", "api", "--paginate", f"repos/philfanzhou/{project}/releases?per_page=100",
        "--jq", ".[] | {tag_name, draft, prerelease, published_at}"], text=True)
    return [json.loads(line) for line in result.splitlines()]


def platform_digest(ref):
    digest = reg("manifest", "digest", "--platform", "linux/amd64", ref)
    if not DIGEST.fullmatch(digest):
        raise ValueError("Invalid platform digest for " + ref)
    return digest


def plan():
    feeds = {p: releases(p) for p in sorted({i["project"] for i in IMAGES.values()})}
    items = []
    for name, image in IMAGES.items():
        src = f"{SOURCE}/{name}"
        tags = versions(feeds[image["project"]], image["first"])
        stable = {}
        for tag, preview in tags:
            digest = platform_digest(f"{src}:{tag}")
            if tag == image["first"] and digest != image["amd64"]:
                raise ValueError("Pinned release changed: " + name)
            if not preview:
                stable[digest] = tag
            items.append([name, tag, digest])
            report(f"GHCR `{name}:{tag}` → `{digest}`")
        if stable:
            # Only follow an upstream latest that points at a published stable build.
            head = reg("manifest", "digest", "--platform", "linux/amd64",
                       src + ":latest", missing_ok=True)
            if head in stable:
                items.append([name, "latest", head])
    return items


def publish(items):
    user = os.environ.get("ACR_USERNAME")
    password = os.environ.get("ACR_PASSWORD")
    if not (user and password):
        raise RuntimeError("Configure ACR_USERNAME and ACR_PASSWORD in Actions secrets.")
    with tempfile.TemporaryDirectory() as tmp:
        config = tmp + "/acr.json"
        logged_in = False
        for name, tag, digest in items:
            if name not in IMAGES or not (VERSION.fullmatch(tag) or tag == "latest") or not DIGEST.fullmatch(digest):
                raise ValueError("Unexpected deployment input")
            src = f"{SOURCE}/{name}@{digest}"
            dest = f"{DEST}/{name}:{tag}"
            current = reg("manifest", "digest", dest, missing_ok=True)
            if current == digest:
                report(f"Unchanged `{name}:{tag}` at `{current}`")
                continue
            if current and tag != "latest":
                raise ValueError(f"Refusing to overwrite {dest} with a different digest")
            if reg("image", "inspect", src, "--format", "{{.OS}}/{{.Architecture}}") != "linux/amd64":
                raise ValueError(f"Unexpected platform for {src}")
            if not logged_in:
                reg("registry", "login", ACR, "-u", user, "--pass-stdin", login=config, password=password)
                logged_in = True
            reg("image", "copy", src, dest, login=config)
            if reg("manifest", "digest", dest) != digest:
                raise RuntimeError("ACR public digest mismatch: " + dest)
            if reg("image", "inspect", dest, "--format", "{{.OS}}/{{.Architecture}}") != "linux/amd64":
                raise RuntimeError("ACR public config mismatch: " + dest)
            report(f"Verified anonymous read `{dest}` at `{digest}`")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("plan", "publish"))
    cli.add_argument("file", type=Path)
    args = cli.parse_args()
    if args.action == "plan":
        args.file.write_text(json.dumps(plan(), indent=2))
    else:
        publish(json.loads(args.file.read_text()))
