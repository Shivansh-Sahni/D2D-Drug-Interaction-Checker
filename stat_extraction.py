import pandas as pd

# ---- CONFIG ----
CSV_PATH = "interaction_data.csv"  # change to your file name/path
# ----------------

def main():
    df = pd.read_csv(CSV_PATH)

    print("=== BASIC INFO ===")
    print(f"Total rows: {len(df)}")
    print()

    # Column names (adjust if yours differ)
    drug_id_col = "Drug ID"
    drug_name_col = "Drug Name"
    inter_id_col = "Interacting Drug ID"
    inter_name_col = "Interacting Drug Name"
    desc_col = "Interaction Description"

    print("=== UNIQUE COUNTS ===")
    print(f"Unique Drug IDs: {df[drug_id_col].nunique()}")
    print(f"Unique Drug Names: {df[drug_name_col].nunique()}")
    print(f"Unique Interacting Drug IDs: {df[inter_id_col].nunique()}")
    print(f"Unique Interacting Drug Names: {df[inter_name_col].nunique()}")
    print(f"Unique Interaction Descriptions: {df[desc_col].nunique()}")
    print()

    # Unique drugs across both columns
    all_drug_ids = pd.concat([
        df[drug_id_col],
        df[inter_id_col]
    ]).dropna().unique()

    all_drug_names = pd.concat([
        df[drug_name_col],
        df[inter_name_col]
    ]).dropna().unique()

    print("=== COMBINED TOTALS ===")
    print(f"Total unique Drug IDs (both columns): {len(all_drug_ids)}")
    print(f"Total unique Drug Names (both columns): {len(all_drug_names)}")

if __name__ == "__main__":
    main()
