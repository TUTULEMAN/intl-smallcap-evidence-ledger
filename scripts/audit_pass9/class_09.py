"""F9 (extra): a full street address passes in owner_mailing_address.

Set owner_mailing_address to "410 S. Morgan St, Unit 619, Chicago, IL 60607"
and also append that address to README.md. validate_data.py must fail with
[address rule], naming the pinned owner address and the street-address shape.
"""
import sys
import check_audit_pass6 as p6

ADDRESS = "410 S. Morgan St, Unit 619, Chicago, IL 60607"


def static():
    dst, _td = p6.copy_repo()
    site_path = dst / "data" / "site.json"
    site = p6.load_json(site_path)
    site["owner_mailing_address"] = ADDRESS
    p6.save_json(site_path, site)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=120)
    first = p6.record(
        "street address in owner_mailing_address",
        f"validate_data.py with owner_mailing_address={ADDRESS!r}",
        code, text, ["[address rule]", "owner_mailing_address", "street-address shape", ADDRESS],
    )

    dst2, _td2 = p6.copy_repo()
    readme = dst2 / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\n" + ADDRESS + "\n", encoding="utf-8", newline="\n")
    code2, text2 = p6.run([sys.executable, "scripts/validate_data.py"], dst2, env=p6.NO_BROWSER_ENV, timeout=120)
    second = p6.record(
        "street address appended to README.md published file",
        f"validate_data.py with {ADDRESS!r} appended to README.md",
        code2, text2, ["[address rule]", "published file README.md", "street-address shape"],
    )
    return [first, second]
