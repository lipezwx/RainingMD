"""A small, believable notes folder, for the README pictures and for trying the
Nexus out:  python tools/demo_notes.py <folder>"""
import sys
from pathlib import Path

NOTES = {
    "Rainy season": (
        "# Rainy season\n\nEverything I want to write before the sun comes back.\n\n"
        "- Finish the [[Balcony garden]] plan\n- Ask Grandma about the [[Family recipes]]\n"
        "- One page a day in the [[Morning pages]]\n- Read [[The Book of Tea]] slowly\n\n"
        "The [[Field recordings]] go with all of it."
    ),
    "Balcony garden": "# Balcony garden\n\nMint, rosemary and one stubborn tomato.\n\nWater comes from the [[Rain barrel]]. See [[Seeds to try]].",
    "Rain barrel": "# Rain barrel\n\nA 60 litre barrel is enough for the pots.\n\nKeep it closed: see [[Mosquito netting]].",
    "Seeds to try": "# Seeds to try\n\nCoriander, basil, and the tiny peppers from [[Saturday market]].",
    "Saturday market": "# Saturday market\n\nGo early. The spice man is by the back door.",
    "Family recipes": "# Family recipes\n\nWritten down before anyone forgets.\n\n- [[Corn cake]]\n- [[Bean soup]]\n\nThe herbs can come from the Balcony garden.",
    "Corn cake": "# Corn cake\n\nFresh corn, never the tin. Best with [[Coffee notes|coffee]].",
    "Bean soup": "# Bean soup\n\nSoak overnight. Bay leaf, garlic, patience.",
    "Coffee notes": "# Coffee notes\n\nCoarser grind on wet days.",
    "Morning pages": "# Morning pages\n\nThree pages, by hand if there is time. Some become a [[Short story]].",
    "Short story": "# Short story\n\nA cat keeps the minutes of every storm. The sound comes from [[Field recordings]].",
    "The Book of Tea": "# The Book of Tea\n\nOkakura on small things done with care. Next: [[Reading list]].",
    "Reading list": "# Reading list\n\nOne in, one out. Start with [[The Book of Tea]] and [[Weather diary]].",
    "Field recordings": "# Field recordings\n\nRain on tin, rain on leaves, rain on the bus stop.",
    "Tax papers": "# Tax papers\n\nEverything is in the blue folder.",
    "Bike repair": "# Bike repair\n\nBack brake, again.",
    "Gift ideas": "# Gift ideas\n\nA good pen.",
    "Phone numbers": "# Phone numbers\n\nThe plumber who actually came.",
}


def write(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in NOTES.items():
        (folder / f"{name}.md").write_text(text + "\n", encoding="utf-8")
    return folder


if __name__ == "__main__":
    print(write(Path(sys.argv[1])))
