"""Validate compatibility reports and prepare narrowly scoped README updates."""
import argparse
import json
import os
import re
from pathlib import Path

START = "### Raspberry Pi model compatibility"
END = "Older 32-bit boards"
RESULTS = {"Ran successfully", "Ran with limitations", "Failed to run"}
CONFIRM = "- [x] I personally tested PIWOS on the hardware reported above."


def fields(body):
    matches = list(re.finditer(r"^### ([^\n]+)$", body, re.M))
    output = {}
    for i, match in enumerate(matches):
        name = match.group(1).strip()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        if name in output:
            raise ValueError("Duplicate form heading")
        output[name] = body[match.end():end].strip()
    return output


def capacities(value):
    parts = value.split(" / ")
    unit = re.search(r" (GB|MB|KB SRAM)$", parts[-1])
    if not unit:
        raise ValueError("Unrecognized table RAM format")
    return {p if " " in p else p + " " + unit.group(1) for p in parts}


def ram_size(value):
    match = re.fullmatch(r"(\d+) (GB|MB|KB SRAM)", value)
    if not match:
        raise ValueError("Invalid RAM capacity")
    return int(match[1]) * {"GB": 1024**2, "MB": 1024, "KB SRAM": 1}[match[2]]


def model_family(model):
    # Strip only a RAM suffix, never a model revision such as B+ or 4S.
    return re.sub(r" \(\d+ (?:GB|MB)\)$", "", model)


def higher_ram_estimates(section):
    """Recompute inferred estimates from recorded successful hardware tests."""
    rows = []
    evidence = {}
    for index, line in enumerate(section.splitlines(keepends=True)):
        if not line.startswith("| Raspberry Pi ") or line.startswith("| Raspberry Pi model |"):
            continue
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) != 4:
            continue
        model, ram, estimate, status = cells
        options = capacities(ram)
        family = model_family(model)
        tested = set()
        if status.startswith("✅"):
            if len(options) == 1:
                tested = options.copy()
            else:
                # Grouped rows record the reported RAM alongside each issue link.
                tested = set(re.findall(r"(\d+ (?:GB|MB|KB SRAM)) \[#\d+\]", status)) & options
        if tested:
            evidence.setdefault(family, set()).update(tested)
        rows.append((index, cells, options, family, tested))
    lines = section.splitlines(keepends=True)
    for index, cells, options, family, tested in rows:
        original = cells[2]
        # Strip generated suffixes (including legacy wording) before recomputing.
        # The capacity list in older grouped notes was optional in later versions.
        base = re.sub(
            r"; (?:Very likely compatible [-—–] same model tested with |"
            r"Higher-RAM options(?: \([^)]*\))? [-—–] very likely compatible; same model tested with ).*$",
            "", original,
        )
        source = evidence.get(family, set())
        if source and not base.startswith("❌"):
            lowest = min(source, key=ram_size)
            higher = sorted((cap for cap in options if ram_size(cap) > ram_size(lowest)
                             and cap not in tested and cap not in source), key=ram_size)
            if higher:
                if len(options) == 1:
                    base += "; Very likely compatible - same model tested with lower RAM capacity"
                else:
                    base += "; Higher-RAM options - very likely compatible; same model tested with lower RAM capacity"
        if base != original:
            cells[2] = base
            ending = "\n" if lines[index].endswith("\n") else ""
            lines[index] = "| " + " | ".join(cells) + " |" + ending
    return "".join(lines)


def evaluate(issue, readme, apply=False):
    if not issue.get("title", "").startswith("[Compatibility]:"):
        raise ValueError("Not a compatibility report")
    if issue.get("state", "").lower() != "open":
        raise ValueError("Report is not open")
    data = fields((issue.get("body") or "").replace("\r\n", "\n"))
    required = ("Raspberry Pi model", "RAM capacity", "Operating system",
                "PIWOS version or commit", "Test result", "Test details", "Confirmation")
    if any(not data.get(k) or data[k] == "_No response_" for k in required):
        raise ValueError("Missing required fields")
    if CONFIRM.lower() not in data["Confirmation"].lower().splitlines():
        raise ValueError("Missing personal testing confirmation")
    result = data["Test result"]
    if result not in RESULTS:
        raise ValueError("Unrecognized test result")
    model, ram = data["Raspberry Pi model"], data["RAM capacity"]
    if model == "Other / not listed" or ram == "Other / unknown":
        return "manual-review", readme
    start = readme.index(START)
    end = readme.index(END, start)
    section = readme[start:end]
    # Accept older reports that used a grouped model name before RAM rows were split.
    # Resolve only an exact existing row; never remap an explicitly selected RAM variant.
    if model_family(model) == model and f"| {model} ({ram}) |" in section:
        model = f"{model} ({ram})"
    matches = []
    for line in section.splitlines():
        if line.startswith("| "):
            cells = [x.strip() for x in line.split("|")[1:-1]]
            if len(cells) == 4 and cells[0] == model:
                matches.append((line, cells))
    if len(matches) != 1:
        raise ValueError("Model must match exactly one current table row")
    line, cells = matches[0]
    if ram not in capacities(cells[1]):
        raise ValueError("RAM capacity does not match the selected model")
    if result != "Ran successfully" or cells[2].startswith("❌"):
        return "manual-review", readme
    if not apply:
        return "eligible", readme
    number = issue.get("number")
    if type(number) is not int or number < 1:
        raise ValueError("Invalid issue number")
    status = cells[3]
    if status and not status.startswith("✅"):
        raise ValueError("Unexpected existing status")
    if " / " not in model and len(capacities(cells[1])) == 1:
        if status:
            return "already-tested", readme
        cells[3] = "✅"
    else:
        reference = f"[#{number}](../../issues/{number})"
        if reference in status:
            return "already-tested", readme
        evidence = f"{ram} {reference}"
        cells[3] = status + "; " + evidence if status else "✅ " + evidence
    if section.count(line) != 1:
        raise ValueError("Ambiguous table row")
    updated = "| " + " | ".join(cells) + " |"
    revised = higher_ram_estimates(section.replace(line, updated, 1))
    return "updated", readme[:start] + revised + readme[end:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("issue_json", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    issue = json.loads(args.issue_json.read_text(encoding="utf-8"))
    path = Path("README.md")
    original = path.read_text(encoding="utf-8")
    try:
        state, updated = evaluate(issue, original, args.apply)
    except ValueError as exc:
        print(f"Report needs correction: {exc}")
        state, updated = "invalid", original
    if args.apply and state == "updated":
        path.write_text(updated, encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print("state=" + state, file=out)


if __name__ == "__main__":
    main()
