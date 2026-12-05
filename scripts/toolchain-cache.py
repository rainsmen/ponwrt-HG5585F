#!/usr/bin/env python3
"""Exact-key, checksummed toolchain backups in this repository's cache Release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

TAG = 'toolchain-cache'
ROOTS = ('staging_dir/host', 'staging_dir/toolchain-*',
         'build_dir/host', 'build_dir/toolchain-*')
INPUTS = ('tools', 'toolchain', 'include', 'scripts', 'config',
          'target/linux/airoha', 'target/linux/generic', 'Makefile', 'rules.mk')


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def normalize():
    # OpenWrt includes source mtimes in prepare-stamp hashes. A fresh checkout
    # must reproduce those hashes; content changes still change our cache key.
    files = subprocess.check_output(['git', 'ls-files', '-z', '--', *INPUTS]).split(b'\0')
    directories = set()
    for name in (n for n in files if n):
        p = Path(os.fsdecode(name))
        os.utime(p, (946684800, 946684800), follow_symlinks=False)
        directories.update(parent for parent in p.parents if parent != Path('.'))
    for p in sorted(directories, key=lambda p: len(p.parts), reverse=True):
        os.utime(p, (946684800, 946684800), follow_symlinks=False)


def fingerprint():
    digest = hashlib.sha256()
    files = subprocess.check_output(['git', 'ls-files', '-z', '--', *INPUTS]).split(b'\0')
    for name in sorted(n for n in files if n):
        p = Path(os.fsdecode(name))
        data = os.fsencode(p.readlink()) if p.is_symlink() else p.read_bytes()
        digest.update(name + b'\0' + hashlib.sha256(data).digest())
    digest.update(Path('.config').read_bytes())
    digest.update(Path('/etc/os-release').read_bytes())
    digest.update(str(Path.cwd().resolve()).encode())
    digest.update(subprocess.check_output(['gcc', '--version']))
    digest.update(os.uname().machine.encode())
    print('hg5585f-toolchain-v1-' + digest.hexdigest())


def roots():
    paths = sorted(p for pattern in ROOTS for p in Path('.').glob(pattern))
    if not all(any(p.as_posix().startswith(prefix) for p in paths) for prefix in
               ('staging_dir/host', 'staging_dir/toolchain-', 'build_dir/host', 'build_dir/toolchain-')):
        raise ValueError('Incomplete toolchain cache directories')
    return paths


def validate_manifest(data, key):
    if data['key'] != key or not data['parts']:
        raise ValueError('Cache key mismatch or empty manifest')
    for index, part in enumerate(data['parts']):
        if part['name'] != f'{key}.tar.zst.part{index:03d}' or not re.fullmatch('[0-9a-f]{64}', part['sha256']):
            raise ValueError('Invalid cache part')


def restore(key, repository):
    with tempfile.TemporaryDirectory(prefix='hg5585-cache-') as tmp:
        dest = Path(tmp)
        manifest = f'{key}.json'
        run('gh', 'release', 'download', TAG, '--repo', repository,
            '--pattern', manifest, '--dir', tmp)
        data = json.loads((dest / manifest).read_text())
        validate_manifest(data, key)
        run('gh', 'release', 'download', TAG, '--repo', repository,
            '--pattern', f'{key}.tar.zst.part*', '--dir', tmp)
        for part in data['parts']:
            if sha(dest / part['name']) != part['sha256']:
                raise ValueError('Toolchain cache checksum mismatch')
        proc = subprocess.Popen(['tar', '--zstd', '-xf', '-'], stdin=subprocess.PIPE)
        try:
            with proc.stdin:
                for part in data['parts']:
                    with (dest / part['name']).open('rb') as src:
                        while block := src.read(1024 * 1024):
                            proc.stdin.write(block)
        finally:
            result = proc.wait()
        if result:
            raise RuntimeError('Toolchain cache extraction failed')
    roots()
    print('Restored verified Release cache:', key)


def save(key, repository):
    asset = f'{key}.json'
    result = run('gh', 'api', f'repos/{repository}/releases/tags/{TAG}',
                 capture_output=True, text=True) if release_exists(repository) else None
    if result and any(a['name'] == asset for a in json.loads(result.stdout)['assets']):
        print('Exact Release cache already exists:', key)
        return
    if not result:
        run('gh', 'release', 'create', TAG, '--repo', repository, '--target', os.environ['GITHUB_SHA'],
            '--title', 'HG5585F toolchain cache', '--prerelease', '--latest=false',
            '--notes', 'Build cache only, not firmware. Exact source/configuration keys and SHA256-verified parts. Created by the HG5585F CT/CU workflow.')
    with tempfile.TemporaryDirectory(prefix='hg5585-cache-') as tmp:
        prefix = str(Path(tmp) / f'{key}.tar.zst.part')
        tar = subprocess.Popen(['tar', '-I', 'zstd -T2 -3', '-cf', '-', *map(str, roots())], stdout=subprocess.PIPE)
        split = subprocess.run(['split', '-b', '1800M', '-d', '-a', '3', '-', prefix], stdin=tar.stdout)
        tar.stdout.close()
        if tar.wait() or split.returncode:
            raise RuntimeError('Toolchain cache packing failed')
        parts = sorted(Path(tmp).glob('*.part*'))
        data = {'key': key, 'source_commit': os.environ['GITHUB_SHA'],
                'parts': [{'name': p.name, 'sha256': sha(p)} for p in parts]}
        validate_manifest(data, key)
        manifest = Path(tmp) / asset
        manifest.write_text(json.dumps(data, indent=2) + '\n')
        for part in parts:
            run('gh', 'release', 'upload', TAG, str(part), '--repo', repository, '--clobber')
        # Manifest last: interrupted uploads cannot look complete.
        run('gh', 'release', 'upload', TAG, str(manifest), '--repo', repository, '--clobber')


def release_exists(repository):
    return subprocess.run(['gh', 'release', 'view', TAG, '--repo', repository],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('key', 'normalize', 'restore', 'save'))
    parser.add_argument('--key')
    args = parser.parse_args()
    if args.operation == 'key':
        fingerprint()
    elif args.operation == 'normalize':
        normalize()
    else:
        if not args.key or not re.fullmatch(r'hg5585f-toolchain-v1-[0-9a-f]{64}', args.key):
            parser.error('A valid exact cache key is required')
        globals()[args.operation](args.key, os.environ['GITHUB_REPOSITORY'])
