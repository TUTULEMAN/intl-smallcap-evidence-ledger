"""F5: static mode can run a browser-dependent proof and still report green.

The attack puts class 20's build_provenance proof back into the static group.
Static mode sets SMALLCAP_STATIC_NO_BROWSER=1 and blocks the browser runner, so
check_audit_pass8.py --mode static must exit 1 and fail the class 20 proof.
Before the fix, the browser was launched inside static mode and the harness
stayed green at exit 0.
"""
import shutil
import sys
import check_audit_pass6 as p6


def _attack():
    dst, _td = p6.copy_repo()
    git_entry = p6.ROOT / ".git"
    if git_entry.exists():
        target = dst / ".git"
        if git_entry.is_dir():
            shutil.copytree(git_entry, target)
        else:
            shutil.copy2(git_entry, target)
    c20 = dst / "scripts" / "audit_pass8" / "class_20.py"
    src = c20.read_text(encoding="utf-8")
    old_static = "    return [_attack_diff_names()]"
    if old_static in src:
        c20.write_text(
            src.replace(old_static, "    return [_attack_build_unlisted(), _attack_diff_names()]", 1),
            encoding="utf-8", newline="\n",
        )
    elif "return [_attack_build_unlisted(), _attack_diff_names()]" not in src:
        raise RuntimeError("class_20 static target not found")
    gitconfig = dst.parent / "gitconfig"
    gitconfig.write_text("[safe]\n\tdirectory = *\n", encoding="utf-8")
    code, text = p6.run(
        [sys.executable, "scripts/check_audit_pass8.py", "--mode", "static"],
        dst, env={"GIT_CONFIG_GLOBAL": str(gitconfig)}, timeout=300,
    )
    return p6.record(
        "class 20 build_provenance browser proof put back into static mode",
        "check_audit_pass8.py --mode static after class_20.static calls _attack_build_unlisted",
        code, text, ["check_audit_pass8.py: FAIL"],
    )


def static():
    return [_attack()]
