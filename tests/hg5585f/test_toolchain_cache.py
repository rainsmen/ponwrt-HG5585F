import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / 'scripts/toolchain-cache.py'
spec = importlib.util.spec_from_file_location('toolchain_cache', SOURCE)
cache = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cache)


class ToolchainCacheTests(unittest.TestCase):
    def test_manifest_rejects_wrong_key_and_path(self):
        key = 'hg5585f-toolchain-v1-' + 'a' * 64
        good = {'key': key, 'parts': [{'name': key + '.tar.zst.part000', 'sha256': 'b' * 64}]}
        cache.validate_manifest(good, key)
        with self.assertRaises(ValueError):
            cache.validate_manifest(good, 'other')
        good['parts'][0]['name'] = '../outside'
        with self.assertRaises(ValueError):
            cache.validate_manifest(good, key)

    def test_key_changes_for_config_and_patch(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            subprocess.run(['git', 'init', '-q'], check=True)
            Path('tools').mkdir()
            Path('tools/test.patch').write_text('first')
            Path('.config').write_text('CONFIG_TEST=y\n')
            subprocess.run(['git', 'add', 'tools'], check=True)
            def key():
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    cache.fingerprint()
                return out.getvalue()
            a = key()
            self.assertEqual(a, key())
            Path('tools/test.patch').write_text('second')
            b = key()
            self.assertNotEqual(a, b)
            Path('.config').write_text('CONFIG_TEST=n\n')
            self.assertNotEqual(b, key())

    def test_fresh_checkout_reproduces_openwrt_mtime_hash(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            subprocess.run(['git', 'init', '-q'], check=True)
            Path('tools/example').mkdir(parents=True)
            source = Path('tools/example/Makefile')
            source.write_text('test')
            subprocess.run(['git', 'add', 'tools'], check=True)
            def inputs():
                return subprocess.check_output(['find', 'tools', '-type', 'f', '-printf', '%p%T@\n'])
            cache.normalize()
            original = inputs()
            os.utime(source, None)
            self.assertNotEqual(original, inputs())
            cache.normalize()
            self.assertEqual(original, inputs())

    def test_release_roundtrip_and_checksum_rejection(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            remote = Path(temp) / 'remote'
            remote.mkdir()
            for name in ('staging_dir/host', 'staging_dir/toolchain-test',
                         'build_dir/host', 'build_dir/toolchain-test'):
                Path(name).mkdir(parents=True)
                (Path(name) / 'stamp').write_text(name)
            executable = Path('staging_dir/host/compiler')
            executable.write_text('#!/bin/sh\nexit 0\n')
            executable.chmod(0o755)
            Path('staging_dir/host/compiler-link').symlink_to('compiler')
            key = 'hg5585f-toolchain-v1-' + 'a' * 64
            uploaded = []
            def gh(*args, **kwargs):
                if args[1:3] == ('release', 'upload'):
                    p = Path(args[4])
                    shutil.copy2(p, remote / p.name)
                    uploaded.append(p.name)
                elif args[1:3] == ('release', 'download'):
                    pattern = args[args.index('--pattern') + 1]
                    dest = Path(args[args.index('--dir') + 1])
                    for p in remote.glob(pattern):
                        shutil.copy2(p, dest / p.name)
                return subprocess.CompletedProcess(args, 0, '{}')
            with patch.object(cache, 'run', gh), patch.object(cache, 'release_exists', return_value=False), patch.dict(os.environ, GITHUB_SHA='test'):
                cache.save(key, 'owner/repo')
                self.assertEqual(uploaded[-1], key + '.json')
                shutil.rmtree('staging_dir')
                shutil.rmtree('build_dir')
                cache.restore(key, 'owner/repo')
                self.assertEqual(Path('build_dir/toolchain-test/stamp').read_text(), 'build_dir/toolchain-test')
                self.assertTrue(executable.stat().st_mode & 0o111)
                self.assertEqual(Path('staging_dir/host/compiler-link').readlink(), Path('compiler'))
                part = next(remote.glob('*.part*'))
                part.write_bytes(b'corrupt')
                shutil.rmtree('staging_dir')
                shutil.rmtree('build_dir')
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    cache.restore(key, 'owner/repo')
                self.assertFalse(Path('staging_dir').exists())
