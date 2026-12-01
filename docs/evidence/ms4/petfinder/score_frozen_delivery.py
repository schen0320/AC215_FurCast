"""Score the archived, October 21 frozen MS2 checkpoint. Emit aggregates only."""
import argparse
import hashlib
import io
import json
import math
import zipfile
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import load_npz
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score, roc_auc_score

ZIP = "dceae9ea5036a8aa9c235450c35b30ca9af58ee095384f6af75b6d26a0d41456"
# SHA256 of docs/reports/adoption_prediction/2026-10-21/run_manifest.json on milestone2
MANIFEST = "daf411af3e7bf70a0633992676c3cd5d846728d5405f5add2aa80eb306e47f16"
RUN = "20261021T035907023998Z"
ROOT = "results/adoption_prediction/"
EXP = ROOT + f"experiments/petfinder_{RUN}/"
DATA = ROOT + "prepared/"
# Rounded historical October 18 reference; used for concordance, not an identity assertion.
REFERENCE = dict(ap=0.6000, precision_at_20pct=0.6631, recall_at_20pct=0.2729,
                 auc=0.6142, brier=0.2404, f1=0.6506)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def evaluate(y, p, threshold, seed):
    # Reuse each subset in matrix order, re-rank at its own ceil(20%) capacity,
    # with the same seeded tie algorithm as MS2 metrics.py.
    k = math.ceil(len(y) * 0.2)
    ix = np.lexsort((np.random.default_rng(seed).random(len(y)), -p))[:k]
    hits = int(y[ix].sum())
    return {"n": len(y), "slow": int(y.sum()), "k": k, "hits": hits,
            "ap": float(average_precision_score(y, p)), "auc": float(roc_auc_score(y, p)),
            "brier": float(brier_score_loss(y, p)),
            "f1": float(f1_score(y, p >= threshold, zero_division=0)),
            "precision_at_20pct": hits/k, "recall_at_20pct": hits/int(y.sum())}


def score(path):
    check(sha(path.read_bytes()) == ZIP, "Unrecognized delivery archive; cannot load model")
    with zipfile.ZipFile(path) as z:
        def read(name, digest):
            raw = z.read(name)
            check(sha(raw) == digest, f"Checksum mismatch: {name}")
            return raw
        manifest = json.loads(read(EXP+"run_manifest.json", MANIFEST))
        check(manifest["status"] == "succeeded" and manifest["run_id_utc"] == RUN and
              manifest["target"] == "AdoptionSpeed in {3,4}" and manifest["selected_model"] == "logistic_C0.1",
              "Wrong run or target")
        packages = {k:version(k) for k in ("numpy","pandas","scipy","scikit-learn","joblib")}
        check(all(v == manifest["packages"][k] for k,v in packages.items()), "Use the pinned scoring environment")
        inputs = {n:read(DATA+n,h) for n,h in manifest["input_sha256"].items()}
        artifacts = manifest["artifact_sha256"]
        # The trusted archived model is deserialized only after it matches the committed training manifest.
        bundle = joblib.load(io.BytesIO(read(EXP+"baseline_model.joblib",artifacts["baseline_model.joblib"])))
        check(bundle["snapshot_sha256"] == manifest["snapshot_sha256"] and
              bundle["feature_names"] == json.loads(inputs["feature_names.json"]) and
              bundle["threshold"] == manifest["threshold"] and bundle["target"] == manifest["target"], "Bundle mismatch")
        model, threshold, seed = bundle["model"], manifest["threshold"], manifest["seed"]
        csv_sha = {}
        for split in ("validation","test"):
            labs = pd.read_csv(io.BytesIO(inputs[f"labels_{split}.csv"]), dtype={"PetID":str, "RescuerID":str,"split_group":str})
            X = load_npz(io.BytesIO(inputs[f"X_{split}.npz"]))
            check(X.shape==(len(labs),len(bundle["feature_names"])) and labs["PetID"].is_unique and
                  np.array_equal(labs["matrix_row"],np.arange(len(labs))) and (labs["split"]==split).all(), "Row alignment mismatch")
            y = labs["AdoptionSpeed"].isin([3,4]).to_numpy(dtype=int)
            p = model.predict_proba(X)[:,list(model.classes_).index(1)]
            csv_bytes = pd.DataFrame({"PetID": labs["PetID"], "matrix_row": labs["matrix_row"], "y_true": y,
                            "p_slow":p, "predicted_slow":(p>=threshold).astype(int)}).to_csv(index=False).encode()
            csv_sha[split] = sha(csv_bytes)
            if split=="validation":
                check(sha(read(EXP+"validation_predictions.csv",artifacts["validation_predictions.csv"])) == csv_sha[split],
                      "Frozen predictions did not reproduce the original validation CSV")
        resc = labs["RescuerID"].value_counts()
        grp = labs["split_group"].value_counts()
        check(resc.iloc[0]>resc.iloc[1] and grp.iloc[0]>grp.iloc[1], "Tied largest cohort")
        r=(labs["RescuerID"]==resc.index[0]).to_numpy()
        g=(labs["split_group"]==grp.index[0]).to_numpy()
        subsets = {"all":np.ones(len(labs),dtype=bool), "largest_rescuer_only":r, "excluding_largest_rescuer":~r,
                   "largest_split_group_only":g,"excluding_largest_split_group":~g}
        scores = {k:evaluate(y[m],p[m],threshold,seed) for k,m in subsets.items()}
        check(all(round(scores["all"][k],4)==expected for k,expected in REFERENCE.items()) and
              [scores["all"][k] for k in ("n","slow","k","hits")]==[2311,1125,463,307], "Historical whole-test comparison failed")
        return {"scope":"Original archived 2026-10-21 MS2 model, inference only; no refit, tuning or new holdout.",
                "run_id":RUN,"archive_sha256":ZIP,"manifest_sha256":MANIFEST,"model_sha256":artifacts["baseline_model.joblib"],
                "snapshot_sha256":manifest["snapshot_sha256"],"score_csv_sha256":csv_sha,"packages":packages,
                "threshold":threshold,"tie_break_seed":seed,"historical_oct18_six_metrics_match_at_published_precision":True,
                "cohorts":scores,"excluding_largest_rescuer_minus_all":{k:scores["excluding_largest_rescuer"][k]-scores["all"][k]
                for k in REFERENCE}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("delivery_zip",type=Path)
    print(json.dumps(score(parser.parse_args().delivery_zip),indent=2))
