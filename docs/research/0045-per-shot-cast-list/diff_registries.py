"""Research 0045 (review 2026-12-09 F7): diff two characters.json registries film-wide.

    python docs/research/0045-per-shot-cast-list/diff_registries.py A.json B.json [--a-name mac --b-name budgie]

Reports: characters only in one file; per shared character every differing field (shots as
added/removed lists, descriptions as both texts, flags such as keep_name by value); and a
per-shot summary of how many shots' cast sets differ (what decode's shot map would see).
Read-only. Exit code 0 always.
"""
import argparse
import json
from collections import defaultdict


def load(path: str) -> dict[str, dict]:
    with open(path) as f:
        return {c["name"]: c for c in json.load(f)["characters"]}


def shot_map(chars: dict[str, dict]) -> dict[int, set[str]]:
    m: dict[int, set[str]] = defaultdict(set)
    for name, c in chars.items():
        for s in c.get("shots", []):
            m[int(s)].add(name)
    return m


def fmt_ranges(nums: list[int]) -> str:
    if not nums:
        return "-"
    out, start, prev = [], nums[0], nums[0]
    for n in nums[1:] + [None]:
        if n is not None and n == prev + 1:
            prev = n
            continue
        out.append(str(start) if start == prev else f"{start}-{prev}")
        if n is not None:
            start = prev = n
    return ", ".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--a-name", default="A")
    ap.add_argument("--b-name", default="B")
    args = ap.parse_args()
    A, B = load(args.a), load(args.b)
    an, bn = args.a_name, args.b_name

    print(f"# characters: {an} {len(A)}, {bn} {len(B)}")
    only_a, only_b = sorted(set(A) - set(B)), sorted(set(B) - set(A))
    print(f"only in {an}: {only_a or '-'}")
    print(f"only in {bn}: {only_b or '-'}")
    for name in only_a + only_b:
        src = A.get(name) or B[name]
        print(f"  {name}: {len(src.get('shots', []))} shots, fields {sorted(src)}")

    print("\n# per character (shared)")
    for name in sorted(set(A) & set(B)):
        a, b = A[name], B[name]
        diffs = []
        for field in sorted(set(a) | set(b)):
            va, vb = a.get(field, "<absent>"), b.get(field, "<absent>")
            if va == vb:
                continue
            if field == "shots":
                sa, sb = set(va), set(vb)
                diffs.append(f"  shots: {an} {len(sa)}, {bn} {len(sb)}; "
                             f"only {an} ({len(sa - sb)}): {fmt_ranges(sorted(sa - sb))}; "
                             f"only {bn} ({len(sb - sa)}): {fmt_ranges(sorted(sb - sa))}")
            elif isinstance(va, str) and isinstance(vb, str) and len(va) + len(vb) > 120:
                diffs.append(f"  {field}:\n    {an}: {va}\n    {bn}: {vb}")
            else:
                diffs.append(f"  {field}: {an} {va!r} | {bn} {vb!r}")
        print(f"{name}: {'same' if not diffs else ''}")
        for d in diffs:
            print(d)

    ma, mb = shot_map(A), shot_map(B)
    shots = sorted(set(ma) | set(mb))
    differ = [s for s in shots if ma.get(s, set()) != mb.get(s, set())]
    print(f"\n# shot map: {len(shots)} shots named in either; cast differs on {len(differ)}")
    print(f"shots that differ: {fmt_ranges(differ)}")
    for s in differ:
        print(f"  {s}: only {an} {sorted(ma.get(s, set()) - mb.get(s, set())) or '-'}; "
              f"only {bn} {sorted(mb.get(s, set()) - ma.get(s, set())) or '-'}")


if __name__ == "__main__":
    main()
