"""Record exact tested source hashes and Git revision, when available."""
import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'my-project' / 'evidence' / 'revision_manifest.json'
FILES = [
    'my-project/src/app.py',
    'my-project/tests/test_b05.py',
    'my-project/scripts/demo.py',
    'my-project/scripts/restart_demo.py',
    'my-project/scripts/benchmark.py',
    '.github/workflows/ci.yml',
]


def git_revision():
    if os.environ.get('GITHUB_SHA'):
        return os.environ['GITHUB_SHA'], 'GitHub Actions environment'
    try:
        r = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                           text=True, capture_output=True, timeout=3)
        if r.returncode == 0:
            return r.stdout.strip(), 'local Git HEAD (check for uncommitted changes)'
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None, 'not available in local extracted copy'


def main():
    revision, source = git_revision()
    result = {
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'git_commit': revision, 'git_revision_source': source,
        'python': platform.python_version(),
        'platform': platform.platform(),
        'file_sha256': {
            filename: hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
            for filename in FILES
        },
        'note': 'File hashes identify the local tested source; GitHub hosted CI is not asserted.'
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + '\n')
    print('Revision manifest:', OUTPUT)
    print('Git commit:', revision or 'not available')
    for name, digest in result['file_sha256'].items():
        print(digest[:16], name)


if __name__ == '__main__':
    main()
