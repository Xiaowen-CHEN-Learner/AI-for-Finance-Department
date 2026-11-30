"""Run the worked example: Harbor's September 2027 close, both submissions.

    python run_close.py            run from the files in config/ and data/, write outputs/
    python run_close.py --build    first rebuild config/ and data/ from the generator
    python run_close.py --check    rerun into a temporary folder and compare with outputs/

Standard library only.
"""
from __future__ import annotations

import argparse
import filecmp
import json
import sys
import tempfile
from pathlib import Path

from harbor import example, pack
from harbor.close import close_twice, load_inputs
from harbor.outputs import write_run

HERE = Path(__file__).resolve().parent
AUTHOR = "an AI model (Claude)"


def run(root: Path, out: Path) -> dict:
    period = example.PERIOD
    config, data = root / "config", root / "data"
    results = {}
    previous = None
    for number in (1, 2):
        source = data / period / f"submission-{number}"
        result = close_twice(lambda: load_inputs(config, data, source))
        folder = out / period / f"submission-{number}"
        write_run(result, folder, f"HARBOR-{period}-S{number}", f"submission {number}", previous)
        results[number] = result
        previous = result
        print(f"submission {number}: {result.status}; {len(result.ledger)} rows accepted, "
              f"{len(result.ingest.rejected)} rejected, {len(result.exceptions)} items on the exception log")
    final = results[2]
    if final.status.startswith("Draft"):
        print("The second submission is still a draft: no analysis or pack was written.")
        return results
    folder = out / period / "submission-2"
    analysis = pack.analyse(final)
    pack.write_analysis(analysis, folder)
    text = (root / "commentary" / f"{period}.md").read_text(encoding="utf-8")
    report = pack.check_commentary(text, analysis, final.inputs.notes)
    (folder / "pack" / "commentary_check.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if report["findings"]:
        for item in report["findings"]:
            print(f"  commentary {item['rule']} line {item['line']}: {item['message']}")
        print("The commentary failed its checks: no board pack was written.")
        return results
    (folder / "pack" / "board_pack.md").write_text(pack.board_pack(final, analysis, text, AUTHOR),
                                                   encoding="utf-8")
    print(f"board pack written: {report['references_to_facts']} figures, all rendered from "
          f"{report['distinct_facts_used']} facts")
    return results


def same(a: Path, b: Path) -> list[str]:
    """Files that differ between two folders, at any depth."""
    out = []
    comparison = filecmp.dircmp(a, b)
    out += [str(a / n) for n in comparison.left_only + comparison.right_only]
    _match, mismatch, errors = filecmp.cmpfiles(a, b, comparison.common_files, shallow=False)
    out += [str(a / n) for n in mismatch + errors]
    for name in comparison.common_dirs:
        out += same(a / name, b / name)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="rebuild config/ and data/ first")
    parser.add_argument("--check", action="store_true", help="compare a fresh run with outputs/")
    args = parser.parse_args()
    if args.build:
        example.build(HERE)
        print("config/ and data/ rebuilt from the generator")
    if args.check:
        with tempfile.TemporaryDirectory() as scratch:
            fresh = Path(scratch)
            example.build(fresh)
            (fresh / "commentary").mkdir()
            (fresh / "commentary" / f"{example.PERIOD}.md").write_bytes(
                (HERE / "commentary" / f"{example.PERIOD}.md").read_bytes())
            run(fresh, fresh / "outputs")
            different = same(fresh / "outputs", HERE / "outputs") + same(fresh / "data", HERE / "data") \
                + same(fresh / "config", HERE / "config")
        if different:
            print("NOT REPRODUCED:\n  " + "\n  ".join(different))
            return 1
        print("config/, data/ and outputs/ are reproduced byte for byte")
        return 0
    run(HERE, HERE / "outputs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
