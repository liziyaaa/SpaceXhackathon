"""Check the public handoff and run each Django test suite in a fresh process."""
import argparse
import json
import posixpath
import re
import struct
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'\[[^\]\n]*\]\((?:<([^>\n]+)>|([^\s)]+))(?:\s+"[^"]*")?\)')
PRIVATE = re.compile(
    r'-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----|'
    r'\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{25,}|'
    r'\bBearer\s+[a-z0-9_-]{43}\b|https?://[^/\s]+/take/#[a-z0-9_-]{20,}|'
    r'\b[A-Z]:[\\/]Users[\\/][^<>\s/\\]+[\\/]', re.I)


def worktree():
    raw = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others',
                                   '--exclude-standard'], cwd=ROOT)
    files = set()
    for item in raw.decode('utf-8').split('\0'):
        p = ROOT / item
        if item and p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(ROOT):
            files.add(item)
    return files


def check_docs():
    files = worktree()
    targets = files | {d.as_posix() for f in files for d in Path(f).parents}
    errors = []
    links = examples = 0
    docs = sorted(f for f in files if f.lower().endswith('.md'))
    for name in ['README.md', 'AGENTS.md', 'CONTRIBUTING.md', 'docs/README.md']:
        if name not in files:
            errors.append(f'Missing guide: {name}')
    for name in docs:
        fence = None
        for n, line in enumerate((ROOT / name).read_text(encoding='utf-8-sig').splitlines(), 1):
            loc = f'{name}:{n}'
            if PRIVATE.search(line):
                errors.append(f'{loc}: check private data')
            block = re.match(r'^\s*(`{3,}|~{3,})(.*)$', line)
            if fence:
                if block and block[1].startswith(fence) and not block[2].strip():
                    if lang in ('json', 'jsonl'):
                        try:
                            for row in (['\n'.join(body)] if lang == 'json' else body):
                                json.loads(row)
                                examples += 1
                        except ValueError:
                            errors.append(f'{start}: invalid {lang} example')
                    fence = None
                else:
                    body.append(line)
                continue
            if block:
                fence, lang, start, body = block[1], block[2].strip(), loc, []
                continue
            for match in LINK.finditer(re.sub(r'`[^`]*`', '', line)):
                url = urlsplit(match[1] or match[2])
                if url.scheme in ('http', 'https', 'mailto') or not url.path:
                    continue
                path = unquote(url.path)
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
                links += 1
                if url.scheme or url.netloc or target not in targets:
                    errors.append(f'{loc}: check relative link and case')
        if fence:
            errors.append(f'{start}: unclosed code fence')
    for stem in ('frame', 'single', 'portrait', 'solo'):
        name = f'server/public/{stem}.png'
        if name not in files:
            errors.append(f'Missing template: {name}')
            continue
        with (ROOT / name).open('rb') as src:
            header = src.read(24)
        size = (2800, 2100) if stem in ('frame', 'single') else (2160, 3440)
        if not header.startswith(b'\x89PNG\r\n\x1a\n') or header[16:] != struct.pack('>II', *size):
            errors.append(f'{name}: expected {size} PNG')
    for err in errors:
        print(err, file=sys.stderr)
    print(f'{len(docs)} Markdown files, {links} local links, {examples} JSON samples, '
          f'4 templates, {len(errors)} errors', flush=True)
    return not errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--docs-only', action='store_true', help='skip the three isolated test suites')
    args = parser.parse_args()
    if not check_docs():
        return 1
    if not args.docs_only:
        for suite in ['check_devices.py', 'check_live.py', 'test_demo.py']:
            print(f'Running {suite}', flush=True)
            result = subprocess.run([sys.executable, '-B', f'server/{suite}', '-v'], cwd=ROOT)
            if result.returncode:
                return result.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
