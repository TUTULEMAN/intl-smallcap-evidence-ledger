"""Class 19: hashchange listener returns early for any #ledger? hash."""
import sys
import check_audit_pass6 as p6

OLD = '    const current = "#" + (STATE.view === "ledger" ? ledgerHash() : STATE.view === "company" ? "company/" + STATE.companyId : STATE.view === "freshness" ? freshnessHash() : STATE.view);'
NEW = '    if (raw.indexOf("#ledger?") === 0) return;\n' + OLD


def static():
    dst, _td = p6.copy_repo()
    p6.mutate(dst / "app.js", OLD, NEW)
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, timeout=60)
    return [p6.record(
        "hashchange listener returns early for any #ledger? hash",
        "check_ui_states.py --static after adding if (raw.indexOf(\"#ledger?\") === 0) return before applyHash",
        code, text, "deep link",
    )]


def browser():
    dst, _td = p6.copy_repo()
    p6.mutate(dst / "app.js", OLD, NEW)
    code_b, text_b = p6.run([sys.executable, "scripts/make_offline_bundle.py"], dst, timeout=120)
    if code_b != 0:
        raise RuntimeError(f"make_offline_bundle.py failed: {text_b[:300]}")
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py"], dst, timeout=300)
    return [p6.record(
        "browser hashchange to second filtered ledger hash and back/forward",
        "check_ui_states.py browser with early return for #ledger? hashes before applyHash",
        code, text, "ledger hashchange",
    )]
