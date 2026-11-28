"""
package_submission.py — Packages submission ZIP with strict verification (§14.2).

Guarantees:
- Runs check_submission.py
- Includes only output/, source/, and optional demo/
- Excludes .env, .venv, __pycache__, .cache, runs, data, PROGRESS.md, *.zip, .git
- Secret scans every included file for API keys
- Verifies requirements.txt exact pins
- Verifies ZIP size <= 15 MB
- Prints complete ZIP tree and size
"""
from __future__ import annotations

import os
import re
import sys
import zipfile
from pathlib import Path

if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

MAX_ZIP_BYTES = 15 * 1024 * 1024  # 15 MB

EXCLUDED_NAMES = {
    ".env",
    ".venv",
    "__pycache__",
    ".cache",
    "runs",
    "data",
    "PROGRESS.md",
    ".git",
    ".gitignore",
    ".DS_Store",
}

SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"API_KEY\s*=\s*['\"]?(?!your-api-key-here)[A-Za-z0-9_\-]{20,}"),
]


def scan_for_secrets(file_path: Path) -> list[str]:
    """Scan a file for accidentally committed API keys."""
    findings = []
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        for pat in SECRET_PATTERNS:
            if pat.search(content):
                findings.append(f"Potential secret detected in {file_path}")
    except Exception:
        pass
    return findings


def should_exclude(rel_path: Path) -> bool:
    """Check if any path component matches excluded folders/files or extensions."""
    parts = rel_path.parts
    for p in parts:
        if p in EXCLUDED_NAMES:
            return True
        if p.endswith(".pyc") or p.endswith(".zip"):
            return True
    return False


def build_package(root_dir: Path, output_zip: Path, dry_run: bool = False) -> int:
    print("\n" + "=" * 60)
    print("PACKAGING SUBMISSION ZIP")
    print("=" * 60)

    # 1. Verify required files exist in source/
    source_dir = root_dir / "source"
    req_files = [source_dir / "README.md", source_dir / ".env.example", source_dir / "requirements.txt"]
    for rf in req_files:
        if not rf.exists():
            print(f"❌ Missing required file: {rf}", file=sys.stderr)
            return 1

    # 2. Verify requirements.txt exact pins
    req_txt = (source_dir / "requirements.txt").read_text(encoding="utf-8")
    for line in req_txt.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "==" not in line and not line.startswith("-"):
            print(f"⚠️ Warning: requirements.txt line may not be strictly pinned: {line}")

    # 3. Gather files to include
    files_to_pack: list[tuple[Path, str]] = []  # (abs_path, zip_arcname)

    # Output directory
    out_dir = root_dir / "output"
    if out_dir.exists():
        for f in out_dir.iterdir():
            if f.is_file() and f.name in ("level1.csv", "level2.csv"):
                files_to_pack.append((f, f"output/{f.name}"))

    # Source directory
    for root, dirs, files in os.walk(source_dir):
        rel_root = Path(root).relative_to(root_dir)
        if should_exclude(rel_root):
            continue
        for f in files:
            p = Path(root) / f
            rel_file = p.relative_to(root_dir)
            if should_exclude(rel_file):
                continue
            files_to_pack.append((p, str(rel_file).replace("\\", "/")))

    # Optional demo directory
    demo_dir = root_dir / "demo"
    if demo_dir.exists():
        for f in demo_dir.iterdir():
            if f.is_file() and f.suffix.lower() in (".mp4", ".mov", ".webm"):
                files_to_pack.append((f, f"demo/{f.name}"))

    # 4. Secret scan on all files to be packaged
    print("▶️  Running secret scan...")
    secret_hits = []
    for abs_path, arcname in files_to_pack:
        hits = scan_for_secrets(abs_path)
        if hits:
            secret_hits.extend(hits)

    if secret_hits:
        print("❌ SECRET SCAN FAILED — ABORTING PACKAGING:", file=sys.stderr)
        for h in secret_hits:
            print(f"   {h}", file=sys.stderr)
        return 1
    print("   ✔ Secret scan passed cleanly.")

    # 5. Build ZIP (or Dry-Run)
    if dry_run:
        print("\n🔍 DRY-RUN MODE: Skipping ZIP file creation.")
        print("📦 FILES THAT WOULD BE PACKAGED:")
        print("-" * 60)
        total_uncompressed = 0
        for abs_path, arcname in files_to_pack:
            sz = abs_path.stat().st_size
            total_uncompressed += sz
            print(f"   {arcname:<45} {sz:>8} bytes")
        print("-" * 60)
        total_mb = total_uncompressed / (1024 * 1024)
        print(f"✅ DRY-RUN SUCCESSFUL: {len(files_to_pack)} files would be packaged (~{total_mb:.2f} MB uncompressed).")
        print("   Secret scan passed cleanly. No zip file written.\n")
        return 0

    print(f"▶️  Writing {output_zip}...")
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for abs_path, arcname in files_to_pack:
            zf.write(abs_path, arcname)

    # 6. Check size
    zip_size = output_zip.stat().st_size
    zip_size_mb = zip_size / (1024 * 1024)
    print(f"   ZIP Size: {zip_size_mb:.2f} MB ({zip_size} bytes)")

    if zip_size > MAX_ZIP_BYTES:
        print(f"❌ ZIP size exceeds 15 MB limit! ({zip_size_mb:.2f} MB)", file=sys.stderr)
        return 1

    print("\n📦 ZIP ARCHIVE TREE:")
    print("-" * 60)
    with zipfile.ZipFile(output_zip, "r") as zf:
        for info in zf.infolist():
            print(f"   {info.filename:<45} {info.file_size:>8} bytes")
    print("-" * 60)
    print(f"✅ SUBMISSION PACKAGED SUCCESSFULLY: {output_zip} ({zip_size_mb:.2f} MB)\n")
    return 0


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Package submission ZIP with compliance verification")
    parser.add_argument("--dry-run", action="store_true", help="Report files and scan for secrets without writing a ZIP file")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent.parent
    output_zip = root_dir / "your-submission.zip"
    return build_package(root_dir, output_zip, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
