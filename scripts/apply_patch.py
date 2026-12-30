"""Apply CCM only to its tested upstream revision. No network or build steps."""

import argparse
import subprocess
from pathlib import Path

MACOS_BASE = "60f833706f78dd3b923817d27484e6c6b1d79684"
BASE = "9776d3c2ab8e0f822058177ea4db70103e76fcd6"
PATCH = Path(__file__).resolve().parents[1] / "patches" / "ccm-v13.patch"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "checkout", type=Path, help="Root of a separate openai/codex clone"
    )
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    parser.add_argument(
        "--reverse", action="store_true", help="Undo the CCM source patch"
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument(
        "--macos", action="store_true", help="Target the Apple Silicon Desktop engine"
    )
    target.add_argument(
        "--windows-installer",
        action="store_true",
        help="Use the packaged ccm-blocks.exe instead of Python in agent hints",
    )
    args = parser.parse_args()
    if args.macos:
        base = MACOS_BASE
        patch = PATCH.with_name("ccm-v13-macos.patch").read_bytes()
    else:
        base = BASE
        patch = PATCH.read_bytes()
    if args.windows_installer:
        patch = (
            patch.replace(b"python -I -m codex_ccm.blocks", b"ccm-blocks.exe")
            .replace(b"-I -m codex_ccm.blocks recall", b"ccm-blocks.exe recall")
            .replace(
                b'arguments.contains("codex_ccm.blocks recall")',
                b'arguments.contains("ccm-blocks.exe recall") || arguments.contains("codex_ccm.blocks recall")',
            )
        )
    git = ["git", "-C", str(args.checkout.resolve())]
    if subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip() != base:
        parser.error(f"Expected openai/codex {base}")
    if not args.reverse and subprocess.check_output(git + ["status", "--porcelain"]):
        parser.error("Use a clean checkout. Uncommitted files found.")
    apply = git + ["apply", "--whitespace=error"]
    if args.reverse:
        apply.append("--reverse")
    subprocess.run(apply + ["--check", "-"], input=patch, check=True)
    if not args.check:
        subprocess.run(apply + ["-"], input=patch, check=True)
    print(
        "Patch verified"
        if args.check
        else "Patch reverted"
        if args.reverse
        else "Patch applied"
    )


if __name__ == "__main__":
    main()
