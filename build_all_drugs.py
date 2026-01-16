import pandas as pd
import re


def norm(s: str) -> str:
    s = str(s).lower().strip()
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


def rxcui_key(x) -> str:
    if pd.isna(x):
        return ""
    try:
        return str(int(float(x)))
    except Exception:
        s = str(x).strip()
        if s.endswith(".0"):
            s = s[:-2]
        return s


unique_df = pd.read_csv("unique_drug_names.csv")
aliases_df = pd.read_csv("aliases.csv")
d2r_df = pd.read_csv("rxnorm_from_drugbank_drug_to_rxcui.csv")
syn_df = pd.read_csv("rxnorm_from_drugbank_rxcui_synonyms.csv")


unique_col = unique_df.columns[0]
alias_col, alias_canon_col = aliases_df.columns[:2]


drugbank_col = None
for c in d2r_df.columns:
    cl = c.lower()
    if "drug_name" in cl or (("drug" in cl or "name" in cl) and "rxcui" not in cl):
        drugbank_col = c
        break
if drugbank_col is None:
    drugbank_col = d2r_df.columns[0]

rxcui_col = None
for c in d2r_df.columns:
    if "rxcui" in c.lower():
        rxcui_col = c
        break
if rxcui_col is None:
    rxcui_col = d2r_df.columns[1]


syn_rxcui_col = None
for c in syn_df.columns:
    if "rxcui" in c.lower():
        syn_rxcui_col = c
        break
if syn_rxcui_col is None:
    syn_rxcui_col = syn_df.columns[0]

syn_name_col = None
for c in syn_df.columns:
    cl = c.lower()
    if "syn" in cl or "name" in cl or "term" in cl or "string" in cl:
        if "rxcui" not in cl:
            syn_name_col = c
            break
if syn_name_col is None:
    syn_name_col = syn_df.columns[1]


unique_names = unique_df[unique_col].dropna().astype(str).str.strip().tolist()
unique_norm = {norm(x): x for x in unique_names if norm(x)}


drugbank_to_rxcui = {}
rxcui_to_drugbank = {}

for _, r in d2r_df.iterrows():
    name = str(r[drugbank_col]).strip()
    rx = rxcui_key(r[rxcui_col])
    n = norm(name)
    if n in unique_norm and rx:
        canon = unique_norm[n]
        drugbank_to_rxcui[canon] = rx
        rxcui_to_drugbank[rx] = canon


rows = []

for canon in unique_names:
    rows.append({"checked_name": canon, "source_type": "unique", "final_name": canon})

for _, r in aliases_df.iterrows():
    alias = str(r[alias_col]).strip()
    canon = str(r[alias_canon_col]).strip()
    n = norm(canon)
    if n in unique_norm and alias:
        rows.append({"checked_name": alias, "source_type": "alias", "final_name": unique_norm[n]})

for _, r in syn_df.iterrows():
    rx = rxcui_key(r[syn_rxcui_col])
    syn = str(r[syn_name_col]).strip()
    if rx in rxcui_to_drugbank and syn:
        rows.append({"checked_name": syn, "source_type": "synonym", "final_name": rxcui_to_drugbank[rx]})


out = (
    pd.DataFrame(rows)
    .assign(checked_norm=lambda x: x["checked_name"].map(norm))
    .drop_duplicates(subset=["checked_norm", "final_name"])
    .drop(columns="checked_norm")
    .sort_values(["final_name", "source_type", "checked_name"])
    .reset_index(drop=True)
)

out.to_csv("all_drugs.csv", index=False)

print("unique:", sum(out["source_type"] == "unique"))
print("alias:", sum(out["source_type"] == "alias"))
print("synonym:", sum(out["source_type"] == "synonym"))
print("total:", len(out))
