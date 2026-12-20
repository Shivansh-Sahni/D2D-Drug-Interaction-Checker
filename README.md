# D2D · Drug interaction checker

D2D finds possible medication names in free text, shows how each spelling maps to a drug, and looks up pairs in a local table. You can follow a match from `Coumadn` to `Coumadin` to `Warfarin` and see exactly which record triggered the result.

**Research prototype.** The bundled example covers four drugs and one pair. Use synthetic text only. A missing match does not establish safety.

[Run locally](#run-locally) · [How matching works](docs/methods.md) · [Use your own tables](docs/data.md) · [Example JSON](docs/example.json)

![D2D showing four normalized names, six pairs checked and one matching record](docs/demo.png)

## Run locally

Use Python 3.10 or newer. The demo includes the sample text and tables. It needs no API key or model download.

```sh
git clone https://github.com/Shivansh-Sahni/D2D-Drug-Interaction-Checker.git
cd D2D-Drug-Interaction-Checker
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[web]"
d2d serve
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). On Windows, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell. For the CLI alone, install with `python -m pip install .`.

## Try the example

> Home meds: Coumadn, aspirin, Glucophage, lisinpril.

| Note text | Vocabulary match | Canonical drug | Edits |
|---|---|---|---:|
| Coumadn | Coumadin | Warfarin | 1 |
| aspirin | aspirin | Aspirin | 0 |
| Glucophage | Glucophage | Metformin | 0 |
| lisinpril | lisinopril | Lisinopril | 1 |

The four distinct drugs form six unordered pairs. Only **Aspirin ↔ Warfarin** has a record in the [demo table](d2d/demo/interaction_data.csv), based on the [warfarin label on DailyMed](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=545ec40d-2db1-4581-b3ec-ce195e5f5400).

Select **Exact only** and check the note again. The two misspellings drop out, leaving aspirin and metformin. The pair disappears because extraction changed. This is why D2D shows the matching evidence next to the result.

```sh
d2d demo
d2d demo --max-edits 0
d2d demo --json
d2d demo --csv mentions.csv
```

## Project guide

| Path | Purpose |
|---|---|
| [d2d/engine.py](d2d/engine.py) | Tokenization, spelling distance, ambiguous matches and pair lookup |
| [d2d/cli.py](d2d/cli.py) · [prepare.py](d2d/prepare.py) | Local analysis, exports and conversion of user-supplied XML |
| [d2d/api.py](d2d/api.py) · [web/](d2d/web/) | FastAPI and the browser demo |
| [d2d/demo/](d2d/demo/) | Synthetic note, medication vocabulary and example pair |
| [tests/](tests/) | Regression tests for the engine, command line, data conversion and API |

For development, install `python -m pip install -e ".[web,test]"` and run `python -m unittest discover -s tests -v`. The [CI workflow](.github/workflows/ci.yml) also checks formatting, linting and the installed CLI.

The [original research scripts](https://github.com/Shivansh-Sahni/D2D-Drug-Interaction-Checker/tree/55ebc69c524db3bc4cba67f92d06b2aa398a7b09) remain available in the project history. See the [method notes](docs/methods.md#implementation-history) for what changed.
