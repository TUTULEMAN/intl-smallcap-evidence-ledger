#!/usr/bin/env python3
"""Compare two data/provenance.json snapshots and report every move.

Prints every changed derived value and every changed figure field. Any moved
derived value must be listed in data/derived_diff_allowlist.json with its exact
field, old value and new value; otherwise the comparison fails with [derived diff].
`build_provenance.py` runs this comparison before writing new provenance, so
refresh prints every change and fails closed on an unlisted derived move.

Run: python3 scripts/check_derived_diff.py --old old.json --new new.json
     python3 scripts/check_derived_diff.py --validate-allowlist
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / "data" / "derived_diff_allowlist.json"


def q(value, limit=180):
    s = str(value if value is not None else "").replace("\n", " ").replace('"', "'")
    return s if len(s) <= limit else s[: limit - 3] + "..."


def load_allowlist(path=None):
    path = Path(path) if path else ALLOWLIST
    errors = []
    entries = []
    if not path.is_file():
        return [f'allowlist file {path} is missing'], entries
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f'cannot parse allowlist {path}: {e}'], entries
    if not isinstance(doc, dict):
        return ["allowlist is not a JSON object"], entries
    raw = doc.get("allowed_derived_moves")
    if not isinstance(raw, list):
        return ["allowlist has no allowed_derived_moves array"], entries
    seen = set()
    for i, e in enumerate(raw):
        if not isinstance(e, dict):
            errors.append(f"allowed_derived_moves[{i}] is not an object")
            continue
        missing = [k for k in ("field", "from", "to", "commit", "reason") if k not in e]
        if missing:
            errors.append(f"allowed_derived_moves[{i}] missing {', '.join(missing)}")
            continue
        if not isinstance(e.get("field"), str) or not e["field"]:
            errors.append(f"allowed_derived_moves[{i}].field is not a nonempty string")
            continue
        if not isinstance(e.get("reason"), str) or not e["reason"].strip():
            errors.append(f"allowed_derived_moves[{i}].reason is empty")
            continue
        if not isinstance(e.get("commit"), str) or not e["commit"].strip():
            errors.append(f"allowed_derived_moves[{i}].commit is empty")
            continue
        key = (e["field"], None if e["from"] is None else str(e["from"]), None if e["to"] is None else str(e["to"]))
        if key in seen:
            errors.append(f"duplicate allowlisted move {e['field']} {key[1]} -> {key[2]}")
            continue
        seen.add(key)
        entries.append(e)
    return errors, entries


def _figure_field_changes(old_figs, new_figs):
    lines = []
    old_ids = set(old_figs)
    new_ids = set(new_figs)
    common = sorted(old_ids & new_ids)
    old_only = {fid: old_figs[fid] for fid in old_ids - new_ids if isinstance(old_figs[fid], dict)}
    new_only = {fid: new_figs[fid] for fid in new_ids - old_ids if isinstance(new_figs[fid], dict)}
    paired_old = set()
    paired_new = set()
    old_by_key = defaultdict(list)
    new_by_key = defaultdict(list)
    for fid, rec in old_only.items():
        old_by_key[(str(rec.get("file")), str(rec.get("field")))].append(rec)
    for fid, rec in new_only.items():
        new_by_key[(str(rec.get("file")), str(rec.get("field")))].append(rec)
    for key in sorted(set(old_by_key) | set(new_by_key)):
        olds = sorted(old_by_key.get(key, []), key=lambda r: str(r.get("id")))
        news = sorted(new_by_key.get(key, []), key=lambda r: str(r.get("id")))
        for i in range(max(len(olds), len(news))):
            o = olds[i] if i < len(olds) else None
            n = news[i] if i < len(news) else None
            if o is not None and n is not None:
                paired_old.add(o.get("id"))
                paired_new.add(n.get("id"))
                if str(o.get("value")) != str(n.get("value")):
                    lines.append(
                        f'figure field changed: {key[0]} :: {key[1]}: {q(o.get("value"))} -> {q(n.get("value"))} '
                        f'(id {o.get("id")} -> {n.get("id")})'
                    )
            elif o is not None:
                lines.append(
                    f'figure removed: id={o.get("id")} file={key[0]} field={key[1]} value={q(o.get("value"))}'
                )
            else:
                lines.append(
                    f'figure added: id={n.get("id")} file={key[0]} field={key[1]} value={q(n.get("value"))}'
                )
    for fid in sorted(old_only):
        if old_only[fid].get("id") not in paired_old and old_only[fid].get("id") not in old_only:
            pass
    for fid, rec in sorted(old_only.items()):
        if fid not in paired_old and not any(r.get("id") == fid for r in old_by_key.get((str(rec.get("file")), str(rec.get("field"))), [])):
            pass
    # Records that could not be paired with a same-file/field record on the other side.
    for fid, rec in sorted(old_only.items()):
        if fid in [r.get("id") for r in old_by_key.get((str(rec.get("file")), str(rec.get("field"))), [])]:
            continue
        lines.append(f'figure removed: id={fid} file={rec.get("file")} field={rec.get("field")} value={q(rec.get("value"))}')
    for fid, rec in sorted(new_only.items()):
        if fid in [r.get("id") for r in new_by_key.get((str(rec.get("file")), str(rec.get("field"))), [])]:
            continue
        lines.append(f'figure added: id={fid} file={rec.get("file")} field={rec.get("field")} value={q(rec.get("value"))}')
    for fid in common:
        o = old_figs[fid] if isinstance(old_figs[fid], dict) else {}
        n = new_figs[fid] if isinstance(new_figs[fid], dict) else {}
        for prop in ("value", "file", "field", "sha256", "fetched"):
            if o.get(prop) != n.get(prop):
                lines.append(
                    f'figure record changed: id={fid} file={n.get("file") or o.get("file")} field={n.get("field") or o.get("field")} '
                    f'property={prop}: {q(o.get(prop))} -> {q(n.get(prop))}'
                )
        for prop in sorted((set(o) | set(n)) - {"value", "file", "field", "sha256", "fetched", "id"}):
            if o.get(prop) != n.get(prop):
                lines.append(
                    f'figure record changed: id={fid} property={prop}: {q(o.get(prop))} -> {q(n.get(prop))}'
                )
    return lines


def compare_documents(old_doc, new_doc, allowlist_path=None):
    """Return (printed_lines, failures) comparing two provenance objects."""
    lines = []
    failures = []
    allow_errors, entries = load_allowlist(allowlist_path)
    for err in allow_errors:
        failures.append(f'check_derived_diff.py: FAIL [derived diff] allowlist invalid: {q(err)}')
    allowed = {(e["field"], None if e["from"] is None else str(e["from"]), None if e["to"] is None else str(e["to"])) for e in entries}
    od = old_doc.get("derived") if isinstance(old_doc, dict) else {}
    nd = new_doc.get("derived") if isinstance(new_doc, dict) else {}
    od = od if isinstance(od, dict) else {}
    nd = nd if isinstance(nd, dict) else {}
    derived_moved = 0
    for key in sorted(set(od) | set(nd)):
        o = od.get(key)
        n = nd.get(key)
        ov = o.get("value") if isinstance(o, dict) else None
        nv = n.get("value") if isinstance(n, dict) else None
        if str(ov) == str(nv):
            continue
        derived_moved += 1
        from_s = None if o is None else str(ov)
        to_s = None if n is None else str(nv)
        if (key, from_s, to_s) in allowed:
            lines.append(f"derived changed (allowlisted): {key}: {from_s} -> {to_s}")
        else:
            lines.append(f"derived changed (UNLISTED): {key}: {from_s} -> {to_s}")
            failures.append(
                f'check_derived_diff.py: FAIL [derived diff] derived value moved unlisted field="{q(key)}" '
                f'expected="entry in data/derived_diff_allowlist.json for {q(from_s)} -> {q(to_s)}" '
                f'actual="{q(from_s)} -> {q(to_s)}"'
            )
    of = old_doc.get("figures") if isinstance(old_doc, dict) else {}
    nf = new_doc.get("figures") if isinstance(new_doc, dict) else {}
    of = of if isinstance(of, dict) else {}
    nf = nf if isinstance(nf, dict) else {}
    fig_lines = _figure_field_changes(of, nf)
    lines.extend(fig_lines)
    counts = f"{derived_moved} changed derived value(s), {len(fig_lines)} changed figure field(s)"
    if failures:
        failures.append(f"check_derived_diff.py: FAIL [derived diff] ({counts})")
    else:
        lines.append(f"check_derived_diff.py: PASS ({counts}; allowlist {len(entries)} reviewed move(s))")
    return lines, failures


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old")
    ap.add_argument("--new")
    ap.add_argument("--allowlist", default=str(ALLOWLIST))
    ap.add_argument("--validate-allowlist", action="store_true")
    args = ap.parse_args()
    if args.validate_allowlist:
        errors, entries = load_allowlist(args.allowlist)
        if errors:
            for e in errors:
                print(f'check_derived_diff.py: FAIL [derived diff] allowlist invalid: {q(e)}')
            print(f"check_derived_diff.py: FAIL [derived diff] (allowlist has {len(errors)} problem(s))")
            return 1
        print(f"check_derived_diff.py: PASS (allowlist valid: {len(entries)} reviewed derived move(s))")
        return 0
    if not args.old or not args.new:
        print("check_derived_diff.py: FAIL (use --old FILE --new FILE or --validate-allowlist)")
        return 2
    try:
        old_doc = json.loads(Path(args.old).read_text(encoding="utf-8"))
        new_doc = json.loads(Path(args.new).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"check_derived_diff.py: FAIL (cannot read provenance snapshots: {e})")
        return 2
    lines, failures = compare_documents(old_doc, new_doc, args.allowlist)
    for line in lines:
        print(line)
    for line in failures:
        print(line)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
