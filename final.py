# Created by Shivansh Sahni, Founder & President of Learn To Code.
# Pipeline overview: SciSpaCy NER + BioBERT contextual scoring + Levenshtein normalization.

import numpy as np
import pandas as pd
import re

def norm_word(s: str) -> str:
    return re.sub(r"[^a-z]", "", str(s).lower()).strip()


def has_interaction(interactions_df: pd.DataFrame, drug_a: str, drug_b: str) -> bool:
    a = norm_word(drug_a)
    b = norm_word(drug_b)
    if not a or not b:
        return False
    col_a = "Drug Name"
    col_b = "Interacting Drug Name"
    for _, r in interactions_df.iterrows():
        x = norm_word(r[col_a])
        y = norm_word(r[col_b])
        if {x, y} == {a, b}:
            return True
    return False


def get_interaction_descriptions(interactions_df: pd.DataFrame, drug_a: str, drug_b: str) -> list[str]:
    a = norm_word(drug_a)
    b = norm_word(drug_b)
    if not a or not b:
        return []
    col_a = "Drug Name"
    col_b = "Interacting Drug Name"
    col_d = "Interaction Description"

    out = []
    for _, r in interactions_df.iterrows():
        x = norm_word(r[col_a])
        y = norm_word(r[col_b])
        if {x, y} == {a, b}:
            desc = "" if pd.isna(r[col_d]) else str(r[col_d]).strip()
            out.append(desc)
    return [d for d in out if d]


def load_scispacy(model_name: str = "en_ner_bc5cdr_md", disable: tuple[str, ...] = ("lemmatizer",)):
    import spacy
    nlp = spacy.load(model_name, disable=list(disable))
    if "sentencizer" not in nlp.pipe_names:
        nlp.add_pipe("sentencizer")
    return nlp


def scispacy_extract_mentions(text: str, nlp, labels: set[str] | None = None, min_len: int = 3):
    labels = labels or {"CHEMICAL", "DRUG", "MEDICATION"}
    doc = nlp(text)

    out = []
    for ent in doc.ents:
        if ent.label_ not in labels:
            continue
        span = ent.text.strip()
        if len(span) < min_len:
            continue

        left = max(0, ent.start_char - 60)
        right = min(len(text), ent.end_char + 60)
        out.append(
            {
                "mention": span,
                "label": ent.label_,
                "start": ent.start_char,
                "end": ent.end_char,
                "context": text[left:right].replace("\n", " "),
            }
        )

    seen = set()
    uniq = []
    for r in out:
        k = (r["start"], r["end"], r["mention"].lower())
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)

    return uniq


def load_biobert(model_name: str = "dmis-lab/biobert-base-cased-v1.1", device: str | None = None):
    import torch
    from transformers import AutoTokenizer, AutoModel

    dev = device or ("cuda" if torch.cuda.is_available() else "cpu")

    tok = AutoTokenizer.from_pretrained(model_name)
    mdl = AutoModel.from_pretrained(model_name)
    mdl.to(dev)
    mdl.eval()

    return tok, mdl, dev


def _mean_pool(last_hidden_state, attention_mask):
    import torch
    mask = attention_mask.unsqueeze(-1).type_as(last_hidden_state)
    summed = (last_hidden_state * mask).sum(dim=1)
    counts = mask.sum(dim=1).clamp(min=1)
    return summed / counts


def biobert_encode(texts: list[str], tok, mdl, device: str, max_len: int = 32, batch_size: int = 32):
    import torch

    vecs = []
    with torch.no_grad():
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            x = tok(batch, return_tensors="pt", padding=True, truncation=True, max_length=max_len)
            x = {k: v.to(device) for k, v in x.items()}
            y = mdl(**x).last_hidden_state
            pooled = _mean_pool(y, x["attention_mask"])
            pooled = torch.nn.functional.normalize(pooled, dim=1)
            vecs.append(pooled.detach().cpu())
    return torch.cat(vecs, dim=0)


def biobert_cosine(vec_a, vec_b) -> float:
    import torch
    return torch.nn.functional.cosine_similarity(vec_a, vec_b, dim=0).item()


def rank_candidates_with_biobert(mention: str, candidates: list[str], tok, mdl, device: str):
    m_vec = biobert_encode([mention], tok, mdl, device, max_len=24, batch_size=1)[0]
    c_vecs = biobert_encode(candidates, tok, mdl, device, max_len=24, batch_size=32)

    import torch
    sims = torch.mv(c_vecs, m_vec)
    best_i = int(torch.argmax(sims).item())
    return candidates[best_i], float(sims[best_i].item())


def load_words(path) -> set[str]:
    ws = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            w = norm_word(line)
            if w:
                ws.add(w)
    return ws


def load_all_drugs(path):
    df = pd.read_csv(path)
    required = {"checked_name", "source_type", "final_name"}
    if not required.issubset(set(df.columns)):
        raise ValueError("all_drugs.csv must have columns: checked_name, source_type, final_name")

    df = df.dropna(subset=["checked_name", "final_name"]).copy()
    df["checked_norm"] = df["checked_name"].map(norm_word)
    df["final_name"] = df["final_name"].astype(str).str.strip()
    df["source_type"] = df["source_type"].astype(str).str.strip().str.lower()

    priority = {"unique": 0, "alias": 1, "synonym": 2}
    df["prio"] = df["source_type"].map(priority).fillna(9).astype(int)

    df = df.sort_values(["checked_norm", "prio"])
    lookup = {}
    for _, r in df.iterrows():
        k = r["checked_norm"]
        if k and k not in lookup:
            lookup[k] = (r["final_name"], r["source_type"])

    vocab_norm = sorted(lookup.keys())
    return vocab_norm, lookup


def tokenize(text: str, min_len: int = 5):
    raw = re.findall(r"[A-Za-z]+", text)
    out = []
    for t in raw:
        w = norm_word(t)
        if len(w) >= min_len:
            out.append(w)
    return out


def best_match(token: str, vocab_norm: list[str], max_edits: int = 3):
    from rapidfuzz.distance import Levenshtein

    best = None
    best_d = None
    for v in vocab_norm:
        if abs(len(v) - len(token)) > 1:
            continue
        if v[0] != token[0]:
            continue
        d = Levenshtein.distance(token, v)
        if best_d is None or d < best_d:
            best_d = d
            best = v
            if best_d == 0:
                break
    if best_d is not None and best_d <= max_edits:
        return best, best_d
    return None, None

def build_interaction_map(interactions_path: str):
    df = pd.read_csv(interactions_path)

    col_a = "Drug Name"
    col_b = "Interacting Drug Name"
    col_d = "Interaction Description"

    a = df[col_a].astype(str).map(norm_word)
    b = df[col_b].astype(str).map(norm_word)

    k1 = np.minimum(a.to_numpy(), b.to_numpy())
    k2 = np.maximum(a.to_numpy(), b.to_numpy())

    desc = df[col_d].fillna("").astype(str).str.strip()

    tmp = pd.DataFrame({"k1": k1, "k2": k2, "desc": desc})
    tmp = tmp[(tmp["k1"] != "") & (tmp["k2"] != "")]

    def uniq_join(x):
        seen = set()
        out = []
        for s in x:
            s = s.strip()
            if not s or s in seen:
                continue
            seen.add(s)
            out.append(s)
        return out

    grouped = tmp.groupby(["k1", "k2"])["desc"].apply(uniq_join)
    return grouped.to_dict()


def print_interactions(final_drugs_pretty: list[str], interaction_map: dict):
    print("\n" + "=" * 72)
    print("INTERACTIONS FOUND")
    print("=" * 72)

    norm_to_pretty = {norm_word(x): x for x in final_drugs_pretty}
    norms = sorted(set(norm_to_pretty.keys()))

    any_found = False
    for i in range(len(norms)):
        for j in range(i + 1, len(norms)):
            a = norms[i]
            b = norms[j]
            key = (a, b)
            descs = interaction_map.get(key)
            if not descs:
                continue

            any_found = True
            pa = norm_to_pretty.get(a, a.title())
            pb = norm_to_pretty.get(b, b.title())

            line = f"{pa} ↔ {pb}"
            print(f"\n• {line}")
            print("  " + "-" * min(len(line), 68))

            for d in descs:
                print(f"  {d}")

    if not any_found:
        print("✓ No interactions found in the interaction dataset for these drugs.")
    print("\n" + "=" * 72)

def main():
    import warnings
    warnings.filterwarnings("ignore", category=FutureWarning)

    all_drugs_path = "all_drugs.csv"
    text_path = "note.txt"
    words_path = "words.txt"
    interactions_path = "interaction_data.csv"
    out_path = "detected_drugs.csv"
    min_token_len = 5

    vocab_norm, lookup = load_all_drugs(all_drugs_path)
    dictionary_words = load_words(words_path)

    text = open(text_path, "r", encoding="utf-8").read()

    rows = []
    for t in tokenize(text, min_len=min_token_len):
        if t in lookup:
            final_name, source_type = lookup[t]
            rows.append({"mention": t, "matched_drug": final_name, "match_type": source_type, "edit_distance": 0})
            continue

        if t in dictionary_words:
            continue

        m, d = best_match(t, vocab_norm, 3)
        if m is None:
            continue
        final_name, source_type = lookup.get(m, (m, "unknown"))
        rows.append({"mention": t, "matched_drug": final_name, "match_type": source_type, "edit_distance": d})

    out = (
        pd.DataFrame(rows)
        .drop_duplicates(subset=["mention", "matched_drug", "match_type"])
        .sort_values(["matched_drug", "edit_distance", "mention"], ascending=[True, True, True])
        .reset_index(drop=True)
    )
    _ = np.unique(out["matched_drug"].to_numpy())
    out.to_csv(out_path, index=False)

    final_drugs_pretty = np.unique(out["matched_drug"].astype(str).to_numpy()).tolist()

    print("\n" + "=" * 72)
    print("FINAL DRUG LIST")
    print("=" * 72)
    for d in final_drugs_pretty:
        print(f"• {d}")

    interaction_map = build_interaction_map(interactions_path)
    print_interactions(final_drugs_pretty, interaction_map)

if __name__ == "__main__":
    main()
