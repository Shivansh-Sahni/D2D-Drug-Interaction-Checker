# From a note to a pair record

D2D separates two questions. Which medication names might the text mention? Which pairs of those names have entries in the supplied table? Each answer can be inspected independently in the [example report](example.json).

## Matching rules

1. **Find spans.** Split the input into runs of ASCII letters. Keep the original spelling and zero-based character offsets, with the end excluded. The default minimum length is five. Explicit abbreviations such as `ASA` can bypass that threshold only with an exact, case-sensitive match.
2. **Resolve exact names.** Compare the lowercase token to the vocabulary first. When a spelling appears under several source types, prefer canonical names, then aliases, then synonyms.
3. **Filter ordinary words.** If an unmatched token appears in the [word list](../d2d/words.txt), skip fuzzy matching for that token. The word list comes from the original repository. Its upstream version is undocumented.
4. **Compare spellings.** Consider names with the same first letter and a length difference of at most one. Use [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) to compute Levenshtein distance. Keep candidates at the lowest distance within the allowed limit, three by default. A value of zero disables fuzzy matching.
5. **Handle ties.** If the best candidates name different drugs, record them in `ambiguous`. That mention contributes no drug to the pair check. Repeated resolved mentions keep their own offsets while each canonical drug enters the lookup once.
6. **Look up evidence.** For *n* distinct drugs, there are *n(n − 1) / 2* possible unordered pairs. The engine streams the interaction CSV once and retains rows whose distinct endpoints are both present. Duplicate descriptions with the same severity collapse. A row with a blank description still counts as a record.

## Reproduce the two examples

The [default note](../d2d/demo/note.txt) uses `aspirin`. The presentation variant uses `ASA`. Both should resolve to the same four canonical drugs.

```python
from d2d import Checker

checker = Checker.demo()
result = checker.check("Home meds: Coumadn, ASA, Glucophage, lisinpril.")
print(result["drugs"])
print(result["interactions"])
```

| Input and settings | Distinct drugs | Possible pairs | Pairs with a record |
|---|---:|---:|---:|
| Default note, up to three edits | 4 | 6 | 1 |
| Presentation variant, up to three edits | 4 | 6 | 1 |
| Default note, exact only | 2 | 1 | 0 |
| Empty note | 0 | 0 | 0 |

These are regression examples. They provide no estimate of clinical sensitivity, specificity or real-world accuracy.

## Limitations

- A matching name may describe a discontinued, historical, hypothetical or negated medication. The pipeline does not establish co-administration, dose, timing or route.
- Single-token matching misses many multiword names and substances containing numbers. Spelling correction can introduce false matches. Initial-letter substitutions and many abbreviations are missed.
- The interaction layer retrieves supplied records. It cannot infer a missing interaction or assign clinical severity on its own.
- A meaningful evaluation would require independently annotated text, a versioned interaction reference and separate development and held-out examples. Measure mention extraction, canonical mapping and pair retrieval separately.

## Implementation history

The [initial commit](https://github.com/Shivansh-Sahni/D2D-Drug-Interaction-Checker/tree/55ebc69c524db3bc4cba67f92d06b2aa398a7b09) contains the original `final.py`, RxNorm vocabulary builders, XML extraction scripts and SciSpaCy/BioBERT experiments. The original main path used deterministic spelling and table lookup. Model helpers did not determine its reported matches.

This edition packages that path as a library and CLI with a new FastAPI demo and plain HTML, CSS and JavaScript. It adds exact abbreviation support, explicit tie handling, structured exports and a self-contained example. The browser and CLI share the same engine. No hosted model or external service processes the note.
