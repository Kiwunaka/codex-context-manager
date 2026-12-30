"""Build the patched CLI and a local launcher from an installed arm64 Desktop."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "macos"
VERSION = "0.180.0-alpha.5.1"
APP = "Codex + CCM.app"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def desktop_info(app):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    package = app / "Contents/Resources/codex-cli"
    manifest = json.loads((package / "codex-package.json").read_bytes())
    if (
        info["CFBundleIdentifier"] != "com.openai.codex"
        or manifest["version"] != VERSION
        or manifest["target"] != "aarch64-apple-darwin"
    ):
        sys.exit(f"Expected Desktop with Codex {VERSION} for Apple Silicon")
    run("codesign", "--verify", "--strict", app)
    return info["CFBundleVersion"], package


def v8_source(lock):
    # Cargo resolves the whole workspace, but only the bundled Code Mode host
    # needs V8. Use the same crate without fetching the Chromium submodules.
    (spec,) = (p for p in tomllib.loads(lock)["package"] if p["name"] == "v8")
    url, revision = spec["source"].removeprefix("git+").split("?rev=")
    rev, sha = revision.split("#")
    if url != "https://github.com/openai-oss-forks/rusty_v8.git" or rev != sha:
        sys.exit("Unexpected V8 source")
    vendor = BUILD / f"v8-{sha}"
    repo = vendor / "v8"
    metadata = repo / ".cargo-checksum.json"
    if not metadata.exists():
        vendor.mkdir(exist_ok=True)
        run("git", "init", "-q", repo)
        run("git", "fetch", "--depth=1", "--no-tags", url, sha, cwd=repo)
        run("git", "checkout", "--detach", sha, cwd=repo)
        names = subprocess.check_output(["git", "ls-files", "-z"], cwd=repo)
        files = {
            name: hashlib.sha256((repo / name).read_bytes()).hexdigest()
            for name in names.decode().split("\0")
            if (repo / name).is_file()
        }
        metadata.write_text(json.dumps({"files": files, "package": None}))
    return [
        "--config",
        f'source.v8-sandbox.git="{url}"',
        "--config",
        f'source.v8-sandbox.rev="{rev}"',
        "--config",
        'source.v8-sandbox.replace-with="v8-cargo-metadata"',
        "--config",
        f"source.v8-cargo-metadata.directory={json.dumps(str(vendor))}",
    ]


def build_engine(checkout):
    run(
        sys.executable,
        ROOT / "scripts/apply_patch.py",
        checkout,
        "--macos",
        "--reverse",
        "--check",
    )
    rust = checkout / "codex-rs"
    lock = rust / "Cargo.lock"
    original = lock.read_text()
    # The release tag stamps Cargo.toml but leaves the local crates at 0.0.0.
    stamped = re.sub(
        '^version = "0.0.0"$', f'version = "{VERSION}"', original, flags=re.M
    )
    if (
        hashlib.sha256(stamped.encode()).hexdigest()
        != "865d4ab1e6c256759c66296455a975c7f22c86dfba7864bdda449fd07f762973"
    ):
        sys.exit("Unexpected lockfile for the pinned Codex revision")
    target = Path(os.environ.get("CARGO_TARGET_DIR", BUILD / "target")).resolve()
    config = v8_source(stamped)
    env = os.environ.copy()
    for key, value in {
        "CARGO_PROFILE_RELEASE_LTO": "off",
        "CARGO_PROFILE_RELEASE_DEBUG": "0",
        "CARGO_PROFILE_RELEASE_STRIP": "debuginfo",
        "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16",
        "CARGO_BUILD_JOBS": "2",
        "CARGO_NET_GIT_FETCH_WITH_CLI": "true",
    }.items():
        env.setdefault(key, value)
    if original != stamped:
        lock.write_text(stamped)
    try:
        run(
            "cargo",
            "build",
            *config,
            "--target-dir",
            target,
            "--locked",
            "--release",
            "-p",
            "codex-cli",
            "--bin",
            "codex",
            cwd=rust,
            env=env,
        )
    finally:
        if original != stamped and lock.read_text() == stamped:
            lock.write_text(original)
    return target / "release/codex"


def package(desktop, build, helpers, binary, dest):
    contents = dest / "Contents"
    resources = contents / "Resources"
    engine = resources / "codex-cli"
    (contents / "MacOS").mkdir(parents=True)
    (engine / "bin").mkdir(parents=True)
    # Copy only from this user's matching installation. Never modify Desktop.
    run("cp", "-c", binary, engine / "bin/codex")
    run("cp", "-c", helpers / "bin/codex-code-mode-host", engine / "bin")
    for item in ("codex-package.json", "codex-path", "codex-resources"):
        run("cp", "-cR", helpers / item, engine)
    src = ROOT / "macos"
    run(
        "swiftc",
        "-O",
        "-parse-as-library",
        "-import-objc-header",
        src / "Process.h",
        src / "Launcher.swift",
        "-o",
        contents / "MacOS/Launcher",
    )
    icons = BUILD / "CCM.iconset"
    icons.mkdir(exist_ok=True)
    run("swift", src / "Icon.swift", icons)
    run("iconutil", "-c", "icns", "-o", resources / "CCM.icns", icons)
    info = {
        "CFBundleName": "Codex + CCM",
        "CFBundleIdentifier": "io.github.kiwunaka.codex-context-manager",
        "CFBundleExecutable": "Launcher",
        "CFBundleIconFile": "CCM",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "13",
        "LSUIElement": True,
        "CCMDesktopBuild": build,
        "CCMDesktopPath": str(desktop),
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    run(
        "codesign",
        "--force",
        "--sign",
        "-",
        "--timestamp=none",
        "--options",
        "runtime",
        dest,
    )
    run("codesign", "--verify", "--strict", dest)
    run(contents / "MacOS/Launcher", "--check")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Patched openai/codex checkout")
    parser.add_argument(
        "--desktop", type=Path, default=Path("/Applications/ChatGPT.app")
    )
    args = parser.parse_args()
    if sys.platform != "darwin" or platform.machine() != "arm64":
        parser.error("Use an arm64 Python on macOS")
    desktop = args.desktop.resolve()
    build, helpers = desktop_info(desktop)
    python = Path.home() / ".local/share/codex-ccm/bin/python"
    if not python.is_file():
        parser.error("Install the controller first (docs/macos.md)")
    run(python, "-I", "-c", "from codex_ccm import macos, usage")
    BUILD.mkdir(parents=True, exist_ok=True)
    dest = ROOT / "dist" / APP
    if dest.exists():
        parser.error(f"Move the previous {dest} before building")
    binary = build_engine(args.checkout.resolve())
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        app = Path(tmp) / APP
        package(desktop, build, helpers, binary, app)
        app.rename(dest)
    print(f"Built {dest}")


if __name__ == "__main__":
    main()
