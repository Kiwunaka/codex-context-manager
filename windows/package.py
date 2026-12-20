"""Build the two Windows entry points and their shared offline runtime."""

import os
import subprocess
import sys
import tempfile
from importlib.metadata import distribution
from pathlib import Path
from shutil import copyfile

import tiktoken
from PIL import Image, ImageDraw

repo = Path(__file__).resolve().parents[1]
out = Path(os.environ["CCM_BUILD"]).resolve()
out.mkdir(parents=True, exist_ok=True)


def icon():
    image = Image.new("RGBA", (512, 512))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 504, 504), radius=122, fill="#122434")
    for margin, end, color in [(82, 317, "#73E1C1"), (150, 310, "#FFFFFF")]:
        draw.arc(
            (margin, margin, 512 - margin, 512 - margin),
            start=43,
            end=end,
            fill=color,
            width=43,
        )
    draw.ellipse((336, 230, 388, 282), fill="#73E1C1")
    image.save(out / "ccm.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])


def tokenizer():
    # Let the installed tiktoken validate the vocabulary against its pinned digest.
    cache = Path(
        os.environ.get(
            "TIKTOKEN_CACHE_DIR",
            os.environ.get(
                "DATA_GYM_CACHE_DIR", Path(tempfile.gettempdir()) / "data-gym-cache"
            ),
        )
    )
    table = "fb374d419588a4632f3f557e76b4b70aebbca790"
    dest = out / "tokens"
    dest.mkdir(exist_ok=True)
    if (cache / table).exists():
        copyfile(cache / table, dest / table)
    os.environ["TIKTOKEN_CACHE_DIR"] = str(dest)
    tiktoken.get_encoding("o200k_base")
    if set(dest.iterdir()) != {dest / table}:
        raise RuntimeError("Unexpected contents in tokenizer directory")


def notices():
    text = ["Python", (Path(sys.base_prefix) / "LICENSE.txt").read_text("utf8")]
    for name in (
        "tiktoken",
        "regex",
        "requests",
        "certifi",
        "charset-normalizer",
        "idna",
        "urllib3",
        "psutil",
        "pyinstaller",
    ):
        dist = distribution(name)
        text.append(
            f"{name} {dist.version}\nhttps://pypi.org/project/{name}/{dist.version}/"
        )
        found = [
            f
            for f in dist.files
            if f.name.lower().startswith(("license", "copying", "notice"))
            and ".dist-info" in str(f)
        ]
        if not found:
            raise ValueError(f"No notice for {name}")
        for file in found:
            text.append(Path(dist.locate_file(file)).read_text("utf-8"))
    (out / "PYTHON-NOTICES.txt").write_text("\n\n".join(text), "utf-8")


if __name__ == "__main__":
    icon()
    tokenizer()
    notices()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--workpath",
            str(out / "pyi"),
            "--distpath",
            str(out / "dist"),
            str(repo / "windows/ccm.spec"),
        ],
        cwd=repo,
        check=True,
    )
