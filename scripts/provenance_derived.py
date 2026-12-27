#!/usr/bin/env python3
"""Declared derived values for Smallcap Codex provenance.

Counts and rank scores are not scalar fields in the six source data files; freshness ages and counts are stored scalar fields in data/freshness.json.
They are declared here as explicit derived values, written into
data/provenance.json under "derived", and recomputed from the committed data
when provenance is checked. Each declaration has a plain-word formula for the
click note and a small machine-readable spec for the check.
"""
import ast
import inspect
import re
import textwrap
from datetime import date

EVID = "data/evidence.json"
COMP = "data/companies.json"
ASSETS = "data/assets.geo.json"
CHECKS = "data/physical_checks.json"
SITE = "data/site.json"
IPO = "data/ipo_pipeline.json"

DECISIONS = ["Enter", "Hold", "Add", "Trim", "Exit"]
EFFECTS = ["confirms", "breaks", "watch"]

RANK_WEIGHTS = {"recency": 0.45, "materiality": 0.35, "confidence": 0.10, "thesis_effect": 0.10}
RANK_FORMULA = (
    f"rank score = {RANK_WEIGHTS['recency']:.2f} x recency + {RANK_WEIGHTS['materiality']:.2f} x materiality + "
    f"{RANK_WEIGHTS['confidence']:.2f} x confidence + {RANK_WEIGHTS['thesis_effect']:.2f} x thesis_effect; "
    "recency = max(0, 1 - days/365) where days = site as_of minus row date; "
    "materiality high = 1, medium = 0.6, low = 0.25; "
    "confidence High = 1, Medium = 0.6, Low = 0.3; "
    "thesis_effect breaks = 0.3, watch = 0.15, confirms = 0.1, neutral = 0; rounded to 2 decimals"
)


def resolve_path(doc, path):
    """Resolve a simple JSON path such as rows, companies, assets.key.status."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    cur = doc
    for seg in path.split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        else:
            raise ValueError(f"path {path!r} is not present in the data file")
    return cur


def slug(value):
    s = str(value or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def id_code(ids):
    vals = sorted(str(x).lower() for x in (ids or []))
    return "-".join(vals) if vals else "none"


def filter_field_path(decision, country, text, visible_ids):
    """Field path for a ledger filter state. Text state code is its visible row ids."""
    decision = decision or "All"
    country = country or "All"
    has_text = bool(str(text or "").strip())
    if decision == "All" and country == "All" and not has_text:
        return "rows.visible.length"
    if decision != "All" and country == "All" and not has_text:
        return f"rows.decisions.{decision}.length"
    parts = ["rows", "filters"]
    if decision != "All":
        parts += ["decision", decision]
    if country != "All":
        parts += ["country", slug(country)]
    if has_text:
        parts += ["text", id_code(visible_ids)]
    parts.append("length")
    return ".".join(parts)


def filter_state_formula(decision, country, text_ids):
    parts = []
    if decision not in (None, "All"):
        parts.append(f'decision is "{decision}"')
    if country not in (None, "All"):
        parts.append(f'country is "{country}"')
    if text_ids is not None:
        if text_ids:
            parts.append("text filter matched row ids " + " ".join(text_ids))
        else:
            parts.append("text filter matched no rows")
    if not parts:
        return "count of evidence rows"
    return "count of evidence rows where " + " and ".join(parts)


def _company_maps(docs):
    companies = docs[COMP]["companies"]
    return {c["id"]: c for c in companies}, {c["id"]: c.get("country") for c in companies}


def ledger_rows(docs, decision="All", country="All", text=""):
    """Rows selected by the app's ledger filters (decision, country, text)."""
    rows = docs[EVID]["rows"]
    by_id, _country_of = _company_maps(docs)
    q = str(text or "").strip().lower()
    out = []
    for r in rows:
        if decision not in (None, "All") and decision not in (r.get("decisions") or []):
            continue
        c = by_id.get(r.get("company_id"), {})
        if country not in (None, "All") and c.get("country") != country:
            continue
        if q:
            hay = " ".join([
                str(c.get("name") or ""), str(c.get("ticker") or ""), str(c.get("sector") or ""),
                str(r.get("event_type") or ""), str(r.get("category") or ""),
                str(r.get("summary_en") or ""), str(r.get("magnitude_text") or ""),
            ]).lower()
            if q not in hay:
                continue
        out.append(r)
    return out


def _text_match_masks(texts):
    """Return all row bitmasks that a nonempty text query can match (plus 0).

    A suffix automaton over the 35 searchable strings has O(total chars) states.
    Every substring maps to a state whose row bitset is the set of rows that
    contain that substring. This closes the text filter over every possible query.
    """
    nexts = []
    link = []
    length = []
    bits = []

    def new_state(l=0, lk=-1):
        nexts.append({})
        link.append(lk)
        length.append(l)
        bits.append(0)
        return len(nexts) - 1

    root = new_state()
    last = root
    seps = [chr(0xE000 + i) for i in range(len(texts))]
    for ri, s in enumerate(texts):
        sep = seps[ri]
        for ch in s + sep:
            cur = new_state(length[last] + 1, 0)
            if ch != sep:
                bits[cur] |= 1 << ri
            p = last
            while p != -1 and ch not in nexts[p]:
                nexts[p][ch] = cur
                p = link[p]
            if p == -1:
                link[cur] = root
            else:
                q = nexts[p][ch]
                if length[p] + 1 == length[q]:
                    link[cur] = q
                else:
                    clone = new_state(length[p] + 1, link[q])
                    nexts[clone] = dict(nexts[q])
                    while p != -1 and nexts[p].get(ch) == q:
                        nexts[p][ch] = clone
                        p = link[p]
                    link[q] = link[cur] = clone
            last = cur
    for v in sorted(range(len(nexts)), key=lambda i: length[i], reverse=True):
        if link[v] >= 0:
            bits[link[v]] |= bits[v]
    return set(bits) | {0}


def _get_field(item, name):
    cur = item
    for part in name.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise ValueError(f"field {name!r} is not present on an item")
    return cur


def _items(doc, path):
    node = resolve_path(doc, path)
    if isinstance(node, list):
        return node
    if isinstance(node, dict):
        return list(node.values())
    raise ValueError(f"path {path!r} is not a list or object")


def _cond_match(item, cond, doc):
    value = _get_field(item, cond["field"])
    op = cond["op"]
    if op == "eq":
        return value == cond["value"]
    if op == "contains":
        return isinstance(value, list) and cond["value"] in value
    if op == "gt_ref":
        ref = resolve_path(doc, cond["ref"])
        return str(value) > str(ref)
    raise ValueError(f"unsupported derived condition {op!r}")


def compute(spec, docs):
    """Compute one derived value from the committed data files."""
    if not isinstance(spec, dict):
        raise ValueError("derived spec is not an object")
    kind = spec.get("kind")
    file = spec.get("file")
    if file not in docs:
        raise ValueError(f"derived spec names unknown file {file!r}")
    doc = docs[file]
    if kind == "length":
        node = resolve_path(doc, spec["path"])
        if not isinstance(node, (list, dict)):
            raise ValueError(f"length needs a list or object at {spec['path']!r}")
        return len(node)
    if kind == "count":
        items = _items(doc, spec["path"])
        where = spec.get("where") or []
        items = [it for it in items if all(_cond_match(it, c, doc) for c in where)]
        via = spec.get("distinct_via")
        if via:
            other = docs[via["file"]]
            rows = resolve_path(other, via["path"])
            if not isinstance(rows, list):
                raise ValueError("distinct_via path is not a list")
            mapping = {r[via["key_field"]]: r[via["value_field"]] for r in rows}
            values = [mapping.get(_get_field(it, via["item_field"])) for it in items]
            return len({v for v in values if v is not None})
        distinct = spec.get("distinct")
        if distinct:
            return len({_get_field(it, distinct) for it in items})
        return len(items)
    if kind == "filter_state":
        decision = spec.get("decision") or "All"
        country = spec.get("country") or "All"
        selected = ledger_rows(docs, decision, country, "")
        text_ids = spec.get("text_ids")
        if text_ids is not None:
            allowed = set(text_ids)
            selected = [r for r in selected if r.get("id") in allowed]
        return len(selected)
    if kind == "rank_score":
        rows = resolve_path(doc, spec["path"])
        idx = spec.get("index")
        if not isinstance(idx, int) or isinstance(idx, bool) or idx < 0 or idx >= len(rows):
            raise ValueError(f"rank_score index {idx!r} is out of range")
        row = rows[idx]
        as_of_spec = spec["as_of"]
        as_of = docs[as_of_spec["file"]][as_of_spec["field"]]
        days = (date.fromisoformat(str(as_of)[:10]) - date.fromisoformat(str(row["date"])[:10])).days
        days = max(0, days)
        recency = max(0.0, 1.0 - days / 365.0)
        mat = {"high": 1.0, "medium": 0.6, "low": 0.25}.get(row.get("materiality"), 0.25)
        conf = {"High": 1.0, "Medium": 0.6, "Low": 0.3}.get(row.get("confidence"), 0.3)
        eff = {"breaks": 0.3, "watch": 0.15, "confirms": 0.1, "neutral": 0.0}.get(row.get("thesis_effect"), 0.0)
        return (
            RANK_WEIGHTS["recency"] * recency
            + RANK_WEIGHTS["materiality"] * mat
            + RANK_WEIGHTS["confidence"] * conf
            + RANK_WEIGHTS["thesis_effect"] * eff
        )
    raise ValueError(f"unsupported derived spec kind {kind!r}")


def format_value(raw, rounding):
    """Format a derived value under its explicit rounding rule."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("derived value is not a number")
    if rounding == "exact":
        if isinstance(raw, float) and not raw.is_integer():
            raise ValueError("exact rounding needs an integer value")
        return str(int(raw))
    if rounding == "2dp":
        return f"{float(raw):.2f}"
    raise ValueError(f"unsupported rounding rule {rounding!r}")


def _name_variants(term):
    t = str(term or "").strip().lower()
    if not t:
        return set()
    out = {t}
    if "_" in t:
        out.add(t.replace("_", " "))
    if t.endswith("y"):
        out.add(t[:-1] + "ies")
    if t.endswith("ies"):
        out.add(t[:-3] + "y")
    if t.endswith("s") and len(t) > 1:
        out.add(t[:-1])
    out.add(t + "s")
    return out


def _term_in_text(term, text):
    """Match a spec input term as a whole word or phrase, not as a substring."""
    for variant in _name_variants(term):
        if re.search(r"(?<![a-z0-9_])" + re.escape(variant) + r"(?![a-z0-9_])", text):
            return True
    return False


IDENT_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
QUOTED_RE = re.compile(r'"([^"]+)"|\'([^\']+)\'')
KNOWN_INPUT_WORDS = {
    "date", "as_of", "materiality", "confidence", "thesis_effect", "company_id",
    "decisions", "category", "country", "lifecycle", "status", "decision", "text",
    "event_type", "title_original", "summary_en", "magnitude_text", "id",
}
# Words that describe structure only. Condition words are derived from the
# spec condition list (where, filter_state, rank_score or explicit conditions)
# and never from a shared base vocabulary.
FORMULA_BASE_WORDS = {
    "across", "among", "and", "check", "count", "distinct", "entries",
    "evidence", "for", "ids", "of", "physical", "registered", "rows", "the",
    "values", "asset", "assets", "companies", "row",
}
# Words that read like a condition. They are allowed only when the spec declares
# the matching condition (or, for 'in', when it introduces a data container).
FORMULA_CONDITION_WORDS = {
    "shown", "filters", "filter", "active", "excludes", "exclude", "after",
    "before", "in", "with", "ledger", "where", "whose", "include", "includes",
    "is", "matched", "matches", "no", "on", "first", "render", "equals",
    "only", "less", "more", "than", "since", "until", "without",
}
CONTAINER_WORDS = {"evidence", "registered", "rows", "companies", "assets"}
EXPLICIT_CONDITION_VOCAB = {
    "visible": {"shown", "in", "ledger", "with", "no", "filter", "filters", "active", "on", "first", "render", "equals"},
    "active_filters": {"active", "filter", "filters", "with", "in"},
}


def declared_conditions(spec):
    """Return the declared condition vocabulary for one derived spec.

    A spec declares conditions with an explicit conditions list, a where list, a
    filter_state decision/country/text declaration, or the rank_score formula.
    A formula with none of these has no condition vocabulary.
    """
    vocab = set()
    declared = False
    if not isinstance(spec, dict):
        return declared, vocab
    conds = spec.get("conditions")
    if isinstance(conds, list) and conds:
        declared = True
        for cond in conds:
            name = str(cond).lower()
            vocab.update(WORD_RE.findall(name))
            vocab.update(EXPLICIT_CONDITION_VOCAB.get(name, set()))
    where = spec.get("where")
    if isinstance(where, list) and where:
        declared = True
        vocab.update({"with", "whose", "where", "is", "matches", "matched", "include", "includes", "for", "among"})
        for cond in where:
            if not isinstance(cond, dict):
                continue
            op = cond.get("op")
            if op == "gt_ref":
                vocab.add("after")
            elif op == "lt_ref":
                vocab.add("before")
            elif op == "contains":
                vocab.update({"include", "includes"})
            elif op == "eq":
                vocab.add("is")
    kind = spec.get("kind")
    if kind == "filter_state":
        declared = True
        vocab.update({"where", "is", "and", "or", "decision", "country", "text", "filter", "matched", "row", "rows", "ids", "no"})
    if kind == "rank_score":
        declared = True
        vocab.update(RANK_FORMULA_WORDS)
    return declared, vocab


def condition_word_errors(spec, formula):
    """Return condition words used without a matching declaration."""
    declared, cond_vocab = declared_conditions(spec)
    text = str(formula or "").lower()
    words = [(m.group(0), m.start(), m.end()) for m in WORD_RE.finditer(text)]
    bad = []
    for i, (tok, _start, _end) in enumerate(words):
        if tok not in FORMULA_CONDITION_WORDS:
            continue
        if tok in cond_vocab:
            continue
        if tok == "in":
            nxt = words[i + 1][0] if i + 1 < len(words) else ""
            if nxt in CONTAINER_WORDS:
                continue
        if tok == "with" and declared:
            continue
        bad.append(tok)
    return sorted(set(bad))
RANK_FORMULA_WORDS = {
    "rank", "score", "x", "recency", "materiality", "confidence", "thesis_effect",
    "max", "days", "where", "site", "as_of", "minus", "row", "date", "high",
    "medium", "low", "breaks", "watch", "confirms", "neutral", "rounded", "to",
    "decimals",
}
RANK_FORMULA_NUMBERS = (
    {float(x) for x in RANK_WEIGHTS.values()}
    | {0.6, 0.25, 1.0, 0.3, 0.15, 0.1, 0.0, 365.0, 2.0}
)
WORD_RE = re.compile(r"[a-z][a-z0-9_]*")
NUMBER_RE = re.compile(r"(?<![a-z0-9_])\d+(?:\.\d+)?(?![a-z0-9_])")


def _collect_spec_tokens(spec):
    """Collect words, identifiers and numbers that the spec itself contains."""
    words, nums = set(), set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            low = x.lower()
            words.update(WORD_RE.findall(low))
            nums.update(NUMBER_RE.findall(low))
        elif isinstance(x, (int, float)) and not isinstance(x, bool):
            nums.add(fmt_number(x))

    walk(spec)
    return words, nums


def fmt_number(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def formula_inputs(spec):
    """Return every data input that compute() reads for a derived spec."""
    req = []
    if not isinstance(spec, dict):
        return req
    kind = spec.get("kind")
    path = spec.get("path")
    if isinstance(path, str) and path:
        req.append(path.split(".")[-1])
    if kind == "count":
        for cond in spec.get("where") or []:
            if not isinstance(cond, dict):
                continue
            req.append(cond.get("field"))
            if cond.get("op") in ("eq", "contains"):
                req.append(cond.get("value"))
            elif cond.get("op") == "gt_ref":
                req.append(cond.get("ref"))
        if spec.get("distinct"):
            req.append(spec.get("distinct"))
        via = spec.get("distinct_via")
        if isinstance(via, dict):
            req.append(via.get("key_field"))
            req.append(via.get("item_field"))
            req.append(via.get("value_field"))
            vp = via.get("path")
            if isinstance(vp, str) and vp:
                req.append(vp.split(".")[-1])
            vf = via.get("file")
            if isinstance(vf, str) and vf:
                req.append(vf.rsplit("/", 1)[-1].split(".")[0])
    elif kind == "filter_state":
        if spec.get("decision") not in (None, "All"):
            req.extend(["decision", spec.get("decision")])
        if spec.get("country") not in (None, "All"):
            req.extend(["country", spec.get("country")])
        if spec.get("text_ids") is not None:
            req.append("text")
            req.extend(spec.get("text_ids") or [])
    elif kind == "rank_score":
        for name in ("date", "materiality", "confidence", "thesis_effect"):
            req.append(name)
        as_of = spec.get("as_of")
        if isinstance(as_of, dict):
            req.append(as_of.get("field"))
    return [x for x in req if isinstance(x, str) and x.strip()]


def formula_input_errors(spec, formula):
    """Return spec inputs that the plain-word formula does not name."""
    text = str(formula or "").lower()
    return [term for term in formula_inputs(spec) if not _term_in_text(term, text)]


def formula_unexpected_terms(spec, formula):
    """Return words, numbers or quoted conditions that the spec does not contain.

    The whole formula vocabulary is checked, not only identifiers and quoted
    strings. Condition words and date numbers are allowed only when the spec has
    the matching operator or value.
    """
    allowed = {str(x).lower() for x in formula_inputs(spec)}
    variants = set(allowed)
    for term in allowed:
        variants |= {v.lower() for v in _name_variants(term)}
    text = str(formula or "").lower()
    unexpected = []
    for m in IDENT_RE.finditer(text):
        tok = m.group(0)
        if tok not in allowed and tok not in variants:
            unexpected.append(tok)
    for m in QUOTED_RE.finditer(text):
        val = (m.group(1) or m.group(2) or "").strip().lower()
        if val and val not in allowed and val not in variants:
            unexpected.append('"' + val + '"')
    for word in KNOWN_INPUT_WORDS:
        if word in allowed or word in variants:
            continue
        if re.search(r"(?<![a-z0-9_])" + re.escape(word) + r"(?![a-z0-9_])", text):
            unexpected.append(word)
    kind = spec.get("kind") if isinstance(spec, dict) else None
    values_words, values_nums = _collect_spec_tokens(spec)
    declared, cond_vocab = declared_conditions(spec)
    if kind == "rank_score":
        vocab = set(RANK_FORMULA_WORDS) | set(FORMULA_BASE_WORDS) | cond_vocab | variants | values_words
        allowed_num_values = {float(x) for x in RANK_FORMULA_NUMBERS}
    else:
        vocab = set(FORMULA_BASE_WORDS) | cond_vocab | variants | values_words
        allowed_num_values = {float(x) for x in values_nums}
    # Condition words are reported separately with the declared-condition rule.
    for m in WORD_RE.finditer(text):
        tok = m.group(0)
        if tok in FORMULA_CONDITION_WORDS and tok not in cond_vocab and tok != "in":
            continue
        if tok == "in":
            continue
        if tok not in vocab and tok not in variants:
            unexpected.append(tok)
    for m in NUMBER_RE.finditer(text):
        tok = m.group(0)
        if float(tok) not in allowed_num_values:
            unexpected.append(tok)
    return sorted(set(unexpected))


def rank_formula_coefficient_errors(formula):
    """Compare every prose coefficient in RANK_FORMULA with the coefficient table used by compute().

    Every match is kept. A term must appear exactly once; a duplicate term fails
    with all values found, not only the last match.
    """
    text = str(formula or "")
    seen = {name: [] for name in RANK_WEIGHTS}
    for m in re.finditer(r"(-?\d+(?:\.\d+)?)\s*x\s*(recency|materiality|confidence|thesis_effect)\b", text):
        seen.setdefault(m.group(2), []).append(float(m.group(1)))
    errors = []
    for name, expected in RANK_WEIGHTS.items():
        vals = seen.get(name, [])
        if not vals:
            errors.append(f"weight for {name} missing expected={expected:.2f}")
        elif len(vals) > 1:
            errors.append(
                f"weight for {name} appears {len(vals)} times expected exactly 1; "
                f"all values found: {', '.join(f'{v:.2f}' for v in vals)}"
            )
        elif abs(vals[0] - expected) > 1e-9:
            errors.append(f"weight for {name} expected={expected:.2f} actual={vals[0]:.2f}")
    return errors


def parse_app_rank_weights(app_src):
    """Parse the four RANK_WEIGHTS values from app.js and return (weights, errors)."""
    src = str(app_src or "")
    blocks = re.findall(r"const\s+RANK_WEIGHTS\s*=\s*\{([^}]*)\}\s*;", src)
    if len(blocks) != 1:
        return {}, [f'app.js RANK_WEIGHTS expected="exactly one const RANK_WEIGHTS object" actual="{len(blocks)} blocks"']
    raw = blocks[0]
    pairs = re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(-?\d+(?:\.\d+)?)", raw)
    weights = {}
    errors = []
    for key, val in pairs:
        if key in weights:
            errors.append(f'app.js RANK_WEIGHTS duplicate key {key}')
        weights[key] = float(val)
    if set(weights) != set(RANK_WEIGHTS):
        errors.append(
            f'app.js RANK_WEIGHTS keys expected={sorted(RANK_WEIGHTS)} actual={sorted(weights)}'
        )
    return weights, errors


def compute_weight_errors():
    """Check that compute() multiplies by RANK_WEIGHTS table entries with no extra term."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(compute)))
    except Exception as e:  # noqa: BLE001
        return [f"compute() rank weights cannot parse compute source: {e}"]
    errors = []
    rank_terms = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        if "RANK_WEIGHTS" not in ast.unparse(node.value):
            continue
        rank_terms.append(node.value)
    if len(rank_terms) != 1:
        return [f'compute() rank weights expected="one rank_score return expression" actual="{len(rank_terms)}"']

    def flatten_add(node):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return flatten_add(node.left) + flatten_add(node.right)
        return [node]

    found = {}
    for term in flatten_add(rank_terms[0]):
        if isinstance(term, ast.BinOp) and isinstance(term.op, ast.Mult) and isinstance(term.left, ast.Subscript):
            sub = term.left
            key = sub.slice.value if isinstance(sub.slice, ast.Constant) else None
            if isinstance(sub.value, ast.Name) and sub.value.id == "RANK_WEIGHTS" and isinstance(key, str):
                found.setdefault(key, []).append(ast.unparse(term))
                continue
        errors.append(f"compute() rank score has unexpected term {ast.unparse(term)!r}")
    for name, expected in RANK_WEIGHTS.items():
        got = found.get(name, [])
        if len(got) != 1:
            errors.append(f'compute() rank weights for {name} expected="exactly one RANK_WEIGHTS term" actual="{len(got)} terms"')
    for name in found:
        if name not in RANK_WEIGHTS:
            errors.append(f"compute() rank weights uses unknown key {name!r}")
    return errors


def app_rank_weight_errors(app_src):
    """Static check: provenance_derived.py weights equal app.js RANK_WEIGHTS weights."""
    errors = []
    app_weights, parse_errors = parse_app_rank_weights(app_src)
    errors.extend(parse_errors)
    for name, derived_weight in RANK_WEIGHTS.items():
        if name not in app_weights:
            continue
        app_weight = app_weights[name]
        if abs(app_weight - derived_weight) > 1e-9:
            errors.append(
                f'rank weight for {name} differs: app.js RANK_WEIGHTS {app_weight:.2f}, '
                f'provenance_derived.py {derived_weight:.2f}'
            )
    errors.extend(compute_weight_errors())
    return errors


def formula_errors(spec, formula):
    """Return every formula problem: missing inputs, extra vocabulary, or wrong rank weights."""
    problems = []
    missing = formula_input_errors(spec, formula)
    if missing:
        problems.append("does not name spec input(s) " + ", ".join(missing))
    unexpected = formula_unexpected_terms(spec, formula)
    if unexpected:
        problems.append("names input or condition(s) not in spec: " + ", ".join(unexpected))
    bad_conditions = condition_word_errors(spec, formula)
    if bad_conditions:
        problems.append("names condition word(s) not in the declared condition list: " + ", ".join(bad_conditions))
    if isinstance(spec, dict) and spec.get("kind") == "rank_score":
        coeffs = rank_formula_coefficient_errors(formula)
        if coeffs:
            problems.extend(coeffs)
    return problems


def build_derived(docs):
    """Return every derived value used by the rendered views, keyed by field path."""
    out = {}

    def add(key, file, spec, formula, rounding="exact"):
        if spec.get("file") != file:
            raise ValueError(f"derived {key}: primary file {file} differs from spec file {spec.get('file')}")
        problems = formula_errors(spec, formula)
        if problems:
            raise ValueError(f"derived {key}: formula {'; '.join(problems)}: {formula!r}")
        raw = compute(spec, docs)
        out[key] = {
            "file": file,
            "value": format_value(raw, rounding),
            "formula": formula,
            "rounding": rounding,
            "spec": spec,
        }

    rows = docs[EVID]["rows"]
    companies = docs[COMP]["companies"]

    add("rows.length", EVID, {"kind": "length", "file": EVID, "path": "rows"},
        "count of entries in evidence rows")
    add("rows.visible.length", EVID, {"kind": "length", "file": EVID, "path": "rows",
                                     "conditions": ["visible", "active_filters"]},
        "count of evidence rows shown in the Evidence Ledger with the active filters "
        "(no filter active on first render; equals the count of entries in rows)")
    add("rows.new_since_last_review.length", EVID,
        {"kind": "count", "file": EVID, "path": "rows",
         "where": [{"field": "date", "op": "gt_ref", "ref": "last_review_date"}]},
        "count of evidence rows with date after last_review_date")
    add("rows.new_since_last_review.companies.length", EVID,
        {"kind": "count", "file": EVID, "path": "rows",
         "where": [{"field": "date", "op": "gt_ref", "ref": "last_review_date"}],
         "distinct": "company_id"},
        "count of distinct company_id values among evidence rows with date after last_review_date")
    add("rows.new_since_last_review.countries.length", EVID,
        {"kind": "count", "file": EVID, "path": "rows",
         "where": [{"field": "date", "op": "gt_ref", "ref": "last_review_date"}],
         "distinct_via": {"file": COMP, "path": "companies", "key_field": "id",
                          "value_field": "country", "item_field": "company_id"}},
        "count of distinct country values where companies id matches company_id of evidence rows with date after last_review_date")
    add("rows.breaks.guidance_credibility.length", EVID,
        {"kind": "count", "file": EVID, "path": "rows",
         "where": [{"field": "thesis_effect", "op": "eq", "value": "breaks"},
                   {"field": "category", "op": "eq", "value": "Guidance credibility"}]},
        'count of evidence rows with thesis_effect "breaks" and category "Guidance credibility"')

    add("companies.length", COMP, {"kind": "length", "file": COMP, "path": "companies"},
        "count of entries in companies")
    add("companies.countries.length", COMP,
        {"kind": "count", "file": COMP, "path": "companies", "distinct": "country"},
        "count of distinct country values across companies")

    add("ipo.rows.length", IPO, {"kind": "length", "file": IPO, "path": "rows"},
        "count of entries in rows")
    add("ipo.countries.length", IPO,
        {"kind": "count", "file": IPO, "path": "rows", "distinct": "country"},
        "count of distinct country values among rows")
    add("companies.universe.length", COMP,
        {"kind": "count", "file": COMP, "path": "companies",
         "where": [{"field": "lifecycle_state", "op": "eq", "value": "in-universe"}],
         "conditions": ["lifecycle_state is in-universe"]},
        'count of companies whose lifecycle_state is "in-universe"')
    add("companies.exited.length", COMP,
        {"kind": "count", "file": COMP, "path": "companies",
         "where": [{"field": "lifecycle_state", "op": "eq", "value": "exited"}]},
        'count of companies whose lifecycle_state is "exited"')
    add("ipo.pipeline.length", IPO,
        {"kind": "count", "file": IPO, "path": "rows",
         "where": [{"field": "lifecycle_state", "op": "eq", "value": "pipeline"}]},
        'count of rows whose lifecycle_state is "pipeline"')

    add("assets.length", ASSETS, {"kind": "length", "file": ASSETS, "path": "assets"},
        "count of entries in registered assets")
    add("assets.checked_count", CHECKS,
        {"kind": "count", "file": CHECKS, "path": "assets",
         "where": [{"field": "status", "op": "eq", "value": "checked"}]},
        'count of physical-check asset entries whose status is "checked"')

    for key in DECISIONS:
        add(f"rows.decisions.{key}.length", EVID,
            {"kind": "count", "file": EVID, "path": "rows",
             "where": [{"field": "decisions", "op": "contains", "value": key}]},
            f'count of evidence rows whose decisions include "{key}"')
        add(f"rows.decisions.{key}.companies.length", EVID,
            {"kind": "count", "file": EVID, "path": "rows",
             "where": [{"field": "decisions", "op": "contains", "value": key}],
             "distinct": "company_id"},
            f'count of distinct company_id values among evidence rows whose decisions include "{key}"')
        add(f"rows.decisions.{key}.new.length", EVID,
            {"kind": "count", "file": EVID, "path": "rows",
             "where": [{"field": "decisions", "op": "contains", "value": key},
                       {"field": "date", "op": "gt_ref", "ref": "last_review_date"}]},
            f'count of evidence rows whose decisions include "{key}" and date after last_review_date')
        add(f"rows.decisions.{key}.breaks.length", EVID,
            {"kind": "count", "file": EVID, "path": "rows",
             "where": [{"field": "decisions", "op": "contains", "value": key},
                       {"field": "thesis_effect", "op": "eq", "value": "breaks"}]},
            f'count of evidence rows whose decisions include "{key}" and thesis_effect is "breaks"')

    for c in companies:
        cid = c["id"]
        for effect in EFFECTS:
            add(f"rows.companies.{cid}.{effect}.length", EVID,
                {"kind": "count", "file": EVID, "path": "rows",
                 "where": [{"field": "company_id", "op": "eq", "value": cid},
                           {"field": "thesis_effect", "op": "eq", "value": effect}]},
                f'count of evidence rows for company_id "{cid}" with thesis_effect "{effect}"')
        for key in DECISIONS:
            add(f"rows.decisions.{key}.companies.{cid}.length", EVID,
                {"kind": "count", "file": EVID, "path": "rows",
                 "where": [{"field": "decisions", "op": "contains", "value": key},
                           {"field": "company_id", "op": "eq", "value": cid}]},
                f'count of evidence rows for company_id "{cid}" whose decisions include "{key}"')
            for effect in EFFECTS:
                add(f"rows.decisions.{key}.companies.{cid}.{effect}.length", EVID,
                    {"kind": "count", "file": EVID, "path": "rows",
                     "where": [{"field": "decisions", "op": "contains", "value": key},
                               {"field": "company_id", "op": "eq", "value": cid},
                               {"field": "thesis_effect", "op": "eq", "value": effect}]},
                    f'count of evidence rows for company_id "{cid}" whose decisions include "{key}" '
                    f'and thesis_effect is "{effect}"')

    for country in sorted({c["country"] for c in companies}):
        add(f"companies.count_by_country.{country}.length", COMP,
            {"kind": "count", "file": COMP, "path": "companies",
             "where": [{"field": "country", "op": "eq", "value": country}]},
            f'count of companies whose country is "{country}"')
    for lifecycle in sorted({c["lifecycle"] for c in companies}):
        add(f"companies.count_by_lifecycle.{lifecycle}.length", COMP,
            {"kind": "count", "file": COMP, "path": "companies",
             "where": [{"field": "lifecycle", "op": "eq", "value": lifecycle}]},
            f'count of companies whose lifecycle is "{lifecycle}"')

    # Ledger filter states: country-only, text, and combined filter paths.
    # The text state code is the sorted visible row ids, so every query maps to
    # a finite state that has its own derived record.
    row_ids = [r["id"] for r in rows]
    by_id, country_of = _company_maps(docs)
    search_texts = []
    for r in rows:
        c = by_id.get(r.get("company_id"), {})
        search_texts.append(" ".join([
            str(c.get("name") or ""), str(c.get("ticker") or ""), str(c.get("sector") or ""),
            str(r.get("event_type") or ""), str(r.get("category") or ""),
            str(r.get("summary_en") or ""), str(r.get("magnitude_text") or ""),
        ]).lower())
    text_masks = _text_match_masks(search_texts)
    decisions = [None] + DECISIONS
    countries = [None] + sorted({c["country"] for c in companies})
    for decision in decisions:
        for country in countries:
            base_mask = 0
            for i, r in enumerate(rows):
                if decision is not None and decision not in (r.get("decisions") or []):
                    continue
                if country is not None and country_of.get(r.get("company_id")) != country:
                    continue
                base_mask |= 1 << i
            if decision is None and country is None:
                pass
            elif decision is not None and country is None:
                pass
            else:
                base_ids = [row_ids[i] for i in range(len(rows)) if (base_mask >> i) & 1]
                path = filter_field_path(decision or "All", country or "All", "", base_ids)
                add(path, EVID,
                    {"kind": "filter_state", "file": EVID, "path": "rows",
                     "decision": decision, "country": country, "text_ids": None},
                    filter_state_formula(decision, country, None))
            visible_masks = {m & base_mask for m in text_masks}
            for vm in sorted(visible_masks):
                visible_ids = [row_ids[i] for i in range(len(rows)) if (vm >> i) & 1]
                path = filter_field_path(decision or "All", country or "All", "x", visible_ids)
                add(path, EVID,
                    {"kind": "filter_state", "file": EVID, "path": "rows",
                     "decision": decision, "country": country, "text_ids": visible_ids},
                    filter_state_formula(decision, country, visible_ids))

    for i in range(len(rows)):
        add(f"rows[{i}].rank_score", EVID,
            {"kind": "rank_score", "file": EVID, "path": "rows", "index": i,
             "as_of": {"file": SITE, "field": "as_of"}},
            RANK_FORMULA, "2dp")

    return dict(sorted(out.items()))
