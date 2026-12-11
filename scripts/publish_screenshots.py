"""Publish real CI browser captures, not generated illustrations."""
import os
import shutil
import sys
from pathlib import Path

source = Path(sys.argv[1])
destination = Path("docs/images/screenshots")
destination.mkdir(parents=True, exist_ok=True)
images = (
    ("marketplace-dashboard.png", "Marketplace incident investigation"),
    ("support-dashboard.png", "Support Tickets incident investigation"),
    ("benchmark-dashboard.png", "Benchmark dashboard showing measured smoke-test results"),
)
for filename, _ in images:
    path = source / filename
    if not path.is_file() or path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n" or path.stat().st_size < 1000:
        raise SystemExit(f"Missing or invalid real screenshot: {filename}")
    shutil.copyfile(path, destination / filename)
readme = Path("README.md")
text = readme.read_text()
start, end = "<!-- verified-screenshots:start -->", "<!-- verified-screenshots:end -->"
run = os.environ.get("GITHUB_RUN_ID", "")
link = f" ([CI run](https://github.com/Programmercloud-cmd/Sentinel/actions/runs/{run}))" if run.isdigit() else ""
section = [start, "## Application screenshots", "",
           "Actual Chromium captures of seeded PostgreSQL smoke tests. The investigations use a deterministic test provider; independent AI review is not run in CI." + link, ""]
for filename, title in images:
    section += [f"### {title}", "", f"![{title}](docs/images/screenshots/{filename})", ""]
section += [end, ""]
block = "\n".join(section)
if start in text and end in text:
    text = text[:text.index(start)] + block + text[text.index(end)+len(end):].lstrip("\n")
else:
    marker = "## Quick start"
    if marker not in text:
        raise SystemExit("README insertion point missing.")
    text = text.replace(marker, block + "\n" + marker, 1)
readme.write_text(text)
