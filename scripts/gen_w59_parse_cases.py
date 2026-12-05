#!/usr/bin/env python3
"""Generate tests/w59_parse_cases.mojo from the committed pflag goldens.

Task W5.9 (issue #60, 10-pflag §4.6-§4.12): the parser goldens under
tests/goldens/pflag/ are ported as data instead of by hand — 380+ cases
would be impossible to transcribe reliably. The generator reads every
parse/** case whose flag kinds all exist in the W5.8 FlagValue union
(bool, count, string, int..uint64), resolves its requirement IDs from
MANIFEST.tsv, and emits one `test_FLG_<id>_...` function per requirement
ID into tests/test_w59_pflag_parser.mojo's data module. The Mojo test
runner has no golden-file reader (tests/tone_golden_data.mojo set this
precedent).

Deviation rows (FLG-112, FLG-113) are skipped here: their golden files
record upstream's behaviour, and the port asserts the *fixed* behaviour
(README D6), hand-written in tests/test_w59_pflag_parser.mojo.

Regenerate: python3 scripts/gen_w59_parse_cases.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "goldens" / "pflag"

# W5.9 parser golden directories; the short/kinds rows whose kinds land
# with W5.10 (boolfunc, tristate, float, duration, slices, ip, custom,
# func, flagvar) are filtered per case, not per directory.
CASE_DIRS = [
    "parse/kinds/bool",
    "parse/kinds/count",
    "parse/kinds/string",
    "parse/kinds/int",
    "parse/kinds/int8",
    "parse/kinds/int16",
    "parse/kinds/int32",
    "parse/kinds/int64",
    "parse/kinds/uint",
    "parse/kinds/uint8",
    "parse/kinds/uint16",
    "parse/kinds/uint32",
    "parse/kinds/uint64",
    "parse/short/bool",
    "parse/short/count",
    "parse/short/int_noopt",
    "parse/short/int_required",
    "parse/short/string_noopt",
    "parse/short/string_required",
    "parse/short/misc",
    "parse/misc",
    "parse/unknown",
    "parse/upstream",
]

AVAILABLE_KINDS = {
    "bool",
    "count",
    "string",
    "int",
    "int8",
    "int16",
    "int32",
    "int64",
    "uint",
    "uint8",
    "uint16",
    "uint32",
    "uint64",
    "float32",
    "float64",
    "duration",
    "ip",
    "ipMask",
    "stringSlice",
    "tristate",
    "custom_bool",
}

# Hand-written D6 tests; do not also emit their upstream rows.
DEVIATION_SKIP = {
    "deviations/gotest_shorthand_ignored.json",
    "deviations/utf8_unknown_shorthand.json",
    "deviations/utf8_value_required.json",
}

ZERO_DEFAULT = {
    "bool": "false",
    "count": "0",
    "string": "",
    "int": "0",
    "int8": "0",
    "int16": "0",
    "int32": "0",
    "int64": "0",
    "uint": "0",
    "uint8": "0",
    "uint16": "0",
    "uint32": "0",
    "uint64": "0",
    "float32": "",
    "float64": "",
    "duration": "",
    "ip": "",
    "ipMask": "",
    "stringSlice": "",
    "tristate": "false",
    "custom_bool": "false",
}


def moj_str(s: str) -> str:
    out = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ord(ch) < 0x20:
            out.append("\\x%02x" % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def load_manifest() -> dict[str, list[str]]:
    ids: dict[str, list[str]] = {}
    with open(GOLDEN / "MANIFEST.tsv") as f:
        next(f)  # header
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                ids[parts[0]] = [p for p in parts[1].split(",") if p]
    return ids


def main() -> int:
    manifest = load_manifest()
    cases: list[dict] = []
    skipped: list[tuple[str, str]] = []
    for d in CASE_DIRS:
        base = GOLDEN / d
        for path in sorted(base.rglob("*.json")):
            rel = str(path.relative_to(GOLDEN))
            data = json.loads(path.read_text())
            inp = data["input"]
            row = manifest.get(rel, [])
            if "DEVIATION" in row:
                # D6 rows record upstream's behaviour; the port asserts
                # the fixed expectation in hand-written tests instead.
                skipped.append((rel, "DEVIATION (hand-written fixed test)"))
                continue
            kinds = {fl["kind"] for fl in inp["flags"]}
            missing = kinds - AVAILABLE_KINDS
            if missing:
                skipped.append((rel, ",".join(sorted(missing))))
                continue
            res = data["result"]
            err = res["error"]
            set_spec = inp["set"]
            cases.append(
                {
                    "source": rel,
                    "name": inp["name"],
                    "ids": [i for i in row if i != "DEVIATION"],
                    "set": set_spec,
                    "flags": inp["flags"],
                    "set_calls": inp.get("set_calls", []),
                    "pre_parses": inp.get("pre_parses", []),
                    "args": inp["args"],
                    "mode": inp.get("mode", ""),
                    "error": err,
                    "result": res,
                }
            )

    by_req: dict[str, list[dict]] = {}
    for c in cases:
        for rid in c["ids"]:
            by_req.setdefault(rid, []).append(c)
    # Requirement IDs with no runnable golden (deferred kinds): noted in
    # the decision record, asserted by hand-written tests where possible.
    all_reqs = [
        f"FLG-{n:03d}"
        for n in list(range(80, 87))
        + list(range(90, 98))
        + list(range(100, 114))
        + list(range(120, 129))
        + list(range(130, 138))
        + list(range(140, 148))
        + list(range(150, 153))
    ]
    uncovered = [r for r in all_reqs if r not in by_req]

    lines: list[str] = []
    w = lines.append
    w('"""GENERATED FILE — do not edit by hand.')
    w("")
    w("W5.9 parser golden cases, embedded as Mojo source because the Mojo")
    w("test runner has no golden-file reader (tests/tone_golden_data.mojo")
    w("set this precedent). Regenerate with")
    w("`python3 scripts/gen_w59_parse_cases.py`.")
    w("")
    w("Sources: tests/goldens/pflag/{parse/short/{bool,count,int_noopt,")
    w("int_required,string_noopt,string_required}/misc, parse/misc,")
    w("parse/unknown/*, parse/upstream} — every case whose flag kinds all")
    w("exist in the W5.8 FlagValue union. Cases needing W5.10 kinds are")
    w("skipped and listed in docs/decisions/w5-9-pflag-parser.md; the")
    w("FLG-112/FLG-113 deviation rows are asserted by hand in")
    w("tests/test_w59_pflag_parser.mojo instead (README D6).")
    w('"""')
    w("")
    w("from std.collections import List")
    w("")
    w("")
    w("@fieldwise_init")
    w("struct CaseFlag(Copyable, Movable):")
    w("    var kind: String")
    w("    var name: String")
    w("    var short: String")
    w("    var default: String")
    w("    var usage: String")
    w("    var no_opt: String")
    w("    var has_no_opt: Bool")
    w("    var hidden: Bool")
    w("    var deprecated: String")
    w("    var shorthand_deprecated: String")
    w("")
    w("")
    w("@fieldwise_init")
    w("struct SetSpec(Copyable, Movable):")
    w("    var name: String")
    w("    var sort_flags: Bool")
    w("    var interspersed: Bool")
    w('    var unknown_flags: String  # "error" | "ignore" | "ignore_bool" | "pass"')
    w('    var normalizer: String  # "identity" | "word_sep_dot" | "alias_old_valid" | "alias_dir_src"')
    w("    var normalizer_after: Int")
    w("")
    w("")
    w("@fieldwise_init")
    w("struct FlagExpect(Copyable, Movable):")
    w("    var name: String")
    w("    var value: String")
    w("    var def_value: String")
    w("    var no_opt_def_val: String")
    w("    var changed: Bool")
    w("")
    w("")
    w("@fieldwise_init")
    w("struct ErrorExpect(Copyable, Movable):")
    w("    var kind: String")
    w("    var message: String")
    w("    var is_usage_error: Bool")
    w("    var specified_name: String")
    w("    var has_specified_name: Bool")
    w("    var specified_shorthands: String")
    w("    var has_specified_shorthands: Bool")
    w("    var flag: String  # FLG-144: flag accessor (the flag's name)")
    w("    var has_flag: Bool")
    w("    var value: String")
    w("    var has_value: Bool")
    w("    var cause: String")
    w("    var has_cause: Bool")
    w("    var specified_flag: String  # dashes included")
    w("    var has_specified_flag: Bool")
    w("")
    w("")
    w("@fieldwise_init")
    w("struct ParseCase(Copyable, Movable):")
    w("    var source: String")
    w("    var name: String")
    w("    var set: SetSpec")
    w("    var flags: List[CaseFlag]")
    w("    var set_calls: List[Tuple[String, String]]")
    w("    var pre_parses: List[List[String]]")
    w("    var args: List[String]")
    w('    var mode: String  # "" = parse, "parse_all"')
    w("    var error: ErrorExpect")
    w("    var has_error: Bool")
    w("    var output: String")
    w("    var args_out: List[String]")
    w("    var args_len_at_dash: Int")
    w("    var n_flag: Int")
    w("    var flags_out: List[FlagExpect]")
    w("    var callbacks: List[Tuple[String, String]]")
    w("")
    w("")

    def set_line(c: dict) -> str:
        s = c["set"]
        return (
            f'SetSpec({moj_str(s["name"])}, {"True" if s["sort_flags"] else "False"}, '
            f'{"True" if s["interspersed"] else "False"}, {moj_str(s["unknown_flags"])}, '
            f'{moj_str(s["normalizer"])}, {int(s.get("normalizer_after", 0))})'
        )

    def flag_line(fl: dict) -> str:
        default = fl.get("default", ZERO_DEFAULT[fl["kind"]])
        has_noopt = "no_opt_def_val" in fl
        noopt = fl["no_opt_def_val"] if has_noopt else ""
        return (
            f'CaseFlag({moj_str(fl["kind"])}, {moj_str(fl["name"])}, '
            f'{moj_str(fl.get("short", ""))}, {moj_str(default)}, '
            f'{moj_str(fl.get("usage", ""))}, {moj_str(noopt)}, '
            f'{"True" if has_noopt else "False"}, '
            f'{"True" if fl.get("hidden", False) else "False"}, '
            f'{moj_str(fl.get("deprecated", ""))}, '
            f'{moj_str(fl.get("shorthand_deprecated", ""))})'
        )

    def err_line(err: dict | None) -> str:
        if err is None:
            return (
                'ErrorExpect("", "", False, "", False, "", False, '
                '"", False, "", False, "", False, "", False)'
            )
        return (
            f'ErrorExpect({moj_str(err["kind"])}, {moj_str(err["message"])}, '
            f'{"True" if err["is_usage_error"] else "False"}, '
            f'{moj_str(err.get("specified_name", ""))}, '
            f'{"True" if "specified_name" in err else "False"}, '
            f'{moj_str(err.get("specified_shorthands", ""))}, '
            f'{"True" if "specified_shorthands" in err else "False"}, '
            f'{moj_str(err.get("flag", ""))}, '
            f'{"True" if "flag" in err else "False"}, '
            f'{moj_str(err.get("value", ""))}, '
            f'{"True" if "value" in err else "False"}, '
            f'{moj_str(err.get("cause", ""))}, '
            f'{"True" if "cause" in err else "False"}, '
            f'{moj_str(err.get("specified_flag", ""))}, '
            f'{"True" if "specified_flag" in err else "False"})'
        )

    def list_str(items: list[str]) -> str:
        return "[" + ", ".join(moj_str(x) for x in items) + "]"

    w("def w59_parse_cases() -> List[ParseCase]:")
    w("    var out = List[ParseCase]()")
    for c in cases:
        flags = ", ".join(flag_line(fl) for fl in c["flags"])
        set_calls = ", ".join(
            f'({moj_str(n)}, {moj_str(v)})' for n, v in c["set_calls"]
        )
        pre = ", ".join(list_str(p) for p in c["pre_parses"])
        res = c["result"]
        flags_out = ", ".join(
            f'FlagExpect({moj_str(f["name"])}, {moj_str(f["value"])}, '
            f'{moj_str(f["def_value"])}, {moj_str(f["no_opt_def_val"])}, '
            f'{"True" if f["changed"] else "False"})'
            for f in res["flags"]
        )
        cbs = ", ".join(
            f'({moj_str(n)}, {moj_str(v)})' for n, v in res["callbacks"]
        )
        w("    out.append(")
        w(f"        ParseCase(")
        w(f'            {moj_str(c["source"])},')
        w(f'            {moj_str(c["name"])},')
        w(f"            {set_line(c)},")
        w(f"            [{flags}],")
        w(f"            [{set_calls}],")
        w(f"            [{pre}],")
        w(f"            {list_str(c['args'])},")
        w(f'            {moj_str(c["mode"])},')
        w(f"            {err_line(c['error'])},")
        w(f'            {"True" if c["error"] else "False"},')
        w(f'            {moj_str(res["output"])},')
        w(f"            {list_str(res['args'])},")
        w(f'            {int(res["args_len_at_dash"])},')
        w(f'            {int(res["n_flag"])},')
        w(f"            [{flags_out}],")
        w(f"            [{cbs}],")
        w("        )")
        w("    )")
    w("    return out^")
    w("")
    w("")
    w("def w59_cases_for(req: String) -> List[ParseCase]:")
    w("    \"\"\"Cases whose MANIFEST row names `req` (resolved at generation")
    w("    time from the exact source paths; no file IO here).\"\"\"")
    w("    var all = w59_parse_cases()")
    w("    var out = List[ParseCase]()")
    w("    # (req, exact case source paths), generated:")
    for rid in sorted(by_req):
        w(f"    if req == {moj_str(rid)}:")
        w("        for c in all:")
        srcs = [c["source"] for c in by_req[rid]]
        conds = [f"c.source == {moj_str(s)}" for s in srcs]
        w("            if (")
        for j, cond in enumerate(conds):
            tail = " or" if j < len(conds) - 1 else ""
            w(f"                {cond}{tail}")
        w("            ):")
        w("                out.append(c.copy())")
    w("    return out^")

    out_path = ROOT / "tests" / "w59_parse_cases.mojo"
    out_path.write_text("\n".join(lines) + "\n")

    print(f"generated {out_path} with {len(cases)} cases")
    print(f"requirement IDs covered by generated cases: {len(by_req)}")
    if uncovered:
        print("IDs with no runnable golden (hand-written or deferred):")
        print("  " + " ".join(uncovered))
    if skipped:
        print("cases skipped (W5.10 kinds):")
        for rel, kinds in skipped:
            print(f"  {rel}: {kinds}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
