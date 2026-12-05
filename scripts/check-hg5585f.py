#!/usr/bin/env python3
"""Reject unexpected profiles, unlocked feeds and incomplete firmware output."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

PROFILES = {'fiberhome_hg5585f-ct', 'fiberhome_hg5585f-cu'}

def check_config(path):
    text = Path(path).read_text()
    selected = set(re.findall(r'^CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_(.+)=y$', text, re.M))
    if selected != PROFILES or 'CONFIG_TARGET_ALL_PROFILES=y' in text:
        raise ValueError(f'Expected CT/CU only, got {sorted(selected)}')
    other = re.findall(r'^CONFIG_TARGET_DEVICE_(?!airoha_an7581_DEVICE_)(.+)=y$', text, re.M)
    if other:
        raise ValueError(f'Unexpected target: {other}')

def tree_digest(directory):
    directory = Path(directory)
    digest = hashlib.sha256()
    for p in sorted(directory.rglob('*')):
        rel = p.relative_to(directory)
        if '.git' in rel.parts or p.is_dir():
            continue
        kind = 'link' if p.is_symlink() else ('exec' if p.stat().st_mode & 0o111 else 'file')
        data = p.readlink().as_posix().encode() if p.is_symlink() else p.read_bytes()
        digest.update(str(rel).encode() + b'\0' + kind.encode() + b'\0' + hashlib.sha256(data).digest())
    return digest.hexdigest()

def check_theme():
    expected = json.loads(Path('configs/external-sources.json').read_text())['footstrap']['tree_sha256']
    path = Path('package/luci-theme-footstrap')
    if not path.is_dir() or tree_digest(path) != expected:
        raise ValueError('Footstrap contents differ from the locked source; use a clean generated package directory')

def check_feeds():
    for line in Path('feeds.conf.default').read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        kind, name, source = line.split()
        if kind != 'src-git' or not re.fullmatch(r'https://[^ ]+\^[0-9a-f]{40}', source):
            raise ValueError(f'Unlocked feed: {name}')
        revision = source.rsplit('^', 1)[1]
        actual = subprocess.check_output(['git', '-C', f'feeds/{name}', 'rev-parse', 'HEAD'], text=True).strip()
        if actual != revision:
            raise ValueError(f'Feed {name}: expected {revision}, got {actual}')

def collect(source, output):
    source, output = Path(source), Path(output)
    images = sorted(source.glob('*.itb'))
    expected = []
    for profile in sorted(PROFILES):
        for kind in ('sysupgrade', 'recovery'):
            matches = [p for p in images if p.name.endswith(f'-{profile}-'+('squashfs' if kind == 'sysupgrade' else 'initramfs')+f'-{kind}.itb')]
            if len(matches) != 1 or matches[0].stat().st_size == 0:
                raise ValueError(f'Expected one nonempty {profile} {kind} image')
            expected.extend(matches)
    if set(images) != set(expected):
        raise ValueError('Unexpected hardware image in output directory')
    if output.exists() and any(output.iterdir()):
        raise ValueError('Output directory must be empty')
    output.mkdir(parents=True, exist_ok=True)
    for image in expected:
        shutil.copy2(image, output / image.name)
    manifest = {'repository': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                'feeds': Path('feeds.conf.default').read_text(),
                'external_sources': json.loads(Path('configs/external-sources.json').read_text()),
                'config_sha256': hashlib.sha256(Path('.config').read_bytes()).hexdigest(),
                'patches': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path('patches').glob('*.patch'))}}
    (output / 'source-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    shutil.copy2('.config', output / 'build.config')
    (output / 'sha256sums').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in sorted(output.iterdir())))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config')
    parser.add_argument('--feeds', action='store_true')
    parser.add_argument('--theme', action='store_true')
    parser.add_argument('--collect')
    parser.add_argument('--output', default='output')
    args = parser.parse_args()
    if args.config: check_config(args.config)
    if args.feeds: check_feeds()
    if args.theme: check_theme()
    if args.collect:
        check_feeds()
        check_theme()
        collect(args.collect, args.output)
