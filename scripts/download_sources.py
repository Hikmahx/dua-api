"""
Downloads the Arabic Quran (in three spellings) and seven hadith books that references are checked against.
Run once after installing: python scripts/download_sources.py (the Dockerfile does it on build).
"""
from pathlib import Path
from urllib.request import urlretrieve

FOLDER = Path(__file__).resolve().parent.parent / "data" / "sources"
# pinned to a commit, so the text cannot change without us noticing
QURAN = "https://raw.githubusercontent.com/fawazahmed0/quran-api/93e6f64925ae76273520d636fcaaf061129f2316"
HADITH = "https://raw.githubusercontent.com/fawazahmed0/hadith-api/df57907be35291c91ad6a6691180e22ca9920784"
BOOKS = ["bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik"]


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    files = {
        "quran": f"{QURAN}/editions/ara-quransimple.json",  # everyday spelling
        "quran_uthmani": f"{QURAN}/editions/ara-quranuthmanihaf.json",  # as printed in the mushaf
        "quran_indopak": f"{QURAN}/editions/ara-quranindopak.json",  # the South Asian mushaf
    }
    files.update({book: f"{HADITH}/editions/ara-{book}.min.json" for book in BOOKS})
    for name, url in files.items():
        print(f"Downloading {name}")
        urlretrieve(url, FOLDER / f"{name}.json")
    print("Done")


if __name__ == "__main__":
    main()
