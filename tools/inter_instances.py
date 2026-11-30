"""Cut the static weights of Inter out of the variable file.

Qt does not choose a weight inside a variable font, so the program ships three static files.
Run it once, with fonttools taken for the run only (it is not a dependency of the project)::

    uvx --with brotli --from fonttools python tools/inter_instances.py <InterVariable-subset.woff2>

The files are written to ``measure_twice/data/``.
"""

import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FAMILY = "Inter"
WEIGHTS = {400: "Regular", 600: "SemiBold", 700: "Bold"}
OUT = Path(__file__).resolve().parent.parent / "measure_twice" / "data"


def cut(source: Path, weight: int, style: str) -> None:
    """Write the static file of one weight, named so that Qt takes it for that weight."""
    font = TTFont(source)
    font = instantiateVariableFont(font, {"wght": weight, "opsz": 14})
    names = font["name"]
    for platform in ((3, 1, 0x409), (1, 0, 0)):
        names.setName(FAMILY, 1, *platform)
        names.setName(style, 2, *platform)
        names.setName(f"{FAMILY} {style}", 4, *platform)
        names.setName(f"{FAMILY}-{style}", 6, *platform)
        names.setName(FAMILY, 16, *platform)
        names.setName(style, 17, *platform)
    font["OS/2"].usWeightClass = weight
    font.flavor = "woff2"
    font.save(OUT / f"Inter-{style}.woff2")


if __name__ == "__main__":
    for weight, style in WEIGHTS.items():
        cut(Path(sys.argv[1]), weight, style)
