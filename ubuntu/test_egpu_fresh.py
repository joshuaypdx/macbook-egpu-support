"""Offline smoke tests for eGPU Lab fresh installer; no hardware modifications."""
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parent/'mbp132-egpu-v0.9.3-fresh-rc1.py'
spec=importlib.util.spec_from_file_location('egpu_fresh',SCRIPT)
lab=importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)

GRUB='''if [ "${next_entry}" ]; then
    set default="${next_entry}"
    set next_entry=
    save_env next_entry
fi
menuentry 'Ubuntu' --class ubuntu $menuentry_id_option 'gnulinux-simple-abc' {
    recordfail
    load_video
    if [ x$grub_platform = xxen ]; then
      insmod xzio
    fi
    linux /boot/vmlinuz-7.0.0-43-generic root=UUID=example ro quiet splash crashkernel=1G
    initrd /boot/initrd.img-7.0.0-43-generic
}
submenu 'Advanced options for Ubuntu' {
 menuentry 'Ubuntu, with Linux 7.0.0-43-generic' {
    linux /boot/vmlinuz-7.0.0-43-generic root=UUID=example ro
    initrd /boot/initrd.img-7.0.0-43-generic
 }
}
'''


class OfflineSmoke(unittest.TestCase):
    def test_exact_module_source(self):
        self.assertEqual(hashlib.sha256(lab.C_SOURCE.encode()).hexdigest(),lab.C_SHA256)

    def test_ubuntu_grub_clone(self):
        entry=lab.make_grub_entry(GRUB)
        self.assertEqual(entry.count(lab.FLAG),1)
        self.assertEqual(entry.count('modprobe.blacklist=amdgpu'),1)
        self.assertIn('root=UUID=example',entry)
        self.assertIn('initrd /boot/initrd.img-7.0.0-43-generic',entry)
        self.assertLess(entry.index('chainloader'),entry.index('linux /boot'))
        self.assertEqual(len(lab.parse_menuentries(GRUB)),1)

    def test_generated_hook(self):
        entry=lab.make_grub_entry(GRUB)
        hook=lab.make_hook(entry)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'42_fresh';p.write_text(hook)
            syntax=subprocess.run(['sh','-n',str(p)],capture_output=True)
            generated=subprocess.run(['sh',str(p)],capture_output=True,text=True)
            self.assertEqual(syntax.returncode,0)
            self.assertEqual(generated.returncode,0)
            self.assertEqual(generated.stdout,entry)

    def test_unsafe_cloning_fails(self):
        with self.assertRaises(RuntimeError):
            lab.make_grub_entry(GRUB.replace('root=UUID=example','root=UUID=example modprobe.blacklist=amdgpu'))
        with self.assertRaises(RuntimeError):
            lab.make_grub_entry(GRUB.replace('7.0.0-43','7.0.0-44'))

    def test_boot_service_and_default(self):
        self.assertIn('Before=display-manager.service',lab.boot_service())
        self.assertIn('ConditionKernelCommandLine='+lab.FLAG,lab.boot_service())
        self.assertIn('GRUB_DEFAULT="'+lab.ID+'"',lab.grub_default())
        self.assertIn('GRUB_TIMEOUT=5',lab.grub_default())

if __name__=='__main__':unittest.main()
