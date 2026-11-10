"""Aggregate read-only audit of the four frozen Austin input tables.

This module diagnoses source quality and candidate relationships. It selects no
MS3 merging, row deduplication, label, censoring, feature-fitting, or split policy.
Returned data contain no row-level names, addresses, animal IDs or source IDs.
The caller owns verification of input digests/source_commit and output placement.
"""
from __future__ import annotations

from pathlib import Path
from collections import Counter
import argparse
import hashlib
import json
import re

import numpy as np
import pandas as pd

from los_cox_data.furcast_data import (
    CURRENT_CUTOFFS, NEW_ADOPTIONS, NEW_OTHER_EXITS, OLD_EXITS, TZ,
)

DEFAULT_SOURCE_COMMIT = "5b957962138e17f7b745d518da944a98d2f11055"

SPEC = {
    "legacy_intakes": ("wter-evkm.json", "datetime", ["datetime", "datetime2"]),
    "legacy_outcomes": ("9t4d-g238.json", "datetime", ["datetime", "monthyear", "date_of_birth"]),
    "current_intakes": ("pyqf-r2dc.json", "source_date", ["source_date", "date_of_birth", "timestamp"]),
    "current_outcomes": ("gsvs-ypi7.json", "outcome_date", ["intake_date", "outcome_date", "date_of_birth", "timestamp"]),
}
CATEGORY_FIELDS = {
    "legacy_intakes": ["animal_type", "intake_type", "intake_condition", "sex_upon_intake"],
    "legacy_outcomes": ["animal_type", "outcome_type", "outcome_subtype", "sex_upon_outcome"],
    "current_intakes": ["type", "source_name", "intake_health_condition", "sex", "ispreviouslyspayedneutered"],
    "current_outcomes": ["type", "outcome_status", "sex", "spayed_neutered"],
}

def sha_file(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for b in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

def stat_sig(path):
    s = path.stat()
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

def blank(s):
    return s.isna() | s.astype("string").str.strip().eq("").fillna(False)

def counts(s):
    return {str(k): int(v) for k, v in s.fillna("<MISSING>").astype(str).value_counts(dropna=False).items()}

def time_profile(s, monthly=False):
    text = s.astype("string")
    missing = blank(s)
    suffix_regex = text.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", na=False)
    # A month/year such as May-2025 is not a timezone offset.
    offset = suffix_regex & text.str.contains(r"(?:T|\s)\d{2}:\d{2}", na=False)
    naive = pd.to_datetime(text.mask(offset), format="mixed", errors="coerce")
    local = naive.dt.tz_localize(TZ, ambiguous="NaT", nonexistent="NaT")
    ambiguous = naive.notna() & naive.dt.tz_localize(TZ, ambiguous="NaT", nonexistent="shift_forward").isna()
    nonexistent = naive.notna() & naive.dt.tz_localize(TZ, ambiguous=True, nonexistent="NaT").isna()
    valid = local.notna()
    def iso(x):
        return None if pd.isna(x) else x.isoformat()
    result = {
        "missing_or_blank": int(missing.sum()),
        "offset_bearing": int(offset.sum()),
        "existing_MS2_suffix_regex_flagged_rows": int(suffix_regex.sum()),
        "suffix_regex_matches_without_clock_not_actual_offsets": int((suffix_regex & ~offset).sum()),
        "unparseable_nonmissing_naive": int((~missing & ~offset & naive.isna()).sum()),
        "ambiguous_DST_clock": int(ambiguous.sum()), "nonexistent_DST_clock": int(nonexistent.sum()),
        "valid_naive_Austin_local_time_rows": int(valid.sum()),
        "missing_invalid_DST_or_actual_offset_rows": int((~valid | offset).sum()),
        "naive_parse_min": iso(naive.min()), "naive_parse_max": iso(naive.max()),
        "Austin_local_min": iso(local.min()), "Austin_local_max": iso(local.max()),
        "distinct_raw_values": int(text.nunique(dropna=True)),
        "valid_midnight_rows": int((valid & local.dt.hour.eq(0) & local.dt.minute.eq(0) & local.dt.second.eq(0)).sum()),
        "valid_second_zero_rows": int((valid & local.dt.second.eq(0)).sum()),
        "offset_suffix_counts": counts(text[offset].str.extract(r"(Z|[+-]\d{2}:?\d{2})$", expand=False)),
    }
    if offset.any():
        aware = pd.to_datetime(text[offset], format="mixed", utc=True, errors="coerce")
        result["offset_parseable_rows"] = int(aware.notna().sum())
        result["offset_UTC_min"] = iso(aware.min())
        result["offset_UTC_max"] = iso(aware.max())
    if monthly:
        result["valid_Austin_calendar_month_counts"] = {str(k):int(v) for k,v in local[valid].dt.strftime("%Y-%m").value_counts().sort_index().items()}
    return result, local, (~valid | offset)

def key_summary(frame, keys):
    good = frame.dropna(subset=keys)
    if "animal_id" in keys:
        good = good.loc[~blank(good.animal_id)]
    sizes = good.groupby(keys, dropna=False).size()
    repeated = sizes[sizes > 1]
    return {"usable_rows": len(good), "unique_keys": len(sizes),
            "rows_beyond_first_at_same_key": int((sizes - 1).clip(lower=0).sum()),
            "repeated_key_groups": len(repeated), "rows_in_repeated_key_groups": int(repeated.sum()),
            "max_rows_per_key": int(sizes.max()) if len(sizes) else 0}

def profile(name, rows, frame, datecols, primary):
    presence = Counter(k for row in rows for k in row)
    exact = Counter(hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).digest() for row in rows)
    sizes = pd.Series(list(exact.values()), dtype="int64")
    dates, parsed, bad = {}, {}, {}
    for col in datecols:
        dates[col], parsed[col], bad[col] = time_profile(frame[col], monthly=col in {primary, "timestamp"})
    dedup = frame.drop_duplicates()
    aid = dedup.loc[~blank(dedup.animal_id), "animal_id"].value_counts()
    fields = {}
    for col in frame:
        fields[col] = {"absent_key_rows": len(rows) - presence[col],
                       "explicit_null_rows": sum(row.get(col, 1) is None for row in rows if col in row),
                       "missing_after_table_union": int(frame[col].isna().sum()),
                       "empty_or_whitespace_rows": int((frame[col].notna() & blank(frame[col])).sum()),
                       "nonmissing_distinct_values": int(frame[col].nunique(dropna=True)),
                       "coded_missing_or_unknown_token_counts": {str(k):int(v) for k,v in frame.loc[frame[col].astype("string").isin(["NULL","null","None","none","NA","N/A","Unknown","unknown","UNKNOWN","Undefined"]),col].value_counts().items()}}
    temp = dedup.assign(_event=parsed[primary].loc[dedup.index])
    keys = {"animal_plus_primary_event_time_after_exact_tabular_dedup": key_summary(temp, ["animal_id", "_event"])}
    if name == "current_outcomes":
        temp["_intake_link"] = parsed["intake_date"].loc[dedup.index]
        keys["animal_plus_linked_intake_time_after_exact_tabular_dedup"] = key_summary(temp, ["animal_id", "_intake_link"])
    result = {
        "rows": len(rows), "columns": list(frame.columns), "column_count": len(frame.columns), "fields": fields,
        "raw_JSON_object_exact_duplicate_rows": int((sizes - 1).sum()),
        "raw_JSON_object_exact_duplicate_groups": int((sizes > 1).sum()),
        "rows_in_raw_JSON_exact_duplicate_groups": int(sizes[sizes > 1].sum()),
        "tabular_duplicate_rows_missing_fields_union_as_null": int(frame.duplicated().sum()),
        "rows_after_exact_tabular_dedup": len(dedup),
        "animal_id_missing_or_blank": int(blank(frame.animal_id).sum()),
        "animals_after_exact_tabular_dedup": len(aid), "animals_with_repeated_rows": int((aid > 1).sum()),
        "animal_rows_beyond_first_after_exact_tabular_dedup": int((aid - 1).clip(lower=0).sum()),
        "max_rows_per_animal_after_exact_tabular_dedup": int(aid.max()) if len(aid) else 0,
        "date_fields": dates, "candidate_episode_keys": keys,
        "safe_category_counts": {col: counts(frame[col]) for col in CATEGORY_FIELDS[name] if col in frame},
        "high_cardinality_nonpersonal_category_summary": {col: {"distinct_nonmissing": int(frame[col].nunique()),
             "top20_counts": {str(k): int(v) for k,v in frame[col].value_counts().head(20).items()}}
             for col in ["breed", "primary_breed", "color", "primary_color", "secondary_color"] if col in frame},
    }
    identifiers = dedup.animal_id.dropna().astype(str)
    result["animal_identifier_shape"] = {
        "digits_only_rows": int(identifiers.str.fullmatch(r"\d+").sum()),
        "A_followed_by_digits_rows": int(identifiers.str.fullmatch(r"A\d+").sum()),
        "UUID_rows": int(identifiers.str.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}").sum()),
        "string_length_counts": {str(k):int(v) for k,v in identifiers.str.len().value_counts().sort_index().items()},
        "note": "No actual animal identifiers are exported; different formats do not establish a crosswalk."}
    if "date_of_birth" in parsed:
        ages=(parsed[primary]-parsed["date_of_birth"]).dt.total_seconds()/86400
        result["date_of_birth_consistency"] = {
            "comparable_rows":int(ages.notna().sum()), "birth_after_main_event_rows":int(ages.lt(0).sum()),
            "age_over25_years_rows":int(ages.gt(25*365.25).sum()),
            "age_over50_years_rows":int(ages.gt(50*365.25).sum()), "age_days_quantiles":quantiles(ages)}
    for col in ["age_upon_intake","age_upon_outcome"]:
        if col in frame:
            ageparts=frame[col].astype("string").str.lower().str.extract(r"^\s*(\d+)\s+(day|week|month|year)s?\s*$")
            approx=pd.to_numeric(ageparts[0],errors="coerce")*ageparts[1].map({"day":1.0,"week":7.0,"month":365.25/12,"year":365.25})
            result[col+"_syntax"]={"missing_or_blank":int(blank(frame[col]).sum()),
                "unparsed_nonmissing_rows":int((~blank(frame[col]) & approx.isna()).sum()),
                "approximate_age_days_quantiles":quantiles(approx)}
    if "id" in frame:
        result["source_row_id"] = {"nonmissing_distinct": int(frame.id.nunique()), "duplicate_rows": int(frame.id.duplicated().sum()), "missing_or_blank": int(blank(frame.id).sum())}
    return result, dedup, parsed, bad

def quantiles(s):
    s = s.dropna()
    return {k: float(s.quantile(q)) for k,q in [("min",0),("p50",.5),("p90",.9),("p99",.99),("max",1)]} if len(s) else {}

def pairing(era, frames, parsed, bad):
    ik, ok = era + "_intakes", era + "_outcomes"
    i, o = frames[ik].copy(), frames[ok].copy()
    ip = "datetime" if era == "legacy" else "source_date"
    op = "datetime" if era == "legacy" else "outcome_date"
    i["_intake"] = parsed[ik][ip].loc[i.index]
    o["_outcome"] = parsed[ok][op].loc[o.index]
    iv = i.loc[i._intake.notna() & ~blank(i.animal_id)].copy()
    ov = o.loc[o._outcome.notna() & ~blank(o.animal_id)].copy()
    key_sizes = iv.groupby(["animal_id", "_intake"]).size().rename("intake_rows_at_key").reset_index()
    ui = key_sizes.sort_values(["animal_id", "_intake"]).reset_index(drop=True)
    ui["_row"] = np.arange(len(ui))
    ui["_next"] = ui.groupby("animal_id")._intake.shift(-1)
    ui["_reintake"] = ui.groupby("animal_id").cumcount().gt(0)
    bad_animals = set(i.loc[bad[ik][ip].loc[i.index], "animal_id"]) | set(o.loc[bad[ok][op].loc[o.index], "animal_id"])
    duplicate_animals = set(key_sizes.loc[key_sizes.intake_rows_at_key > 1, "animal_id"])
    result = {"scope": "Diagnostic candidate joins only; not a selected MS3 pairing/dedup/censoring rule.",
              "intake_rows_after_exact_dedup": len(i), "outcome_rows_after_exact_dedup": len(o),
              "valid_intake_event_rows": len(iv), "valid_outcome_event_rows": len(ov),
              "unique_valid_intake_keys": len(ui),
              "bad_main_event_timestamp_animals_under_existing_MS2_policy": len(bad_animals),
              "ambiguous_intake_key_animals": len(duplicate_animals),
              "intake_rows_of_bad_timestamp_or_duplicate_key_animals": int(i.animal_id.isin(bad_animals | duplicate_animals).sum()),
              "outcome_rows_animal_absent_from_intakes": int((~o.animal_id.isin(i.animal_id)).sum())}
    if era == "legacy":
        joined = pd.merge_asof(ov.sort_values("_outcome"), ui.sort_values("_intake"),
                              by="animal_id", left_on="_outcome", right_on="_intake", direction="backward")
        result["candidate_rule"] = "Latest prior valid intake for same animal, before filtering unreliable timelines."
        result["outcomes_without_prior_intake"] = int(joined._row.isna().sum())
        result["outcomes_of_known_animals_before_their_first_valid_intake"] = int((joined._row.isna() & joined.animal_id.isin(iv.animal_id)).sum())
        result["outcomes_exactly_at_reintake_instant"] = int((joined._reintake.eq(True) & joined._outcome.eq(joined._intake)).sum())
    else:
        o["_linked_intake"] = parsed[ok]["intake_date"].loc[o.index]
        ov = o.loc[o._outcome.notna() & o._linked_intake.notna() & ~blank(o.animal_id)].copy()
        joined = ov.merge(ui, how="left", left_on=["animal_id", "_linked_intake"], right_on=["animal_id", "_intake"], validate="many_to_one")
        result["candidate_rule"] = "Exact animal_id + outcome.intake_date against intake.source_date, before selecting/quarantining."
        result["bad_linked_intake_date_rows"] = int(bad[ok]["intake_date"].loc[o.index].sum())
        result["usable_outcomes_without_exact_intake_key"] = int(joined._row.isna().sum())
        earliest=iv._intake.min()
        result["linked_intakes_before_current_intake_coverage"] = int(o._linked_intake.lt(earliest).sum())
        result["unmatched_key_breakdown"] = {
            "animal_absent_from_current_intake_table":int((joined._row.isna() & ~joined.animal_id.isin(i.animal_id)).sum()),
            "animal_present_but_linked_time_not_in_current_intakes":int((joined._row.isna() & joined.animal_id.isin(i.animal_id)).sum()),
            "linked_intake_before_earliest_current_intake":int((joined._row.isna() & joined._linked_intake.lt(earliest)).sum()),
            "linked_intake_within_or_after_current_coverage_start":int((joined._row.isna() & joined._linked_intake.ge(earliest)).sum())}

        result["usable_outcomes_matching_ambiguous_intake_key"] = int(joined.intake_rows_at_key.gt(1).sum())
        direct = (o._outcome - o._linked_intake).dt.total_seconds()/86400
        calendar = (o._outcome.dt.tz_localize(None).dt.normalize() - o._linked_intake.dt.tz_localize(None).dt.normalize()).dt.days
        reported = pd.to_numeric(o.days_in_shelter, errors="coerce")
        comparable = direct.notna() & reported.notna()
        result["recorded_days_in_shelter"] = {
            "missing_or_nonnumeric": int(reported.isna().sum()), "negative_values": int(reported.lt(0).sum()),
            "negative_outcome_minus_linked_intake": int(direct.lt(0).sum()),
            "elapsed_days_quantiles": quantiles(direct), "reported_days_quantiles": quantiles(reported),
            "reported_minus_elapsed_days_quantiles": quantiles((reported-direct)[comparable]),
            "reported_disagrees_with_elapsed_days_1e_6_tolerance": int(((reported-direct).abs().gt(1e-6) & comparable).sum()),
            "reported_disagrees_with_calendar_day_difference": int((reported.ne(calendar) & calendar.notna() & reported.notna()).sum())}
        result["linked_outcome_episode_keys"] = key_summary(o, ["animal_id", "_linked_intake"])
        grouped=o.groupby(["animal_id","_linked_intake"])
        sizes=grouped.size()
        multiple=sizes[sizes.gt(1)].index
        status_diversity=grouped.outcome_status.nunique().reindex(multiple)
        event_diversity=grouped._outcome.nunique().reindex(multiple)
        span=(grouped._outcome.max()-grouped._outcome.min()).dt.total_seconds()/86400
        result["repeated_linked_episode_diagnostics"]={
            "multiple_key_groups":len(multiple),
            "groups_with_one_literal_outcome_status":int(status_diversity.eq(1).sum()),
            "groups_with_multiple_literal_outcome_statuses":int(status_diversity.gt(1).sum()),
            "distinct_outcome_time_count_distribution":{str(k):int(v) for k,v in event_diversity.value_counts().sort_index().items()},
            "time_span_days_quantiles":quantiles(span.reindex(multiple))}

    counts_at_intake = joined._row.value_counts()
    result["intake_keys_with_no_candidate_outcome"] = int((~ui._row.isin(counts_at_intake.index)).sum())
    result["intake_keys_with_multiple_candidate_outcomes"] = int(counts_at_intake.gt(1).sum())
    result["outcome_rows_assigned_to_multiple_outcome_keys"] = int(counts_at_intake[counts_at_intake.gt(1)].sum())
    result["max_candidate_outcomes_per_intake_key"] = int(counts_at_intake.max()) if len(counts_at_intake) else 0
    cause = "outcome_type" if era == "legacy" else "outcome_status"
    matched = joined.loc[joined._row.notna()]
    cause_counts = matched.groupby("_row")[cause].nunique(dropna=False)
    result["intake_keys_with_multiple_distinct_outcome_categories"] = int(cause_counts.gt(1).sum())
    duration = (matched._outcome - matched._intake).dt.total_seconds()/86400
    result["candidate_duration_days_quantiles"] = quantiles(duration)
    result["candidate_outcome_before_intake_rows"] = int(duration.lt(0).sum())
    result["candidate_outcome_at_or_after_next_intake_rows"] = int((matched._next.notna() & matched._outcome.ge(matched._next)).sum())
    result["unmatched_is_not_confirmed_still_in_care"] = True
    return result

def overlap(left_name, right_name, frames, parsed):
    lp, rp = SPEC[left_name][1], SPEC[right_name][1]
    l, r = frames[left_name], frames[right_name]
    a = pd.DataFrame({"animal_id":l.animal_id, "t":parsed[left_name][lp].loc[l.index]}).dropna()
    b = pd.DataFrame({"animal_id":r.animal_id, "t":parsed[right_name][rp].loc[r.index]}).dropna()
    a = a.loc[~blank(a.animal_id)]; b = b.loc[~blank(b.animal_id)]
    exact_a, exact_b = set(map(tuple,a[["animal_id","t"]].to_numpy())), set(map(tuple,b[["animal_id","t"]].to_numpy()))
    ad = set(zip(a.animal_id, a.t.dt.strftime("%Y-%m-%d"))); bd = set(zip(b.animal_id, b.t.dt.strftime("%Y-%m-%d")))
    common = exact_a & exact_b
    left_ids,right_ids = set(l.animal_id.dropna()),set(r.animal_id.dropna())
    lo,hi = max(a.t.min(),b.t.min()),min(a.t.max(),b.t.max())
    return {"left":left_name,"right":right_name,"animal_ids_in_both":len(left_ids&right_ids),
            "unique_exact_animal_event_time_keys_in_both":len(common),
            "unique_animal_calendar_date_keys_in_both":len(ad&bd),
            "exact_time_shared_rows_left":sum((x,y) in common for x,y in zip(a.animal_id,a.t)),
            "exact_time_shared_rows_right":sum((x,y) in common for x,y in zip(b.animal_id,b.t)),
            "date_range_overlap_start":lo.isoformat() if lo<=hi else None,
            "right_first_minus_left_last_seconds":float((b.t.min()-a.t.max()).total_seconds()),
            "date_range_overlap_end":hi.isoformat() if lo<=hi else None,
            "left_rows_in_overlap_range":int(a.t.between(lo,hi).sum()) if lo<=hi else 0,
            "right_rows_in_overlap_range":int(b.t.between(lo,hi).sum()) if lo<=hi else 0,
            "interpretation":"Overlap counts are evidence of possible duplicate coverage, not permission to deduplicate/merge rows."}

def category_comparison(frames):
    pairs=[("legacy_intakes","animal_type","current_intakes","type"),
           ("legacy_intakes","intake_type","current_intakes","source_name"),
           ("legacy_intakes","intake_condition","current_intakes","intake_health_condition"),
           ("legacy_intakes","sex_upon_intake","current_intakes","sex"),
           ("legacy_outcomes","outcome_type","current_outcomes","outcome_status"),
           ("legacy_outcomes","sex_upon_outcome","current_outcomes","sex")]
    out=[]
    for ln,lc,rn,rc in pairs:
        a=set(frames[ln][lc].dropna().astype(str)); b=set(frames[rn][rc].dropna().astype(str))
        out.append({"left":ln+"."+lc,"right":rn+"."+rc,"left_values":sorted(a),"right_values":sorted(b),
                    "literal_values_shared":sorted(a&b),"left_only":sorted(a-b),"right_only":sorted(b-a),
                    "note":"Literal comparison only. No semantic category mapping has been selected."})
    return out

def audit_inputs(
    raw_dir: str | Path,
    source_commit: str = DEFAULT_SOURCE_COMMIT,
) -> dict:
    """Return deterministic aggregate diagnostics without modifying the inputs.

    Input bytes are guarded by before/after SHA256 and file identity/stat checks.
    Source provenance is caller-supplied: this function does not invoke Git,
    DVC, external reports, network services, workflows, or model functions.
    """
    if not isinstance(source_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("source_commit must be a full lowercase 40-character Git SHA")
    raw_dir = Path(raw_dir)
    source_before, signatures = {}, {}
    frames, parsed, bad, tables = {}, {}, {}, {}
    for name, (filename, primary, datecols) in SPEC.items():
        path = raw_dir / filename
        signatures[filename] = stat_sig(path)
        body = path.read_bytes()
        source_before[filename] = {
            "filename": filename,
            "size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "md5": hashlib.md5(body).hexdigest(),
        }
        rows = json.loads(body)
        del body
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"{filename}: expected a JSON record array")
        frame = pd.DataFrame(rows)
        tables[name], frames[name], parsed[name], bad[name] = profile(
            name, rows, frame, datecols, primary
        )
        del rows, frame
    known_outcomes = {
        "legacy_outcomes": OLD_EXITS,
        "current_outcomes": NEW_ADOPTIONS | NEW_OTHER_EXITS,
    }
    unknown = {}
    for name, allowed in known_outcomes.items():
        column = "outcome_type" if name.startswith("legacy") else "outcome_status"
        values = frames[name][column]
        unknown[name] = {
            "missing": int(blank(values).sum()),
            "unmapped_category_counts": counts(
                values[values.notna() & ~values.isin(allowed)]
            ),
        }
    pair = {era: pairing(era, frames, parsed, bad) for era in ["legacy", "current"]}
    cross = [
        overlap("legacy_intakes", "current_intakes", frames, parsed),
        overlap("legacy_outcomes", "current_outcomes", frames, parsed),
    ]
    asof = {}
    for name, cutoff in [
        ("legacy_intakes", "2025-05-05T00:00:00-05:00"),
        ("legacy_outcomes", "2025-05-05T00:00:00-05:00"),
        ("current_intakes", CURRENT_CUTOFFS["test"]),
        ("current_outcomes", CURRENT_CUTOFFS["test"]),
    ]:
        values = parsed[name][SPEC[name][1]]
        asof[name] = {
            "existing_MS2_cutoff": cutoff,
            "valid_main_event_rows_after_cutoff": int(values.gt(pd.Timestamp(cutoff)).sum()),
        }
    for filename, info in source_before.items():
        path = raw_dir / filename
        if stat_sig(path) != signatures[filename] or sha_file(path) != info["sha256"]:
            raise ValueError(f"{filename}: raw source changed during audit")
    module_dir = Path(__file__).resolve().parent
    return {
        "schema_version": 2,
        "status": "completed_real_raw_audit",
        "source_commit": source_commit,
        "source_commit_scope": "Caller-provided input provenance; audit_inputs does not inspect Git.",
        "input_files": source_before,
        "raw_files_before_after_sha256_and_stat_unchanged": True,
        "total_raw_rows": sum(table["rows"] for table in tables.values()),
        "source_code_sha256": {
            "audit_merged_inputs.py": sha_file(Path(__file__)),
            "furcast_data.py": sha_file(module_dir / "furcast_data.py"),
        },
        "aggregate_count_scopes": {
            "table_profiles": "Raw table rows except fields explicitly labeled after_exact_tabular_dedup.",
            "animal_identifier_shape": "Rows after exact tabular deduplication; no identifier values are returned.",
            "pairing_diagnostics": "Candidate relationships after exact tabular deduplication, before policy selection/quarantine.",
        },
        "table_profiles": tables,
        "pairing_diagnostics": pair,
        "cross_era_overlap": cross,
        "category_differences": category_comparison(frames),
        "existing_MS2_unmapped_outcome_categories": unknown,
        "existing_MS2_cutoff_diagnostics": asof,
        "raw_identifier_crosswalk_present_in_supplied_tables": False,
        "source_completeness": {
            "raw_input_byte_integrity": "Each file has MD5/SHA256 and before/after stat/SHA guards. Caller verifies these against its authorized input manifest.",
            "upstream_population_completeness_verified": False,
            "reason": "The four record arrays have no pagination/download/query manifest or independent upstream row-count assertion. Local date extrema/counts do not establish complete source coverage.",
            "current_timestamp_column": "Profiled as a source field; its semantics and fetch/snapshot time are not inferred solely from its name.",
            "observation_window_caution": "Unmatched intakes do not establish confirmed ongoing care or an administrative censoring date. Migration overlap alone does not establish row identity.",
        },
        "privacy": {
            "row_level_names_locations_addresses_animal_or_source_ids_exported": False,
            "outputs": "Only schemas, aggregate counts/date ranges, whitelisted category frequencies and provenance digests.",
        },
        "actions": {
            "network_requests": 0,
            "models_or_training_run": False,
            "DVC_or_shared_dependencies_modified": False,
            "MS3_merge_dedup_label_split_policy_selected_or_materialized": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-commit", default=DEFAULT_SOURCE_COMMIT)
    args = parser.parse_args()
    report = audit_inputs(args.raw_dir, source_commit=args.source_commit)
    content = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

