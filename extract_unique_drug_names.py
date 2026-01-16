import pandas as pd

# ---- CONFIG ----
INPUT_CSV = "interaction_data.csv"
OUTPUT_CSV = "unique_drug_names.csv"

DRUG_COL = "Drug Name"
INTERACTING_COL = "Interacting Drug Name"
# ----------------

def main():
    df = pd.read_csv(INPUT_CSV)

    if DRUG_COL not in df.columns or INTERACTING_COL not in df.columns:
        raise ValueError(
            f"CSV must contain columns '{DRUG_COL}' and '{INTERACTING_COL}'"
        )

    # Collect and clean names
    names = pd.concat(
        [df[DRUG_COL], df[INTERACTING_COL]],
        ignore_index=True
    )

    names = (
        names.dropna()
             .astype(str)
             .str.strip()
             .replace("", pd.NA)
             .dropna()
    )

    unique_names = sorted(set(names.tolist()))

    out_df = pd.DataFrame({"drug_name": unique_names})
    out_df.to_csv(OUTPUT_CSV, index=False)

    print(f"Saved {len(out_df)} unique drug names to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
