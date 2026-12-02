"""Release gate: source rules, lint, SDK validation + ABI schema (runner v0.6.0-rc16), and every Direct Mode test.

Run it before every deployment: python scripts/preflight.py
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "contracts"
CONTRACT = CONTRACTS / "chorus.py"
SCHEMA = ROOT / "artifacts" / "chorus.abi.json"
GENVM_VERSION = "v0.6.0-rc16"  # GenVM v0.4 runner served by Studio v0.123 (Consensus v0.6)
ABI_SCHEMA_TOOL = ROOT / "scripts" / "abi_schema.py"
WRITE_SCHEMA = "--write-schema" in sys.argv


SOURCES = sorted(CONTRACTS.glob("*.py"))
if SOURCES != [CONTRACT]:
    raise SystemExit(f"release gate requires only contracts/chorus.py; found {[p.name for p in SOURCES]}")

raw = CONTRACT.read_bytes()
source = raw.decode("utf-8")
lines = source.splitlines()
version_match = re.search(r'^VERSION\s*=\s*"(\d+\.\d+\.\d+)"\s*$', source, re.MULTILINE)
header = re.fullmatch(r"# v(\d+\.\d+\.\d+)", lines[0]) if lines else None
# Line 1 is the GenVM runner marker and must stay exactly "# v0.4.0"; VERSION is the contract's
# own semantic version and is allowed to move independently of it.
if not version_match:
    raise SystemExit("contracts/chorus.py must define VERSION = \"x.y.z\"")
if not header or header.group(1) != "0.4.0":
    raise SystemExit('the first line must be the GenVM v0.4 marker "# v0.4.0"')
if len(lines) < 2 or not re.fullmatch(r'# \{ "Depends": "py-genlayer:[a-z0-9]+" \}', lines[1]):
    raise SystemExit("second line must pin the py-genlayer dependency")
REQUIRED_PINS = {"genlayer-py": "0.19.0", "genlayer-test": "0.30.0", "genvm-linter": "0.11.0"}
pins: dict[str, str] = {}
for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    # Exact stable pins, plus a lower bound for pytest (a test runner, not part of the release).
    pin = re.fullmatch(r"([A-Za-z0-9_.-]+)(==|>=)(\d+(?:\.\d+)*)", line)
    if not pin or (pin.group(2) == ">=" and pin.group(1) not in ("pytest", "cloudpickle")):
        raise SystemExit(f"release dependency must be pinned to a stable version: {line}")
    pins[pin.group(1)] = pin.group(3)
for package, version in REQUIRED_PINS.items():
    if pins.get(package) != version:
        raise SystemExit(f"requirements.txt must pin {package}=={version} (found {pins.get(package)})")
if "pytest" not in pins:
    raise SystemExit("requirements.txt must list pytest")
# Without cloudpickle Direct Mode silently skips verifying that the leader/validator closures
# can be shipped to validators, which is a live-only failure.
if "cloudpickle" not in pins:
    raise SystemExit("requirements.txt must list cloudpickle (it arms the closure pickling guard)")
try:
    import cloudpickle  # noqa: F401
except ImportError:
    raise SystemExit("cloudpickle is not installed: run python -m pip install -r requirements.txt")

ast.parse(source, filename=str(CONTRACT))
subprocess.run([sys.executable, "-m", "compileall", "-q", "contracts", "tests", "scripts"],
               cwd=ROOT, check=True)

lint = shutil.which("genvm-lint") or shutil.which("genvm-lint.exe")
if not lint:
    candidate = Path(sys.executable).with_name("genvm-lint.exe" if os.name == "nt" else "genvm-lint")
    if candidate.exists():
        lint = str(candidate)
if not lint:
    raise SystemExit("genvm-lint is required; install requirements.txt")

env = os.environ.copy()
env["GENVM_VERSION"] = GENVM_VERSION
# Static safety rules. genvm-linter 0.11.0 cannot unpack the .zip runners of GenVM v0.4, so its
# ``validate`` / ``schema`` commands are replaced by scripts/abi_schema.py, which loads the SDK of
# the pinned runner the same way genlayer-test does.
subprocess.run([lint, "lint", str(CONTRACT)], cwd=ROOT, check=True, env=env)

with tempfile.TemporaryDirectory() as temp_dir:
    generated = Path(temp_dir) / "chorus.abi.json"
    subprocess.run([sys.executable, str(ABI_SCHEMA_TOOL), str(CONTRACT), "--runner", GENVM_VERSION,
                    "--output", str(generated)], cwd=ROOT, check=True, env=env)
    if WRITE_SCHEMA:
        SCHEMA.parent.mkdir(exist_ok=True)
        SCHEMA.write_bytes(generated.read_bytes())
        print(f"wrote {SCHEMA.relative_to(ROOT)}")
    elif SCHEMA.exists() and generated.read_bytes() != SCHEMA.read_bytes():
        raise SystemExit("generated ABI differs from tracked artifacts/chorus.abi.json "
                         "(run: python scripts/preflight.py --write-schema)")
    schema_state = "matches tracked file" if SCHEMA.exists() else "generated OK (no tracked copy yet)"

test_env = os.environ.copy()
test_env["GENVM_VERSION"] = GENVM_VERSION
test = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/direct", "-q"],
    cwd=ROOT, capture_output=True, text=True, env=test_env,
)
print(test.stdout, end="")
print(test.stderr, end="", file=sys.stderr)
if test.returncode:
    raise SystemExit(test.returncode)
summary = test.stdout + "\n" + test.stderr
# "12 passed, 3 warnings in 4.2s" is a clean run; warnings are tolerated, skips and failures are not.
tail = re.search(r"(?m)^=*\s*((?:\d+ \w+(?:, )?)+)\s+in\s[\d.]+s", summary)
if not tail:
    raise SystemExit("pytest summary count could not be verified")
counts = {word: int(number) for number, word in re.findall(r"(\d+) (\w+)", tail.group(1))}
passed, skipped, failed = counts.get("passed", 0), counts.get("skipped", 0), counts.get("failed", 0)
errors = counts.get("error", 0) + counts.get("errors", 0)
if not passed or skipped or failed or errors:
    raise SystemExit(f"release gate requires passing tests and zero skips: {passed=}, {skipped=}, {failed=}, {errors=}")

print(f"genvm_runner={GENVM_VERSION}")
print(f"contract_version={version_match.group(1)}")
print(f"contract_sha256={hashlib.sha256(raw).hexdigest()}")
print(f"contract_source_bytes={len(raw)}")
print(f"direct_mode_tests={passed}")
print(f"tests_skipped={skipped}")
print(f"tests_failed={failed}")
print("deployable_contract_sources=1")
print("lint=PASS")
print(f"schema={schema_state}")
print("preflight=PASS")
