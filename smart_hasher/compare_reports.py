"""Compare two Smart Hasher JSON reports without opening the listed files."""

import argparse
from collections import defaultdict
import json
import os
import re


def load_report(path):
    with open(path, encoding="utf-8-sig") as stream:
        report = json.load(stream)
    if not isinstance(report, dict) or not isinstance(report.get("data"), list):
        raise ValueError(f"{path}: expected a data array")

    algorithm = None
    comments = report.get("_comment", [])
    if isinstance(comments, list):
        for line in comments:
            if isinstance(line, str) and line.startswith("Hash algorithm:"):
                algorithm = line.split(":", 1)[1].strip().lower()
                break

    directory = os.path.dirname(os.path.abspath(path))
    files = {}
    for index, entry in enumerate(report["data"], 1):
        if not isinstance(entry, dict):
            raise ValueError(f"{path}: invalid record {index}")
        name = entry.get("file_name")
        value = entry.get("hash")
        if not isinstance(name, str) or not name or "\0" in name:
            raise ValueError(f"{path}: invalid file_name in record {index}")
        if not isinstance(value, str) or not re.fullmatch("[0-9a-fA-F]+", value):
            raise ValueError(f"{path}: invalid hash in record {index}")

        key = os.path.normcase(os.path.abspath(os.path.join(directory, name)))
        value = value.lower()
        previous = files.setdefault(key, (name, value))
        if previous[1] != value:
            raise ValueError(f"{path}: conflicting hashes for {name}")
    return algorithm, files


def compare(before, after):
    old_algorithm, old = load_report(before)
    new_algorithm, new = load_report(after)
    if old_algorithm and new_algorithm and old_algorithm != new_algorithm:
        raise ValueError("Cannot compare reports made with different hash algorithms")

    # Reports written with --suppress-output-file-comments omit the algorithm.
    lengths = {len(value) for report in (old, new) for _, value in report.values()}
    if len(lengths) > 1:
        raise ValueError("Cannot compare hashes of different lengths")

    # Match paths first so an unchanged copy is never counted as a move.
    modified = sorted(new[key][0] for key in old.keys() & new.keys()
                      if old[key][1] != new[key][1])

    def unmatched(source, other):
        groups = defaultdict(list)
        for key in source.keys() - other.keys():
            name, value = source[key]
            groups[value].append(name)
        return groups

    removed = unmatched(old, new)
    added = unmatched(new, old)
    moved = []
    for value in removed.keys() & added.keys():
        if len(removed[value]) == len(added[value]) == 1:
            moved.append({"from": removed.pop(value)[0], "to": added.pop(value)[0]})

    return {
        "moved": sorted(moved, key=lambda pair: pair["from"]),
        "new": sorted(name for names in added.values() for name in names),
        "deleted": sorted(name for names in removed.values() for name in names),
        "modified": modified,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", help="Older JSON report")
    parser.add_argument("after", help="Newer JSON report")
    args = parser.parse_args()
    try:
        changes = compare(args.before, args.after)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(changes, indent=2))


if __name__ == "__main__":
    main()
