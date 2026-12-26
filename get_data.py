"""Download the battery data into data/ and check every file against Mendeley's own hash.

LG 18650HG2 Li-ion Battery Data, P. Kollmeyer, M. Naguib, M. Skells, McMaster University,
Mendeley Data V2, 2020, https://doi.org/10.17632/b5mj79w5w9.2, licence CC BY 4.0.
Samsung INR21700 30T 3Ah Li-ion Battery Data, P. Kollmeyer, M. Skells, McMaster University,
Mendeley Data V2, 2023, https://doi.org/10.17632/9xyvy2njj3.2, licence CC BY 4.0.
Panasonic 18650PF Li-ion Battery Data, P. Kollmeyer, tested at the University of Wisconsin-Madison,
Mendeley Data V1, 2018, https://doi.org/10.17632/wykht8y7tg.1, licence CC BY 4.0.
"""
import csv
import hashlib
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"


def hash_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def get_one(row):
    """Download one file unless a good copy is already here. Return True if its hash is right."""
    path = DATA / row["filename"]
    wanted = row["sha256_published_by_mendeley"]
    for wait in (0, 2, 5):  # a dropped connection gets two more tries
        if path.exists() and hash_of(path) == wanted:
            return True
        time.sleep(wait)
        try:
            urllib.request.urlretrieve(row["storage_link"], path)
        except OSError as problem:
            print("trying again:" if wait < 5 else "gave up:", row["filename"], problem)
    return path.exists() and hash_of(path) == wanted


def main():
    DATA.mkdir(exist_ok=True)
    with open(HERE / "data_manifest.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with ThreadPoolExecutor(4) as pool:  # 4 downloads at once
        good = list(pool.map(get_one, rows))
    for row, ok in zip(rows, good):
        print("ok " if ok else "BAD", row["filename"])
    # Stop loudly: a missing file must never be replaced by made-up numbers.
    sys.exit("Some files failed. Run this again: it keeps the good files and gets only the bad ones." if not all(good) else 0)


if __name__ == "__main__":
    main()
