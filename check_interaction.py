import pandas as pd
import re

def norm(s):
    return re.sub(r"[^a-z]", "", str(s).lower())

def has_interaction(csv_path, drug_a, drug_b):
    df = pd.read_csv(csv_path)

    a = norm(drug_a)
    b = norm(drug_b)

    for _, r in df.iterrows():
        x = norm(r["Drug Name"])
        y = norm(r["Interacting Drug Name"])
        if {x, y} == {a, b}:
            return True

    return False


# example
print(has_interaction("interaction_data.csv", "apixaban", "ibuprofen"))
