#!/usr/bin/env python3
"""Check that FIBlock works when it is installed, not merely from its source tree.

    python scripts/verify_installation.py dist --wheel
    python scripts/verify_installation.py dist --sdist
    python scripts/verify_installation.py path/to/fiblock-0.3.1-py3-none-any.whl
    python scripts/verify_installation.py .                      # install from this copy of the repository
    python scripts/verify_installation.py "git+https://github.com/TagirFabarisov/FIBlock-Py"

What it does, with nothing but the Python standard library:

1. creates a fresh virtual environment in a temporary directory;
2. installs the given file, directory or address into it with pip, together with pytest;
3. copies the tests, the examples and the documents to a second temporary
   directory, outside the source tree, and works there, so that only the
   installed package can be imported;
4. imports the package and checks that it was loaded from the environment;
5. runs the tests;
6. runs every example;
7. runs a seeded campaign in two separate processes and compares the results
   with each other and with the stored reference.

It prints a summary and ends with exit code 0 only if every step succeeded.
``--python`` chooses the interpreter for the environment (default: the one
running this script), ``--numpy "numpy==1.22.*"`` a particular NumPy,
``--json FILE`` writes the summary as JSON, ``--keep`` keeps the directories.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
COPIED = ("tests", "examples", "docs", "README.md", "CHANGELOG.md", "CITATION.cff", "LICENSE", "NOTICE")


def run(command, cwd, env=None, check=False):
    done = subprocess.run([str(c) for c in command], cwd=str(cwd), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and done.returncode != 0:
        sys.stdout.write(done.stdout)
        sys.stderr.write(done.stderr)
        raise SystemExit(f"FAILED: {' '.join(str(c) for c in command)}")
    return done


def choose(artifact, kind):
    """The file to install: a named file or address as it is; from a directory, the one wheel or source distribution."""
    path = Path(artifact)
    if kind and path.is_dir():
        pattern = "*.whl" if kind == "wheel" else "*.tar.gz"
        found = sorted(path.glob(pattern))
        if len(found) != 1:
            raise SystemExit(f"expected exactly one {pattern} in {path}, found {[f.name for f in found]}")
        return str(found[0].resolve())
    return str(path.resolve()) if path.exists() else artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("artifact", help="a wheel, a source distribution, a directory, or anything pip can install")
    parser.add_argument("--wheel", dest="kind", action="store_const", const="wheel", help="artifact is a directory: take the wheel in it")
    parser.add_argument("--sdist", dest="kind", action="store_const", const="sdist", help="artifact is a directory: take the source distribution in it")
    parser.add_argument("--python", default=sys.executable, help="interpreter for the fresh environment")
    parser.add_argument("--numpy", default=None, help='a NumPy requirement to install, for example "numpy==1.22.*"')
    parser.add_argument("--json", default=None, help="write the summary to this file")
    parser.add_argument("--keep", action="store_true", help="keep the temporary directories")
    args = parser.parse_args()

    artifact = choose(args.artifact, args.kind)
    base = Path(tempfile.mkdtemp(prefix="fiblock-verify-")).resolve()
    environment, work = base / "environment", base / "work"
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
    summary = {"artifact": Path(artifact).name if Path(artifact).exists() else artifact, "ok": False}
    try:
        # 1-2. a fresh environment with the package and pytest
        run([args.python, "-m", "venv", environment], cwd=base, env=env, check=True)
        python = environment / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
        requirements = [artifact, "pytest>=7"] + ([args.numpy] if args.numpy else [])
        run([python, "-m", "pip", "install", "--disable-pip-version-check", *requirements], cwd=base, env=env, check=True)

        # 3. the tests, examples and documents, outside the source tree
        work.mkdir()
        for name in COPIED:
            source = SOURCE / name
            if source.is_dir():
                shutil.copytree(source, work / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            elif source.is_file():
                shutil.copy2(source, work / name)

        # 4. import: the package must come from the environment
        probe = ("import json, sys, numpy, fiblock; "
                 "print(json.dumps({'python': sys.version.split()[0], 'numpy': numpy.__version__, "
                 "'fiblock': fiblock.__version__, 'file': fiblock.__file__}))")
        info = json.loads(run([python, "-c", probe], cwd=work, env=env, check=True).stdout)
        loaded_from = Path(info.pop("file")).resolve()
        summary.update(info)
        summary["platform"] = sys.platform
        inside = environment in loaded_from.parents
        summary["imported_from_environment"] = inside
        if not inside:
            raise SystemExit(f"FAILED: fiblock was imported from {loaded_from}, not from the fresh environment")

        # 5. the tests
        tests = run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=work, env=env)
        last = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else ""
        counts = {word: int(number) for number, word in re.findall(r"(\d+) (passed|failed|skipped|error|errors)", last)}
        summary["tests"] = {"passed": counts.get("passed", 0), "failed": counts.get("failed", 0) + counts.get("error", 0) + counts.get("errors", 0),
                            "skipped": counts.get("skipped", 0), "ok": tests.returncode == 0}
        if tests.returncode != 0:
            sys.stdout.write(tests.stdout[-6000:])

        # 6. the examples
        examples = sorted((work / "examples").glob("*.py"))
        failed = []
        for script in examples:
            done = run([python, script], cwd=work, env=env)
            if done.returncode != 0 or done.stderr.strip():
                failed.append(script.name)
                sys.stdout.write(f"--- {script.name}\n{done.stderr[-3000:]}\n")
        summary["examples"] = {"run": len(examples), "failed": failed, "ok": bool(examples) and not failed}

        # 7. a seeded campaign in two separate processes, and against the stored reference
        reference = work / "tests" / "reference_campaign.py"
        outputs = [run([python, reference], cwd=work, env=dict(env, PYTHONHASHSEED=seed), check=True).stdout.strip()
                   for seed in ("1", "987654")]
        stored = run([python, "-c", "import json, sys; sys.path.insert(0, 'tests'); import reference_campaign as r; "
                                    "print(json.dumps(r.ACTIVATION_TIMES, sort_keys=True))"], cwd=work, env=env, check=True).stdout
        same_processes = outputs[0] == outputs[1]
        same_reference = json.loads(outputs[0])["activations"] == json.loads(stored)
        summary["seeded"] = {"same_in_two_processes": same_processes, "same_as_stored_reference": same_reference,
                             "digest": hashlib.sha256(outputs[0].encode("utf-8")).hexdigest()[:16],
                             "ok": same_processes and same_reference}

        summary["ok"] = summary["tests"]["ok"] and summary["examples"]["ok"] and summary["seeded"]["ok"]
    finally:
        if args.json:
            Path(args.json).write_text(json.dumps(summary, indent=1), encoding="utf-8")
        if args.keep:
            print(f"kept: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)

    t, e, s = summary["tests"], summary["examples"], summary["seeded"]
    print(f"installed   : {summary['artifact']}")
    print(f"environment : Python {summary['python']}, NumPy {summary['numpy']}, fiblock {summary['fiblock']}, {summary['platform']}")
    print(f"tests       : {t['passed']} passed, {t['failed']} failed, {t['skipped']} skipped")
    print(f"examples    : {e['run'] - len(e['failed'])} of {e['run']} ran without error")
    print(f"seeded run  : same in two processes: {s['same_in_two_processes']}; same as the stored reference: "
          f"{s['same_as_stored_reference']}; digest {s['digest']}")
    print("RESULT      : " + ("everything succeeded" if summary["ok"] else "FAILED"))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
