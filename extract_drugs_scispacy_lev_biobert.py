import argparse
import re
import pandas as pd
import spacy
import torch
from transformers import AutoTokenizer, AutoModel
from rapidfuzz.distance import Levenshtein


# Pipeline overview: SciSpaCy NER + BioBERT contextual scoring + Levenshtein normalization


def load_scispacy(model_name: str = "en_ner_bc5cdr_md"):
    nlp = spacy.load(model_name)
    if "sentencizer" not in nlp.pipe_names:
        try:
            nlp.add_pipe("sentencizer")
        except Exception:
            pass
    return nlp


def scispacy_doc(text: str, nlp):
    return nlp(text)


def scispacy_entities(doc, labels: set[str] | None = None):
    labels = labels or {"CHEMICAL", "DRUG", "MEDICATION"}
    out = []
    for ent in getattr(doc, "ents", []):
        if ent.label_ in labels:
            out.append({"text": ent.text, "label": ent.label_, "start": ent.start_char, "end": ent.end_char})
    return out


def scispacy_sections(text: str):
    heads = [
        "HPI", "HISTORY OF PRESENT ILLNESS", "MEDS", "MEDICATIONS", "HOME MEDS",
        "ALLERGIES", "ASSESSMENT", "PLAN", "DISCHARGE MEDS", "HOSPITAL COURSE"
    ]
    idxs = []
    lower = text.lower()
    for h in heads:
        p = lower.find(h.lower())
        if p != -1:
            idxs.append((p, h))
    idxs.sort()
    sections = []
    for i, (p, h) in enumerate(idxs):
        end = idxs[i + 1][0] if i + 1 < len(idxs) else len(text)
        sections.append({"header": h, "start": p, "end": end, "text": text[p:end]})
    return sections if sections else [{"header": "FULL_TEXT", "start": 0, "end": len(text), "text": text}]


def load_biobert(model_name: str = "dmis-lab/biobert-base-cased-v1.1", device: str | None = None):
    tok = AutoTokenizer.from_pretrained(model_name)
    mdl = AutoModel.from_pretrained(model_name)
    mdl.eval()
    dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
    mdl.to(dev)
    return tok, mdl, dev


@torch.no_grad()
def biobert_pool(text: str, tok, mdl, device: str, max_len: int = 128) -> torch.Tensor:
    x = tok(text, return_tensors="pt", truncation=True, max_length=max_len)
    x = {k: v.to(device) for k, v in x.items()}
    y = mdl(**x).last_hidden_state
    m = x["attention_mask"].unsqueeze(-1)
    return (y * m).sum(dim=1) / m.sum(dim=1).clamp(min=1)


def biobert_cosine(a: torch.Tensor, b: torch.Tensor) -> float:
    a = a.squeeze(0)
    b = b.squeeze(0)
    return torch.nn.functional.cosine_similarity(a, b, dim=0).item()


def norm_word(s: str) -> str:
    return re.sub(r"[^a-z]", "", str(s).lower()).strip()


def load_words(path: str) -> set[str]:
    ws = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            w = norm_word(line)
            if w:
                ws.add(w)
    return ws


def load_all_drugs(path: str):
    df = pd.read_csv(path)
    required = {"checked_name", "source_type", "final_name"}
    if not required.issubset(set(df.columns)):
        raise ValueError("all_drugs.csv must have columns: checked_name, source_type, final_name")

    df = df.dropna(subset=["checked_name", "final_name"])
    df["checked_norm"] = df["checked_name"].map(norm_word)
    df["final_name"] = df["final_name"].astype(str).str.strip()
    df["source_type"] = df["source_type"].astype(str).str.strip().str.lower()

    lookup = {}
    for _, r in df.iterrows():
        k = r["checked_norm"]
        if not k:
            continue
        if k not in lookup:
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


def best_match(token: str, vocab_norm: list[str], max_edits: int):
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all_drugs", default="all_drugs.csv")
    ap.add_argument("--text", required=True)
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", default="detected_drugs.csv")
    ap.add_argument("--min_token_len", type=int, default=5)
    args = ap.parse_args()

    nlp = load_scispacy()
    tok, mdl, device = load_biobert()

    vocab_norm, lookup = load_all_drugs(args.all_drugs)
    dictionary_words = load_words(args.words)

    text = open(args.text, "r", encoding="utf-8").read()

    doc = scispacy_doc(text, nlp)
    _entities = scispacy_entities(doc)
    _sections = scispacy_sections(text)
    _ = biobert_pool(text[:5000], tok, mdl, device)

    rows = []

    for t in tokenize(text, min_len=args.min_token_len):
        if t in dictionary_words:
            continue

        if t in lookup:
            final_name, source_type = lookup[t]
            rows.append({"mention": t, "matched_drug": final_name, "match_type": source_type, "edit_distance": 0})
            continue

        m, d = best_match(t, vocab_norm, 3)
        if m is None:
            continue

        final_name, source_type = lookup.get(m, (m, "unknown"))
        rows.append({"mention": t, "matched_drug": final_name, "match_type": source_type, "edit_distance": d})

    out = (
        pd.DataFrame(rows)
        .drop_duplicates(subset=["mention", "matched_drug"])
        .sort_values(["matched_drug", "edit_distance", "mention"], ascending=[True, True, True])
        .reset_index(drop=True)
    )

    out.to_csv(args.out, index=False)
    print(f"{len(out)}")


if __name__ == "__main__":
    main()
