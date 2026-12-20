# Local data guide

The browser uses only the [bundled example](../d2d/demo/). Use the CLI to work with your own authorized reference tables and synthetic notes. Keep inputs and generated reports under the ignored `local/` directory.

## Run with CSV files

From the repository root, copy the example into a working directory to test the file layout.

```sh
mkdir -p local/tables
cp d2d/demo/*.csv local/tables/
cp d2d/demo/note.txt local/note.txt
d2d check local/note.txt --tables local/tables --json
d2d check local/note.txt --tables local/tables --csv local/mentions.csv
```

The CSV export contains one row per resolved mention. It refuses to overwrite an existing file. JSON also includes thresholds, ambiguous mentions, distinct drugs, pair counts and evidence. Exports can contain original words from the note.

### Vocabulary

Use UTF-8 and a header row in [all_drugs.csv](../d2d/demo/all_drugs.csv).

| Column | Contents |
|---|---|
| `checked_name` | Spelling or variant to recognize |
| `source_type` | `unique`, `alias`, `synonym` or `abbreviation` |
| `final_name` | Canonical display name used for interaction lookup |

Use consistent canonical names. Ordinary lookup keys retain lowercase ASCII letters and digits and remove punctuation and spaces. Different substances can collide under this rule. Check mappings before use. Abbreviations are separate case-sensitive tokens and are never fuzzy candidates.

### Interaction records

[interaction_data.csv](../d2d/demo/interaction_data.csv) requires `Drug Name`, `Interacting Drug Name` and `Interaction Description`. An optional `Severity` column passes through unchanged. Endpoint order does not matter. IDs in other columns are ignored during lookup.

## Convert a local XML export

If you have a trusted DrugBank XML export that you are authorized to use, choose a new output directory.

```sh
d2d prepare local/full_database.xml local/imported
d2d check local/note.txt --tables local/imported --max-edits 1 --json
```

The converter reads top-level drug names, English or unlabeled synonyms and interaction entries. Review the resulting spellings and add curated aliases or abbreviations as needed. Product names and RxNorm enrichment are outside this conversion step. The converter has been tested with synthetic XML. No full database is distributed.

For reproducibility, record the source version, vocabulary changes, word list, thresholds and Git commit alongside each run. Use `--words PATH` for a custom newline-delimited dictionary and `--min-length N` to change the ordinary token minimum.

## Local API

Start `d2d serve`. The server listens on `127.0.0.1` and serves the same example through `GET /api/example` and `POST /api/check`. The latter accepts up to 5,000 characters and a spelling limit from 0 to 3.

```sh
curl -s http://127.0.0.1:8000/api/check \
  -H 'Content-Type: application/json' \
  -d '{"text":"Coumadn, ASA, Glucophage, lisinpril","max_edits":3}'
```

The demo has no authentication or patient-data safeguards. Keep it on localhost and use invented text only.
