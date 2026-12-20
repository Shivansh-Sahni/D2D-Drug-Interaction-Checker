"""Stream a trusted local DrugBank XML export into a new directory."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


def prepare(xml: Path, output: Path):
    if output.exists():
        raise ValueError(f"{output} already exists. Choose a new output directory.")
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp) / "tables"
        folder.mkdir()
        with (
            (folder / "all_drugs.csv").open("w", encoding="utf-8", newline="") as vocab,
            (folder / "interaction_data.csv").open("w", encoding="utf-8", newline="") as pairs,
        ):
            names, interactions = csv.writer(vocab), csv.writer(pairs)
            names.writerow(["checked_name", "source_type", "final_name"])
            interactions.writerow(
                [
                    "Drug ID",
                    "Drug Name",
                    "Interacting Drug ID",
                    "Interacting Drug Name",
                    "Interaction Description",
                ]
            )
            total = count = depth = 0
            for event, element in ET.iterparse(xml, events=("start", "end")):
                if event == "start":
                    depth += 1
                    if depth == 1:
                        root = element
                    continue
                depth -= 1
                if depth != 1:
                    continue
                if element.tag.split("}")[-1] == "drug":
                    name = (element.findtext("{*}name") or "").strip()
                    if not name:
                        raise ValueError("Drug record missing a name")
                    identifier = element.findtext(
                        "{*}drugbank-id[@primary='true']"
                    ) or element.findtext("{*}drugbank-id")
                    total += 1
                    names.writerow([name, "unique", name])
                    for synonym in element.findall("{*}synonyms/{*}synonym"):
                        text = (synonym.text or "").strip()
                        if text and synonym.get("language", "english").lower() == "english":
                            names.writerow([text, "synonym", name])
                    for item in element.findall("{*}drug-interactions/{*}drug-interaction"):
                        other = (item.findtext("{*}name") or "").strip()
                        if not other:
                            raise ValueError("Interaction record missing a name")
                        interactions.writerow(
                            [
                                identifier,
                                name,
                                item.findtext("{*}drugbank-id"),
                                other,
                                item.findtext("{*}description"),
                            ]
                        )
                        count += 1
                root.remove(element)
            if not total:
                raise ValueError("No drug records found in XML")
        folder.rename(output)
    return total, count
