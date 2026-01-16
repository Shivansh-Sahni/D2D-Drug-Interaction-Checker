import time
import json
import argparse
from typing import Optional, Dict, List, Tuple, Set

import pandas as pd
import numpy as np
import requests
from tqdm import tqdm
from rapidfuzz import fuzz


RXNAV_BASE = "https://rxnav.nlm.nih.gov/REST"


def _get_json(url: str, params: dict | None = None, timeout: int = 30, retries: int = 3) -> dict:
    last_err = None
    for _ in range(retries):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
            time.sleep(1.0)
    raise RuntimeError(f"RxNav request failed: {url} params={params} err={last_err}")


def find_rxcui_by_string(term: str) -> Optional[str]:
    # RxNav supports .json responses for many endpoints
    url = f"{RXNAV_BASE}/rxcui.json"
    data = _get_json(url, params={"name": term})
    ids = data.get("idGroup", {}).get("rxnormId", [])
    if ids:
        return ids[0]
    return None


def approximate_rxcui(term: str, max_entries: int = 1) -> Optional[str]:
    # Approximate match: returns candidate RxCUIs with scores
    # Docs: getApproximateMatch :contentReference[oaicite:4]{index=4}
    url = f"{RXNAV_BASE}/approximateTerm.json"
    data = _get_json(url, params={"term": term, "maxEntries": max_entries})
    cands = data.get("approximateGroup", {}).get("candidate", [])
    if not cands:
        return None
    # Candidate dict has 'rxcui' and 'score'
    return cands[0].get("rxcui")


def get_concept_properties(rxcui: str) -> Dict[str, Optional[str]]:
    # Docs: getRxConceptProperties :contentReference[oaicite:5]{index=5}
    url = f"{RXNAV_BASE}/rxcui/{rxcui}/properties.json"
    data = _get_json(url)
    props = data.get("properties", {}) or {}
    return {
        "rxcui": rxcui,
        "name": props.get("name"),
        "tty": props.get("tty"),
        "synonym": props.get("synonym"),
    }


def get_all_related_names(rxcui: str) -> Set[str]:
    # Docs: getAllRelatedInfo :contentReference[oaicite:6]{index=6}
    url = f"{RXNAV_BASE}/rxcui/{rxcui}/allrelated.json"
    data = _get_json(url)

    names: Set[str] = set()

    # The response structure: allRelatedGroup -> conceptGroup[]
    groups = data.get("allRelatedGroup", {}).get("conceptGroup", []) or []
    for g in groups:
        props = g.get("conceptProperties", []) or []
        for p in props:
            n = p.get("name")
            if n:
                names.add(n.strip())

    return names


def normalize_input_name(s: str) -> str:
    s = str(s).strip()
    s = s.replace("\u00a0", " ")
    s = " ".join(s.split())
    return s


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="Path to interaction_data.csv")
    parser.add_argument("--drug_col", default="Drug Name")
    parser.add_argument("--inter_col", default="Interacting Drug Name")
    parser.add_argument("--out_prefix", default="rxnorm_vocab")
    parser.add_argument("--sleep", type=float, default=0.2, help="Seconds between API calls (be polite)")
    args = parser.parse_args()

    df = pd.read_csv(args.csv)

    if args.drug_col not in df.columns or args.inter_col not in df.columns:
        raise ValueError(f"CSV must contain columns '{args.drug_col}' and '{args.inter_col}'")

    names = pd.concat([df[args.drug_col], df[args.inter_col]], ignore_index=True)
    names = names.dropna().map(normalize_input_name)
    names = names[names != ""]
    unique_names = sorted(set(names.tolist()))

    print(f"Unique drug-name strings in CSV: {len(unique_names):,}")

    # Caches so reruns are fast
    name_to_rxcui: Dict[str, Optional[str]] = {}
    rxcui_to_syns: Dict[str, Set[str]] = {}

    rows = []

    for term in tqdm(unique_names, desc="Mapping names → RxCUI"):
        # Try direct lookup first
        rxcui = find_rxcui_by_string(term)
        time.sleep(args.sleep)

        # Fallback: approximate match
        if rxcui is None:
            rxcui = approximate_rxcui(term, max_entries=1)
            time.sleep(args.sleep)

        name_to_rxcui[term] = rxcui

        rows.append({
            "input_name": term,
            "rxcui": rxcui
        })

    map_df = pd.DataFrame(rows)

    # Optional: also fetch canonical properties for matched RxCUIs
    props_rows = []
    for rxcui in tqdm(sorted(set(map_df["rxcui"].dropna().astype(str))), desc="Fetching RxCUI properties"):
        props = get_concept_properties(rxcui)
        props_rows.append(props)
        time.sleep(args.sleep)

    props_df = pd.DataFrame(props_rows)

    # Fetch synonym/related names
    syn_rows = []
    for rxcui in tqdm(sorted(set(map_df["rxcui"].dropna().astype(str))), desc="Fetching related names (synonyms)"):
        names_set = get_all_related_names(rxcui)
        rxcui_to_syns[rxcui] = names_set
        for n in names_set:
            syn_rows.append({"rxcui": rxcui, "name": n})
        time.sleep(args.sleep)

    syn_df = pd.DataFrame(syn_rows).drop_duplicates()

    out_map = f"{args.out_prefix}_drug_to_rxcui.csv"
    out_props = f"{args.out_prefix}_rxcui_properties.csv"
    out_syn = f"{args.out_prefix}_rxcui_synonyms.csv"

    map_df.to_csv(out_map, index=False)
    props_df.to_csv(out_props, index=False)
    syn_df.to_csv(out_syn, index=False)

    print("\nSaved:")
    print(f"  {out_map}")
    print(f"  {out_props}")
    print(f"  {out_syn}")

    # Quick quality report
    matched = map_df["rxcui"].notna().sum()
    print(f"\nMatched to RxCUI: {matched:,} / {len(map_df):,} ({matched/len(map_df)*100:.1f}%)")
    if matched < len(map_df):
        print("Unmatched examples:")
        print(map_df[map_df["rxcui"].isna()].head(20).to_string(index=False))


if __name__ == "__main__":
    main()
