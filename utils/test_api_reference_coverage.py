# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "fused",
#   "griffe ~= 1.7",
# ]
# ///
#
# Checks that every method in the allowlists from generate_reference_docs.py:
#   1. Exists in the installed fused package
#   2. Appears as a heading in the corresponding MDX file
#
# Red-green usage:
#   uv run --with "fused==$(cat utils/fused-version.txt)" utils/test_api_reference_coverage.py  # red
#   uv run --reinstall-package fused utils/generate_reference_docs.py  # fix
#   uv run --with "fused==$(cat utils/fused-version.txt)" utils/test_api_reference_coverage.py  # green

import importlib
import sys
from pathlib import Path

import griffe
import fused
import fused.api as _fused_api

ROOT = Path(__file__).parent / ".."

# ── Package load ───────────────────────────────────────────────────────────────

_DOCS_VERSION = (ROOT / "utils" / "fused-version.txt").read_text().strip()
if fused.__version__ != _DOCS_VERSION:
    sys.exit(
        f"Installed fused v{fused.__version__}, but the API reference was generated for v{_DOCS_VERSION}.\n"
        f'Run: uv run --with "fused=={_DOCS_VERSION}" utils/test_api_reference_coverage.py'
    )
print(f"Testing API reference coverage for fused v{fused.__version__}\n")
mod = griffe.load("fused", docstring_parser="google")
mod_api = mod["api"]

# ── Allowlists ─────────────────────────────────────────────────────────────────
# Curated lists (intentional subsets of larger modules — stay hardcoded)
# Class-level lists are dynamic (all public documented members auto-discovered)

# Mirror generate_reference_docs.py: curated order + auto-detected functions
# from fused.__all__ (find_dataset, load_async, register_dataset, run_async, …).
TOP_LEVEL_FUNCTIONS = [
    "udf",
    "cache",
    "load",
    "run",
    "submit",
    "download",
    "ingest",
    "ingest_nongeospatial",
    "file_path",
    "get_chunks_metadata",
    "get_chunk_from_table",
]
_known_top = set(TOP_LEVEL_FUNCTIONS)
for _name in sorted(fused.__all__):
    if _name.startswith("_") or _name in _known_top:
        continue
    _member = mod.members.get(_name)
    if _member is None:
        continue
    try:
        if (
            _member.kind.value == "function"
            and _member.docstring
            and _member.docstring.value.strip()
        ):
            TOP_LEVEL_FUNCTIONS.append(_name)
    except Exception:
        continue

# Mirror generate_reference_docs.py: auto-detect fused.api functions from
# `__all__` minus a blocklist (keeps integrations like airtable/notion in sync).
API_BLOCKLIST = {
    "_session_token",
    "FusedAPI",
    "FusedDockerAPI",
    "DriveFileSystem",
    "FdFileSystem",
    "NotebookCredentials",
}
_AUTH_SUPPLEMENT = {"access_token", "auth_scheme", "logout"}
FUSED_API_FUNCTIONS = sorted(
    _AUTH_SUPPLEMENT
    | {
        name for name in _fused_api.__all__
        if not name.startswith("_")
        and name not in API_BLOCKLIST
        and not (name.startswith("Fused") and name.endswith("Connection"))
        and name in mod_api.members
        and mod_api[name].kind.value == "function"
    }
)

# Auto-detected Fused*Connection classes, each with its public documented methods.
CONNECTION_CLASSES = sorted(
    name for name in _fused_api.__all__
    if name.startswith("Fused") and name.endswith("Connection")
    and name not in API_BLOCKLIST
)

FUSED_API_CLASS_METHODS = [
    "create_udf_access_token",
    "upload",
    "start_job",
    "get_jobs",
    "get_status",
    "get_logs",
    "tail_logs",
    "wait_for_job",
    "cancel_job",
    "auth_token",
]

H3_FUNCTIONS = sorted(
    name for name in importlib.import_module("fused._h3").__all__ if name != "sources"
)

H3_SOURCES = sorted(importlib.import_module("fused._h3.sources").__all__)

MODULE_FUNCTIONS = {
    page: [*importlib.import_module(f"fused._{page}").__all__, *extra]
    for page, extra in [("bbox", []), ("catalog", ["list"]), ("table", [])]
}

# Per connection class: all public documented methods, discovered dynamically.
CONNECTION_METHODS = {
    class_name: sorted(
        name for name, member in mod_api[class_name].members.items()
        if not name.startswith("_")
        and member.kind.value == "function"
        and member.docstring and member.docstring.value.strip()
    )
    for class_name in CONNECTION_CLASSES
    if class_name in mod_api.members
}

# Dynamic: all public documented members — picks up new additions automatically
JOBPOOL_METHODS = sorted(
    name for name, member in mod["_submit"]["JobPool"].members.items()
    if not name.startswith("_")
    and member.docstring and member.docstring.value.strip()
)

# Mirror the generator: `all_members` includes methods inherited from `BaseUdf`
# (schedule, get_schedule, to_fused, etc.); skip deprecation stubs whose only
# docstring is "Deprecated." (original_headers, headers, utils).
UDF_MEMBERS = sorted(
    name for name, member in mod["models"]["Udf"].all_members.items()
    if not name.startswith("_")
    and member.docstring and member.docstring.value.strip()
    and member.docstring.value.strip() != "Deprecated."
)

ASYNC_JOBPOOL_ASYNC_METHODS = sorted(
    name for name, member in mod["_submit"]["AsyncJobPool"].members.items()
    if name.endswith("_async")
    and not name.startswith("_")
    and member.docstring and member.docstring.value.strip()
)

# ── Helpers ───────────────────────────────────────────────────────────────────

failures: list[str] = []
warnings: list[str] = []
checks_run = 0

# Heading format per file (from inspecting generate_reference_docs.py output):
#   top-level-functions.mdx : ## @fused.udf / ## fused.run  (level 2, full path)
#   api.mdx module functions : ## {name}                     (level 2, bare name)
#   api.mdx FusedAPI methods : ### {name}                    (level 3, bare name)
#   h3.mdx                  : ## {name}                      (level 2, bare name)
#   udf.mdx members         : ### {name}                     (level 3, bare name)
#   jobpool.mdx methods     : ### {name}                     (level 3, bare name)


def check_in_package(mod_obj, name: str, context: str) -> bool:
    """Returns True if name exists in the package; warns (doesn't fail) if missing."""
    global checks_run
    checks_run += 1
    if name not in mod_obj.members:
        warnings.append(
            f"[STALE ALLOWLIST] {context}.{name} not in package"
            " — remove from allowlist in generate_reference_docs.py"
        )
        return False
    return True


_missing_mdx_reported: set[Path] = set()


def check_in_mdx(mdx_path: Path, heading: str, context: str, level: int = 2) -> bool:
    """Fails if the MDX file is missing or doesn't contain the expected heading."""
    global checks_run
    checks_run += 1
    if not mdx_path.exists():
        if mdx_path not in _missing_mdx_reported:
            failures.append(
                f"[MDX FILE MISSING] {mdx_path.relative_to(ROOT)}"
                " — run generate_reference_docs.py to create it"
            )
            _missing_mdx_reported.add(mdx_path)
        return False
    content = mdx_path.read_text(encoding="utf-8")
    marker = f"{'#' * level} {heading}"
    if marker not in content:
        failures.append(
            f"[NOT IN DOCS] {context}"
            f" — heading '{marker}' missing in {mdx_path.name}"
        )
        return False
    return True


# ── Top-level functions ────────────────────────────────────────────────────────
# Headings: ## @fused.udf / ## @fused.cache  OR  ## fused.{name}

top_level_mdx = ROOT / "docs" / "python-sdk" / "top-level-functions.mdx"

for name in TOP_LEVEL_FUNCTIONS:
    if not check_in_package(mod, name, "fused"):
        continue
    if name in ("udf", "cache"):
        heading = f"@fused.{name}"
    else:
        heading = f"fused.{name}"
    check_in_mdx(top_level_mdx, heading, f"fused.{name}", level=2)

# ── fused.api module functions ─────────────────────────────────────────────────
# Headings: ## {name}  (bare name, not fused.api.{name})

api_mdx = ROOT / "docs" / "python-sdk" / "api-reference" / "api.mdx"

for name in FUSED_API_FUNCTIONS:
    if check_in_package(mod_api, name, "fused.api"):
        check_in_mdx(api_mdx, name, f"fused.api.{name}", level=2)

# ── FusedAPI class methods ─────────────────────────────────────────────────────
# Headings: ### {name}  (under ## FusedAPI)

if "FusedAPI" in mod_api.members:
    for name in FUSED_API_CLASS_METHODS:
        if check_in_package(mod_api["FusedAPI"], name, "fused.api.FusedAPI"):
            check_in_mdx(api_mdx, name, f"FusedAPI.{name}", level=3)

# ── JobPool methods ────────────────────────────────────────────────────────────
# Headings: ### {name}  (under ## JobPool)

jobpool_mdx = ROOT / "docs" / "python-sdk" / "api-reference" / "jobpool.mdx"

for name in JOBPOOL_METHODS:
    check_in_mdx(jobpool_mdx, name, f"JobPool.{name}", level=3)

# ── AsyncJobPool async methods ─────────────────────────────────────────────────
# Headings: ### {name}  (under ## AsyncJobPool)

for name in ASYNC_JOBPOOL_ASYNC_METHODS:
    check_in_mdx(jobpool_mdx, name, f"AsyncJobPool.{name}", level=3)

# ── Udf members ────────────────────────────────────────────────────────────────
# Headings: ### {name}  (under ## Udf)

udf_mdx = ROOT / "docs" / "python-sdk" / "api-reference" / "udf.mdx"

for name in UDF_MEMBERS:
    check_in_mdx(udf_mdx, name, f"Udf.{name}", level=3)

# ── fused.h3 functions ─────────────────────────────────────────────────────────
# Headings: ## {name}  (bare name, not fused.h3.{name})

h3_mdx = ROOT / "docs" / "python-sdk" / "api-reference" / "h3.mdx"
mod_h3 = mod["h3"]

for name in H3_FUNCTIONS:
    if check_in_package(mod_h3, name, "fused.h3"):
        check_in_mdx(h3_mdx, name, f"fused.h3.{name}", level=2)

for name in H3_SOURCES:
    check_in_mdx(h3_mdx, f"sources.{name}", f"fused.h3.sources.{name}", level=2)

for page, names in MODULE_FUNCTIONS.items():
    page_mdx = ROOT / "docs" / "python-sdk" / "api-reference" / f"{page}.mdx"
    for name in names:
        if check_in_package(mod[f"_{page}"], name, f"fused.{page}"):
            check_in_mdx(page_mdx, name, f"fused.{page}.{name}", level=2)

# ── Fused*Connection class methods ────────────────────────────────────────────
# Headings: ### {name}  (under ## Fused{Name}Connection)

for class_name, methods in CONNECTION_METHODS.items():
    for name in methods:
        check_in_mdx(api_mdx, name, f"{class_name}.{name}", level=3)

# ── Report ────────────────────────────────────────────────────────────────────

if warnings:
    print(f"Warnings ({len(warnings)} stale allowlist entries):\n")
    for w in warnings:
        print(f"  {w}")
    print()

if failures:
    print(f"FAILED — {len(failures)} issue(s) found (out of {checks_run} checks):\n")
    for f in failures:
        print(f"  {f}")
    print(
        "\nTo regenerate missing or stale docs, run:\n"
        "  uv run --reinstall-package fused utils/generate_reference_docs.py\n"
        "Then re-run this script to confirm all checks pass."
    )
    sys.exit(1)
else:
    print(f"PASSED — all {checks_run} checks passed")
    sys.exit(0)
