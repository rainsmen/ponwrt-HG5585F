import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
from unittest import mock
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / 'package/firmware/airoha-en7581-mt7916-npu-firmware'

def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

class FirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verifier = module(FW / 'tools/verify_npu_firmware.py', 'verify_npu_firmware')
        cls.length_guard = module(FW / 'tools/tdma_length_guard.py', 'tdma_length_guard')
        cls.pipeline_order = module(FW / 'tools/pipeline_order.py', 'pipeline_order')
        cls.enqueue_lock = module(FW / 'tools/tdma_enqueue_lock.py', 'tdma_enqueue_lock')
        cls.stock_path = FW / 'files/en7581_MT7916_npu_rv32.bin'
        cls.data_path = FW / 'files/en7581_MT7916_npu_data.bin'
        cls.stock = cls.stock_path.read_bytes()
        cls.data = cls.data_path.read_bytes()
        cls.guarded = cls.enqueue_lock.serialize_enqueue(
            cls.pipeline_order.fix_order(cls.length_guard.guard(cls.stock))
        )

    def test_three_guard_pipeline_and_pinned_hashes(self):
        self.verifier.verify_firmware(self.stock_path, self.data_path)
        self.assertEqual(len(self.guarded), self.verifier.GUARDED_SIZE)
        self.assertEqual(hashlib.sha256(self.guarded).hexdigest(), self.verifier.GUARDED_SHA256)
        with tempfile.TemporaryDirectory() as d:
            guarded_path = Path(d) / 'en7581_MT7916_npu_rv32.bin'
            with contextlib.redirect_stdout(io.StringIO()):
                guarded_path.write_bytes(self.guarded)
            self.verifier.verify_firmware(self.stock_path, self.data_path, guarded_path)

    def test_corruption_any_region(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bad_stock = root / 'stock.bin'
            bad_data = root / 'data.bin'
            bad_guarded = root / 'guarded.bin'

            stock_mut = bytearray(self.stock); stock_mut[0x100] ^= 1
            bad_stock.write_bytes(stock_mut)
            with self.assertRaises(ValueError):
                self.verifier.verify_firmware(bad_stock, self.data_path)

            data_mut = bytearray(self.data); data_mut[0x100] ^= 1
            bad_data.write_bytes(data_mut)
            with self.assertRaises(ValueError):
                self.verifier.verify_firmware(self.stock_path, bad_data)

            for offset in [0x100, 0x5b50, 0x5bfa, 0x7ff8, 0x8dbe, 0xa8e6, 0x18000, 0x3f018, len(self.guarded) - 1]:
                with self.subTest(offset=offset):
                    mut = bytearray(self.guarded); mut[offset] ^= 1
                    bad_guarded.write_bytes(mut)
                    with self.assertRaises(ValueError):
                        self.verifier.verify_firmware(self.stock_path, self.data_path, bad_guarded)

    def test_python_optimized_still_rejects(self):
        with tempfile.TemporaryDirectory() as d:
            bad = bytearray(self.guarded); bad[0x3f018:0x3f01c] = bytes(4)
            bad_path = Path(d) / 'bad.bin'; bad_path.write_bytes(bad)
            result = subprocess.run(
                [sys.executable, '-O', str(FW / 'tools/verify_npu_firmware.py'),
                 '--stock', str(self.stock_path), '--data', str(self.data_path), '--guarded', str(bad_path)],
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)

class BuildTests(unittest.TestCase):
    def setUp(self): self.check = module(ROOT/'scripts/check-hg5585f.py', 'check')

    def test_profiles(self):
        self.check.check_config(ROOT/'configs/an7581.config')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config'
            p.write_text((ROOT/'configs/an7581.config').read_text()+'\nCONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_znxt_zn504xg-d=y\n')
            with self.assertRaises(ValueError): self.check.check_config(p)

    def test_missing_or_extra_images(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaises(ValueError): self.check.collect(p,p/'out')
            for model in ['ct','cu']:
                for kind in ['recovery','sysupgrade']:
                    (p/('ponwrt-airoha-an7581-fiberhome_hg5585f-'+model+'-'+('squashfs' if kind == 'sysupgrade' else 'initramfs')+'-'+kind+'.itb')).write_bytes(b'image')
            (p/'other-device-sysupgrade.itb').write_bytes(b'image')
            with self.assertRaises(ValueError): self.check.collect(p,p/'out')

    def test_successful_collection_with_real_image_names(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'images';source.mkdir();(root/'configs').mkdir()
            (root/'patches').mkdir();(root/'.config').write_text('config fixture')
            (root/'feeds.conf.default').write_text('feed fixture')
            (root/'configs/external-sources.json').write_text('{}')
            for model in ['ct','cu']:
                for filesystem,kind in [('squashfs','sysupgrade'),('initramfs','recovery')]:
                    (source/f'ponwrt-airoha-an7581-fiberhome_hg5585f-{model}-{filesystem}-{kind}.itb').write_bytes(b'image')
            previous=Path.cwd()
            try:
                os.chdir(root)
                with mock.patch.object(self.check.subprocess,'check_output',return_value='a'*40):
                    self.check.collect(source,root/'out')
            finally: os.chdir(previous)
            self.assertEqual(len(list((root/'out').glob('*.itb'))),4)
            self.assertEqual(len((root/'out/sha256sums').read_text().splitlines()),6)

    def test_required_patch_idempotency_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);subprocess.run(['git','init','-q',str(p)],check=True)
            (p/'example').write_text('old\n')
            patch=p/'fix.patch';patch.write_text('--- a/example\n+++ b/example\n@@ -1 +1 @@\n-old\n+new\n')
            cmd=['bash',str(ROOT/'scripts/apply-required-patch.sh'),str(p),str(patch)]
            for _ in range(2): subprocess.run(cmd,check=True,capture_output=True)
            self.assertEqual((p/'example').read_text(),'new\n')
            (p/'example').write_text('conflict\n')
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)

            s=Path(d)/'stacked';s.mkdir();subprocess.run(['git','init','-q',str(s)],check=True)
            (s/'example').write_text('old\n')
            p1=Path(d)/'p1.patch';p1.write_text('--- a/example\n+++ b/example\n@@ -1 +1 @@\n-old\n+mid\n')
            p2=Path(d)/'p2.patch';p2.write_text('--- a/example\n+++ b/example\n@@ -1 +1 @@\n-mid\n+new\n')
            scmd=['bash',str(ROOT/'scripts/apply-required-patch.sh'),str(s),str(p1),str(p2)]
            for _ in range(2): subprocess.run(scmd,check=True,capture_output=True)
            self.assertEqual((s/'example').read_text(),'new\n')
            (s/'example').write_text('conflict\n')
            self.assertNotEqual(subprocess.run(scmd,capture_output=True).returncode,0)
            self.assertEqual((s/'example').read_text(),'conflict\n')

class BackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uci = os.environ.get('HG5585_TEST_UCI') or shutil.which('uci')
        if not cls.uci: raise unittest.SkipTest('Set HG5585_TEST_UCI to a real UCI executable for backup integration tests')

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        for name in ['etc/config','var/lock','usr/libexec','usr/sbin','bin']:(self.root/name).mkdir(parents=True)
        for name in ['usr/libexec/fiberhome-pon-backup.sh','usr/sbin/backup-fiberhome-pon.sh','usr/sbin/restore-fiberhome-pon.sh']:
            text=(ROOT/'files'/name).read_text()
            for prefix in ['/etc','/var/lock','/usr/libexec']: text=text.replace(prefix,str(self.root)+prefix)
            (self.root/name).write_text(text)
        os.symlink(self.uci,self.root/'bin/uci')
        service=self.root/'usr/libexec/airoha-pon-debug';service.write_text('#!/bin/sh\nexit 0\n');service.chmod(0o755)
        self.env=dict(os.environ,PATH=str(self.root/'bin')+':'+os.environ['PATH'])
        self.config=self.root/'etc/config/pon';self.backup=self.root/'etc/fiberhome_pon_backup.uci'
        self.config.write_text("config xpon 'custom_line'\n option device 'pon0'\nconfig oam 'custom_auth'\n option line 'custom_line'\n option loid ''\n")

    def run_script(self,name,*args):
        return subprocess.run(['sh',str(self.root/'usr/sbin'/name),*args],env=self.env,capture_output=True,text=True)

    def backup_ok(self):
        result=self.run_script('backup-fiberhome-pon.sh');self.assertEqual(result.returncode,0,result.stderr)

    def test_empty_or_malformed_cannot_replace_backup(self):
        self.backup_ok();old=self.backup.read_bytes()
        for invalid in ['', '   \n', 'config "unterminated', "config unrelated 'foo'\n"]:
            self.config.write_text(invalid)
            self.assertNotEqual(self.run_script('backup-fiberhome-pon.sh').returncode,0)
            self.assertEqual(self.backup.read_bytes(),old)

    def test_restore_checksum_and_permissions(self):
        self.backup_ok();expected=self.config.read_bytes();self.config.write_text('')
        result=self.run_script('restore-fiberhome-pon.sh','--no-restart')
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(self.config.read_bytes(),expected)
        self.assertEqual(self.backup.stat().st_mode & 0o777,0o600)
        self.backup.write_bytes(expected+b'# corrupted\n')
        self.assertNotEqual(self.run_script('restore-fiberhome-pon.sh','--no-restart').returncode,0)
        self.assertEqual(self.config.read_bytes(),expected)

    def test_previous_generation_and_restart_failure(self):
        self.backup_ok();old=self.backup.read_bytes();self.config.write_text(self.config.read_text()+"# generation 2\n")
        self.backup_ok();self.assertEqual(Path(str(self.backup)+'.previous').read_bytes(),old)
        service=self.root/'usr/libexec/airoha-pon-debug';service.write_text('#!/bin/sh\nexit 1\n')
        result=self.run_script('restore-fiberhome-pon.sh');self.assertNotEqual(result.returncode,0)
        self.assertIn('restart failed',result.stderr)

    def test_copy_failure_preserves_backup(self):
        self.backup_ok();old=self.backup.read_bytes()
        stub=self.root/'bin/cp';stub.write_text('#!/bin/sh\nexit 1\n');stub.chmod(0o755)
        self.assertNotEqual(self.run_script('backup-fiberhome-pon.sh').returncode,0)
        self.assertEqual(self.backup.read_bytes(),old)

    def test_startup_empty_config_restores(self):
        self.backup_ok();old=self.backup.read_bytes();self.config.write_text('')
        text=(ROOT/'files/etc/uci-defaults/99-custom-settings').read_text();a=text.index('if [ -r /usr/libexec/fiberhome-pon-backup.sh ]');b=text.index('\n# 10.',a);text=text[a:b]
        for prefix in ['/etc','/usr/libexec','/usr/sbin']:text=text.replace(prefix,str(self.root)+prefix)
        # Executables are invoked directly by the startup snippet.
        for p in (self.root/'usr/sbin').iterdir():p.chmod(0o755)
        result=subprocess.run(['sh','-c',text],env=self.env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(self.config.read_bytes(),old);self.assertEqual(self.backup.read_bytes(),old)

    def test_legacy_scripts_and_checksum_migrate_before_restore(self):
        self.backup_ok();old=self.backup.read_bytes()
        (self.root/'etc/fiberhome_pon_backup.sha256').unlink()
        (self.root/'etc/fiberhome_pon_info.txt').write_text('BACKUP_SHA256='+hashlib.sha256(old).hexdigest()+'\n')
        rom=self.root/'rom/usr/sbin';rom.mkdir(parents=True)
        for script in (self.root/'usr/sbin').iterdir():
            shutil.copy(script,rom/script.name)
            script.write_text('#!/bin/sh\nexit 77\n');script.chmod(0o755)
        self.config.write_text('')
        text=(ROOT/'files/etc/uci-defaults/99-custom-settings').read_text()
        a=text.index('for script in backup-fiberhome-pon.sh');b=text.index('\n# 10.',a)
        text=re.sub(r'/(?:rom/usr/sbin|etc|usr/libexec|usr/sbin)',lambda m:str(self.root)+m.group(),text[a:b])
        result=subprocess.run(['sh','-c',text],env=self.env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.config.read_bytes(),old,result.stderr)
        self.assertEqual((self.root/'etc/fiberhome_pon_backup.sha256').read_text().strip(),hashlib.sha256(old).hexdigest())
        self.assertNotIn('exit 77',(self.root/'usr/sbin/restore-fiberhome-pon.sh').read_text())


class UpgradeTests(unittest.TestCase):
    def test_empty_successful_lookup_is_rejected(self):
        source=(ROOT/'target/linux/airoha/an7581/base-files/lib/upgrade/platform.sh').read_text()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'ubi0_0').mkdir();(root/'ubi0_0/data_bytes').write_text('1024\n')
            source=source.replace('/sys/class/ubi',d)
            for missing in ['factory','ubootenv','ubootenv2']:
                script=source+f'''\nnand_find_ubi() {{ echo ubi0; }}
nand_find_volume() {{ [ "$2" = "{missing}" ] || echo ubi0_0; return 0; }}
airoha_require_ubi_layout factory
'''
                self.assertNotEqual(subprocess.run(['sh','-c',script],capture_output=True).returncode,0)

class DiagnosticsTests(unittest.TestCase):
    def test_acl_separates_sensitive_exports(self):
        acl=json.loads((ROOT/'files/usr/share/rpcd/acl.d/luci-app-pon.json').read_text())
        self.assertNotIn('/tmp/pon-debug-sensitive.tar.gz',str(acl['luci-app-pon']))
        self.assertNotIn('/usr/libexec/airoha-pon-debug log',str(acl['luci-app-pon']))
        self.assertIn('/tmp/pon-debug-sensitive.tar.gz',str(acl['luci-app-pon-sensitive']))

    def test_basic_bundle_excludes_sensitive_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for sub in ['tmp/airoha-pon-debug/capture','etc/config','etc/init.d','bin','lib']:(root/sub).mkdir(parents=True)
            (root/'etc/config/network').write_text("option password 'SENTINEL_PASSWORD'\n")
            (root/'tmp/airoha-pon-debug/capture/private.pcap').write_bytes(b'SENTINEL_PACKET')
            (root/'lib/functions.sh').write_text('config_load() { :; }; config_foreach() { :; }\n')
            service=root/'etc/init.d/airoha-pon-debug';service.write_text('#!/bin/sh\nexit 0\n');service.chmod(0o755)
            for name in ['sleep','apk','ip','bridge']:
                p=root/'bin'/name;p.write_text('#!/bin/sh\nexit 0\n');p.chmod(0o755)
            text=(ROOT/'files/usr/libexec/airoha-pon-debug').read_text()
            for prefix in ['/tmp','/etc','/sys','/lib/functions.sh']:text=text.replace(prefix,str(root)+prefix)
            helper=root/'helper';helper.write_text(text)
            result=subprocess.run(['sh',str(helper),'collect'],env=dict(os.environ,PATH=str(root/'bin')+':'+os.environ['PATH']),capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            archive=root/'tmp/pon-debug.tar.gz';self.assertEqual(archive.stat().st_mode & 0o777,0o600)
            with tarfile.open(archive) as tar:
                for item in tar:
                    if item.isfile():
                        data=tar.extractfile(item).read();self.assertNotIn(b'SENTINEL',data)
                    self.assertNotIn('/config/',item.name);self.assertNotIn('/pcap/',item.name)
            self.assertFalse((root/'tmp/airoha-pon-debug/collect.lock').exists())

if __name__ == '__main__':unittest.main()
