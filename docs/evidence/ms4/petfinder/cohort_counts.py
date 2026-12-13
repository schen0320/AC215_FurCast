"""Reproduce aggregate cohort composition from pinned MS2 labels; no model or scores."""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

# docs/evidence/ms2/local-mac-20261021/adoption-prepared-recovery.json at 5b957962.
HASHES = {
    "train": "0e14537952d0cb7e3f44dc63f49ce7e182420d396ad85d145887349e3fff7687",
    "validation": "ac62c648f075e1246e380e14dfe3420064fa2b50e5f87a123ef5c01dc8331880",
    "test": "16adaba369519ccf66891319a39481af213c4b43bb0c054dfb02e36fdb4bee8f",
}
ZIP_PREFIX = "FurCast_Data_Starter/results/petfinder_adoption/"


def compute(files):
    splits = {}
    counts = {}
    for split, expected_hash in HASHES.items():
        raw = files(f"labels_{split}.csv")
        if hashlib.sha256(raw).hexdigest() != expected_hash:
            raise ValueError(f"{split}: does not match the frozen MS2 labels")
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
        splits[split] = rows
        counts[split] = Counter(r["RescuerID"] for r in rows)
    test = splits["test"]
    common = counts["test"].most_common(2)
    if common[0][1] == common[1][1]:
        raise ValueError("Tied largest test rescuer; report separately")
    top = common[0][0]
    groups = Counter(r["split_group"] for r in test)
    top_group = groups.most_common(1)[0][0]
    def composition(rows):
        slow = sum(r["AdoptionSpeed"] in ("3", "4") for r in rows)
        return {"n": len(rows), "slow": slow, "slow_fraction": round(slow / len(rows), 6),
                "unique_rescuers": len({r["RescuerID"] for r in rows})}

    total = sum(counts.values(), Counter())
    cross = {a + "_" + b: len(set(counts[a]) & set(counts[b]))
             for a, b in (("train", "validation"), ("train", "test"), ("validation", "test"))}
    return {
        "scope": "Observed labels and cohort composition only; no prediction metrics.",
        "labels_sha256": HASHES,
        "split_profile_counts": {s: len(v) for s, v in splits.items()},
        "shared_rescuers_across_splits": cross,
        "largest_test_rescuer_is_unique_largest_in_all_three_splits":
            total[top] == max(total.values()) and sum(n == total[top] for n in total.values()) == 1,
        "test_second_largest_rescuer_n": common[1][1],
        "test_cohorts": {
            "all": composition(test),
            "largest_rescuer_only": composition([r for r in test if r["RescuerID"] == top]),
            "excluding_largest_rescuer": composition([r for r in test if r["RescuerID"] != top]),
            "largest_split_group_only": composition([r for r in test if r["split_group"] == top_group]),
            "excluding_largest_split_group": composition([r for r in test if r["split_group"] != top_group]),
            "intersection_largest_rescuer_and_largest_split_group": composition(
                [r for r in test if r["split_group"] == top_group and r["RescuerID"] == top]),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="DVC preprocessing directory or team's original Starter ZIP")
    source = parser.parse_args().source
    if source.is_dir():
        result = compute(lambda name: (source / name).read_bytes())
    else:
        with zipfile.ZipFile(source) as z:
            result = compute(lambda name: z.read(ZIP_PREFIX + name))
    print(json.dumps(result, indent=2))
