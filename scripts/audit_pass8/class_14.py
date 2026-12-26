"""Class 14: static provenance ignores data file and figure record hashes."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "companies.json"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--static"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "one whitespace change in companies.json passes static hashes",
        "check_provenance.py --static after appending one newline to data/companies.json",
        code, text, "wrong hash",
    )]
