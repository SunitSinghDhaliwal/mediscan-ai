import argparse
import json
import sys

from . import apply_schema, extract, load_schema, to_flat, to_generic


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m emr_parser", description="OCR'd medical form -> JSON")
    p.add_argument("input", help="OCR output file (HTML / Markdown / text), or - for stdin")
    p.add_argument("-s", "--schema", help="JSON rule file mapping fields to fixed output keys")
    p.add_argument("--unmapped", action="store_true", help="with --schema: add fields no rule claimed")
    p.add_argument("--generic", action="store_true", help="full detail: sections, options, follow-up links")
    args = p.parse_args(argv)

    text = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
    form = extract(text)
    if args.schema:
        out = apply_schema(form, load_schema(args.schema), args.unmapped)
    else:
        out = to_generic(form) if args.generic else to_flat(form)
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
