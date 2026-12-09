"""Exercise boot staging and storage checks with disposable fixture files."""
import contextlib
import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / "mbp132-egpu"
loader = importlib.machinery.SourceFileLoader("egpu", str(script))
spec = importlib.util.spec_from_loader("egpu", loader)
egpu = importlib.util.module_from_spec(spec)
loader.exec_module(egpu)

MACBOOK_ENTRY = "2cd816ddf6ce4e6a9d5818cb58a8f278-7.3.8-300.fc45.x86_64"
MACBOOK_ARGS = ["root=UUID=00000000-0000-4000-8000-000000000001", "ro",
                "rootflags=subvol=root", "rhgb", "quiet"]
T1_ARGS = ["acpi_backlight=native", "mbp132_trial=alpha6",
           "firmware_class.path=/usr/lib/firmware/mbp132-alpha6"]


class BootFixture(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp)
        self.boot = self.root / "boot"
        grub = self.boot / "grub2"
        grub.mkdir(parents=True)
        (grub / "grub.cfg").write_text('set default="${saved_entry}"\n')
        self.entries = self.boot / "loader/entries"
        self.entries.mkdir(parents=True)
        self.efi = self.boot / "efi/EFI/mbp132-egpu/apple_set_os.efi"
        self.efi.parent.parent.mkdir(parents=True)
        self.menu = grub / "mbp132-egpu-alpha1.cfg"
        self.custom = grub / "custom.cfg"
        self.saved = "fedora-t1"
        self.env = {"saved_entry": self.saved}
        self.kernel = f"vmlinuz-{egpu.KERNEL}"
        self.image = f"initramfs-{egpu.KERNEL}-mbp132-alpha6.img"
        (self.boot / self.kernel).write_bytes(b"kernel")
        (self.boot / self.image).write_bytes(b"patched T1 image")
        self.args = ["root=UUID=abc", "rootflags=subvol=root", "ro", "acpi_backlight=native",
                     "mbp132_trial=alpha6", "firmware_class.path=/usr/lib/firmware/mbp132-alpha6"]
        self.entry = self.entries / f"{self.saved}.conf"
        self.entry.write_text(f"title Fedora T1\nlinux /{self.kernel}\ninitrd /{self.image}\n"
                              f"options {' '.join(self.args)}\n")
        efi_source = script.parent / "efi"
        self.enterContext(patch.multiple(egpu, BOOT=self.boot, ESP=self.boot / "efi", GRUB=grub,
                                         CUSTOM=self.custom, MENU=self.menu, EFI=self.efi, ASSETS=efi_source,
                                         STATE=self.root / "state/alpha1.json"))
        self.enterContext(patch.object(egpu, "env", side_effect=lambda: self.env.copy()))
        self.enterContext(patch.object(egpu, "setup_checks", return_value=("boot-uuid", "B007-1234")))
        self.enterContext(patch.object(egpu, "mount_uuid", side_effect=["boot-uuid", "B007-1234"]))
        self.enterContext(patch.object(egpu, "cmdline", return_value=self.args))
        self.enterContext(patch.object(egpu, "offline_clear"))
        self.run = self.enterContext(patch.object(egpu, "run", side_effect=self.command))

    def command(self, *args, **kwargs):
        if args[0] == "grub2-script-check":
            return real_run(*args, **kwargs)
        if args[0] == "modinfo":
            return str(egpu.MODULE_PATH) if "-n" in args else egpu.KERNEL
        if args[0] == "grub2-reboot":
            self.env["next_entry"] = args[1]
        elif args[0] == "grub2-editenv" and args[-2:] == ("unset", "next_entry"):
            self.env.pop("next_entry")
        else:
            raise AssertionError(f"Unexpected command: {args}")
        return ""

    def test_t1_entry_retained_and_rollback_preserves_custom_file(self):
        original = b"# local settings\n"
        self.custom.write_bytes(original)
        entry = self.entry.read_bytes()
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        state = egpu.load_state()
        self.assertEqual(state["phase"], "trial")
        self.assertEqual(self.env, {"saved_entry": self.saved, "next_entry": egpu.ENTRY})
        menu = self.menu.read_text()
        self.assertIn(f"initrd /{self.image}", menu)
        self.assertIn(" ".join(self.args), menu)
        self.assertIn("chainloader (${egpu_esp})/EFI/", menu)
        self.assertIn(egpu.FLAG, menu)
        with contextlib.redirect_stdout(None):
            egpu.rollback(state)
        self.assertEqual(self.env, {"saved_entry": self.saved})
        self.assertEqual(self.entry.read_bytes(), entry)
        self.assertEqual((self.boot / self.image).read_bytes(), b"patched T1 image")
        self.assertEqual(self.custom.read_bytes(), original)
        self.assertFalse(self.efi.exists())
        self.assertFalse(self.menu.exists())

    def test_standalone_stage_and_rollback_keep_native_boot_settings(self):
        self.physical_entry(False)
        original = {key: value for key, value in self.env.items()}
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        menu = self.menu.read_text()
        self.assertIn("Fedora with eGPU Support", menu)
        self.assertIn("Fedora recovery (Intel only)", menu)
        self.assertIn(" rhgb quiet ", menu)
        self.assertNotIn("timeout", menu)
        self.assertEqual(self.env, dict(original, next_entry=egpu.ENTRY))
        with contextlib.redirect_stdout(None):
            egpu.rollback(egpu.load_state())
        self.assertEqual(self.env, original)

    def test_refresh_and_restore_use_same_files_and_saved_selection(self):
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        self.env.pop("next_entry")
        state = egpu.load_state()
        boot = egpu.boot_entry(self.saved, self.env)
        old = egpu.render_menu("boot-uuid", "B007-1234", *boot, self.saved, grouped=False)
        self.menu.write_bytes(old)
        state["menu_sha"] = egpu.digest(old)
        state.pop("grouped_menu")
        egpu.save(state)
        original_efi = self.efi.read_bytes()
        original_custom = self.custom.read_bytes()
        for grouped in (True, False):
            with (patch.object(egpu, "mount_uuid", side_effect=["boot-uuid", "B007-1234"]),
                  contextlib.redirect_stdout(None)):
                egpu.refresh_menu(egpu.load_state(), grouped=grouped)
            self.assertEqual(self.env, {"saved_entry": self.saved})
            self.assertEqual(self.efi.read_bytes(), original_efi)
            self.assertEqual(self.custom.read_bytes(), original_custom)
            self.assertEqual(egpu.load_state()["grouped_menu"], grouped)
            self.assertEqual(b"Advanced Recovery Options" in self.menu.read_bytes(), grouped)
        self.assertEqual(self.menu.read_bytes(), old)

    def test_refresh_preserves_pending_boot(self):
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        before = self.menu.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "one-time GRUB boot"):
            egpu.refresh_menu(egpu.load_state())
        self.assertEqual(self.menu.read_bytes(), before)

    def test_pending_boot_is_untouched(self):
        self.env["next_entry"] = "t1-migration"
        with self.assertRaisesRegex(RuntimeError, "one-time GRUB boot"):
            egpu.prepare()
        self.assertEqual(self.env["next_entry"], "t1-migration")
        self.assertFalse(self.menu.exists())

    def test_permanent_startup_preserves_recovery_and_one_time_boots(self):
        original = b"# local settings\n"
        self.custom.write_bytes(original)
        entry = self.entry.read_bytes()
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        del self.env["next_entry"]
        state = egpu.load_state()
        state["success_boot"] = egpu.boot_id()
        self.args.extend(egpu.ARGS)
        with contextlib.redirect_stdout(None):
            egpu.make_permanent(state)
        permanent = egpu.permanent_selection(state)
        self.assertIn(b'-z "${boot_once}"', permanent)
        self.assertIn(b'"${default}" = "fedora-t1"', permanent)
        self.assertIn(b'"${saved_entry}" = "fedora-t1"', permanent)
        self.assertIn(b'-a "${egpu_files_ready}" = 1', permanent)
        self.assertIn(f'-f "(${{egpu_boot}})/{self.image}"'.encode(), permanent)
        self.assertIn(f'-f "(${{egpu_boot}})/grub2/{egpu.ENTRY}.cfg"'.encode(), permanent)
        self.assertNotIn(b'timeout', permanent)
        self.assertIn(permanent, self.custom.read_bytes())
        self.assertEqual(self.env, {"saved_entry": self.saved})
        self.assertEqual(entry, self.entry.read_bytes())
        with patch.object(egpu, "mount_uuid", side_effect=["boot-uuid", "B007-1234"]), contextlib.redirect_stdout(None):
            egpu.rollback(state)
        self.assertEqual(self.custom.read_bytes(), original)
        self.assertEqual(self.env, {"saved_entry": self.saved})
        self.assertEqual(entry, self.entry.read_bytes())

    def test_intel_recovery_is_a_separate_boot_with_the_original_t1_assets(self):
        self.args.extend(["module_blacklist=nouveau", "rd.driver.blacklist=radeon"])
        self.entry.write_text(f"title Fedora T1\nlinux /{self.kernel}\ninitrd /{self.image}\n"
                              f"options {' '.join(self.args)}\n")
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        primary, recovery = self.menu.read_text().split("menuentry 'Fedora recovery (Intel only)'")
        self.assertIn(f"--id {egpu.RECOVERY_ENTRY}", recovery)
        self.assertIn(f"initrd /{self.image}", recovery)
        self.assertIn(" ".join(self.args[:6]), recovery)
        self.assertIn("module_blacklist=nouveau,amdgpu", recovery)
        self.assertIn("rd.driver.blacklist=radeon,amdgpu", recovery)
        self.assertIn(egpu.RECOVERY_FLAG, recovery)
        self.assertNotIn(egpu.FLAG, recovery)
        self.assertNotIn("chainloader", recovery)
        self.assertIn("chainloader", primary)
        self.assertNotIn('timeout', recovery)
        self.assertIn(f'-f "(${{egpu_menu_disk}})/{self.image}"', primary)
        self.assertIn(f'-f "(${{egpu_menu_disk}})/loader/entries/{self.saved}.conf"', primary)

    def test_earlier_permanent_setup_can_be_rolled_back(self):
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        state = egpu.load_state()
        del state["boot_files"]
        del state["native_menu"]
        self.efi.write_bytes((script.parent / "efi/apple_set_os.efi").read_bytes())
        old_preference = (
            b"# BEGIN mbp132-egpu-alpha1 startup preference\n"
            b'if [ -z "${boot_once}" -a "${default}" = "fedora-t1"'
            b' -a "${saved_entry}" = "fedora-t1" ]; then\n'
            b'  set default="mbp132-egpu-alpha1"\n'
            b"  set timeout_style=menu\n  set timeout=5\nfi\n"
            b"# END mbp132-egpu-alpha1 startup preference\n"
        )
        with self.custom.open("ab") as file:
            file.write(b"\n" + old_preference)
        with contextlib.redirect_stdout(None):
            egpu.rollback(state)
        self.assertFalse(self.custom.exists())
        self.assertEqual(self.env, {"saved_entry": self.saved})

    def test_permanent_startup_requires_success_and_honors_pending_boot(self):
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        state = egpu.load_state()
        before = self.custom.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "successful eGPU test boot"):
            egpu.make_permanent(state)
        state["success_boot"] = egpu.boot_id()
        self.args.extend(egpu.ARGS)
        self.env["next_entry"] = "t1-update"
        with self.assertRaisesRegex(RuntimeError, "one-time GRUB boot"):
            egpu.make_permanent(state)
        self.assertEqual(self.custom.read_bytes(), before)
        self.assertEqual(self.env["next_entry"], "t1-update")

    def test_previous_saved_default_is_untouched(self):
        self.env["prev_saved_entry"] = "old-default"
        with self.assertRaisesRegex(RuntimeError, "previous default to restore"):
            egpu.prepare()
        self.assertEqual(self.env, {"saved_entry": self.saved, "prev_saved_entry": "old-default"})
        self.assertFalse(self.menu.exists())

    def test_stock_entry_can_be_used_without_t1(self):
        self.args[:] = self.args[:3]
        stock = f"initramfs-{egpu.KERNEL}.img"
        (self.boot / stock).write_bytes(b"stock Fedora image")
        self.entry.write_text(f"title Fedora\nlinux /{self.kernel}\ninitrd /{stock}\n"
                              f"options {' '.join(self.args)}\n")
        _, images, args = egpu.boot_entry(self.saved, {})
        self.assertEqual(images, [f"/{stock}"])
        self.assertEqual(args, self.args)

    def physical_entry(self, t1):
        entry_id = MACBOOK_ENTRY + ("-mbp132-alpha6" if t1 else "")
        title = (f"Fedora 45 - MacBook T1 Support ({egpu.KERNEL})" if t1 else
                 f"Fedora Linux ({egpu.KERNEL}) 45 (Workstation Edition)")
        image = self.image if t1 else f"initramfs-{egpu.KERNEL}.img"
        (self.boot / image).write_bytes(b"MacBook initramfs")
        options = " ".join([*MACBOOK_ARGS, "$tuned_params", *(T1_ARGS if t1 else [])])
        (self.entries / f"{entry_id}.conf").write_text(
            f"title {title}\nversion {egpu.KERNEL}\nlinux /{self.kernel}\n"
            f"initrd /{image} $tuned_initrd\noptions {options}\n"
            "grub_users $grub_users\ngrub_arg --unrestricted\ngrub_class fedora\n")
        self.args[:] = MACBOOK_ARGS + (T1_ARGS if t1 else [])
        self.env.update(saved_entry=entry_id, menu_auto_hide="1", boot_success="1",
                        boot_indeterminate="0")
        return entry_id, image

    def test_physical_stock_and_t1_entries_with_unset_tuned_values(self):
        for t1 in (False, True):
            with self.subTest(t1=t1):
                entry_id, image = self.physical_entry(t1)
                kernel, images, args = egpu.boot_entry(entry_id, self.env)
                self.assertEqual(kernel, f"/{self.kernel}")
                self.assertEqual(images, [f"/{image}"])
                self.assertEqual(args, self.args)

    def test_physical_t1_entry_stages_without_tuned_values(self):
        entry_id, image = self.physical_entry(True)
        original = (self.entries / f"{entry_id}.conf").read_bytes()
        with contextlib.redirect_stdout(None):
            egpu.prepare()
        self.assertEqual(self.env["saved_entry"], entry_id)
        self.assertEqual(self.env["next_entry"], egpu.ENTRY)
        self.assertIn(f"initrd /{image}\n", self.menu.read_text())
        self.assertNotIn("$tuned_", self.menu.read_text())
        self.assertEqual((self.entries / f"{entry_id}.conf").read_bytes(), original)

    def test_populated_tuned_variables_and_early_initrd_keep_their_order(self):
        entry_id, image = self.physical_entry(True)
        for name in ("overlay.img", "early.cpio", "microcode.cpio"):
            (self.boot / name).write_bytes(b"boot asset")
        self.env.update(tuned_initrd="/overlay.img", tuned_params="audit=1 mitigations=auto",
                        early_initrd="early.cpio microcode.cpio")
        kernel, images, args = egpu.boot_entry(entry_id, self.env)
        self.assertEqual(images, ["/early.cpio", "/microcode.cpio", f"/{image}", "/overlay.img"])
        self.assertEqual(args, [*MACBOOK_ARGS, "audit=1", "mitigations=auto", *T1_ARGS])
        menu = egpu.render_menu("boot-uuid", "B007-1234", kernel, images, args, entry_id).decode()
        self.assertIn("initrd " + " ".join(images), menu)
        self.assertIn(" ".join(args), menu)

    def test_tuned_assignments_from_grub_cfg_override_grubenv(self):
        entry_id, image = self.physical_entry(False)
        (self.boot / "live.img").write_bytes(b"TuneD overlay")
        self.env.update(tuned_initrd="/old.img", tuned_params="audit=0")
        _, images, args = egpu.boot_entry(
            entry_id, self.env, 'set tuned_initrd="/live.img"\nset tuned_params="audit=1"\n')
        self.assertEqual(images, [f"/{image}", "/live.img"])
        self.assertEqual(args, [*MACBOOK_ARGS, "audit=1"])
        _, images, args = egpu.boot_entry(
            entry_id, self.env, 'set tuned_initrd=""\nset tuned_params=""\n')
        self.assertEqual(images, [f"/{image}"])
        self.assertEqual(args, MACBOOK_ARGS)

    def test_configured_missing_tuned_image_is_reported_by_name(self):
        entry_id, _ = self.physical_entry(True)
        self.env["tuned_initrd"] = "/missing-overlay.img"
        with self.assertRaisesRegex(RuntimeError, "missing or empty: .*/missing-overlay.img"):
            egpu.boot_entry(entry_id, self.env)

    def test_tuned_arguments_still_pass_the_existing_boot_safety_checks(self):
        entry_id, _ = self.physical_entry(True)
        for value, message in (("module_blacklist=amdgpu", "AMDGPU override"),
                               ("root=UUID=wrong", "disagree on root="),
                               ("audit=1; reboot", "Unsupported Fedora boot arguments"),
                               (r"module_blacklist=amdgp\u", "Unsupported Fedora boot arguments")):
            with self.subTest(value=value), self.assertRaisesRegex(RuntimeError, message):
                egpu.boot_entry(entry_id, dict(self.env, tuned_params=value))

    def test_unrecognized_grub_variable_is_reported(self):
        entry_id, _ = self.physical_entry(False)
        entry = self.entries / f"{entry_id}.conf"
        entry.write_text(entry.read_text().replace("$tuned_initrd", "$unknown"))
        with self.assertRaisesRegex(RuntimeError, r"GRUB variable \$unknown in BLS initrd"):
            egpu.boot_entry(entry_id, self.env)

    def test_storage_guard_uses_pci_ancestry_only(self):
        block = self.root / "block"
        block.mkdir()
        path = self.root / "0000:00:14.0" / "usb" / "sda"
        path.mkdir(parents=True)
        (block / "sda").symlink_to(path)
        with patch.object(egpu, "BLOCK", block):
            egpu.check_storage()
            path = self.root / egpu.PCI_ROOT / "usb" / "sdb"
            path.mkdir(parents=True)
            (block / "sdb").symlink_to(path)
            with self.assertRaisesRegex(RuntimeError, "Storage sdb"):
                egpu.check_storage()


real_run = egpu.run


class RepairModuleFixture(unittest.TestCase):
    def test_disconnected_egpu_boot_keeps_intel_without_loading_modules(self):
        state = {"phase": "trial"}
        with (patch.object(egpu.os, "uname", return_value=SimpleNamespace(release=egpu.KERNEL)),
              patch.multiple(egpu, check_host=lambda: None, radeon_devices=lambda: [],
                             cmdline=lambda: [egpu.FLAG], intel_ready=lambda: True),
              patch.object(egpu.time, "sleep"),
              patch.object(egpu, "run") as command, patch.object(egpu, "save") as save,
              contextlib.redirect_stdout(None)):
            egpu.repair(state)
        command.assert_not_called()
        save.assert_not_called()

    def test_boot_success_requires_processed_mutter_tag_before_gdm(self):
        gpu = Path("/sys/bus/pci/devices/0000:0b:00.0")
        card = Path("/sys/class/drm/card0")
        state = {"phase": "trial"}
        unit = (script.parent / "mbp132-egpu.service").read_text()
        self.assertIn("Before=display-manager.service graphical.target", unit)
        self.assertIn("Type=oneshot", unit)
        with (patch.object(egpu, "drm_cards", return_value=[card]),
              patch.object(egpu, "run", side_effect=["", "CURRENT_TAGS=:seat:mutter-device-preferred-primary:"]) as command,
              patch.object(egpu, "save") as save, contextlib.redirect_stdout(None)):
            egpu.record_success(state, gpu)
        self.assertEqual(command.call_args_list[0].args[:4], ("udevadm", "trigger", "--action=change", "--settle"))
        self.assertEqual(command.call_args_list[1].args[:3], ("udevadm", "info", "--query=property"))
        self.assertIn("success_boot", save.call_args.args[0])

    def test_physical_bridge_path_accepts_device_one_function_zero(self):
        bridges = "0000:00:1c.4/0000:03:00.0/0000:04:01.0/0000:07:00.0/0000:08:01.0/0000:09:00.0/0000:0a:00.0"
        with tempfile.TemporaryDirectory() as directory:
            good = Path(directory, bridges, "0000:0b:00.0")
            swapped = Path(str(good).replace("0000:04:01.0", "0000:04:00.1"))
            good.mkdir(parents=True)
            swapped.mkdir(parents=True)
            egpu.check_gpu_path(good)
            with self.assertRaisesRegex(RuntimeError, "Unexpected Radeon PCIe path"):
                egpu.check_gpu_path(swapped)

    def test_preflight_rejects_an_unexpected_module_selected_by_kmod(self):
        with patch.object(egpu, "run", return_value="/usr/libexec/mbp132-egpu/old.ko") as command:
            with self.assertRaisesRegex(RuntimeError, "unexpected PCI repair module"):
                egpu.check_repair_module()
        command.assert_called_once_with("modinfo", "-k", egpu.KERNEL, "-n", egpu.MODULE)

    def test_repair_uses_indexed_module_before_binding_radeon(self):
        gpu = Path("/sys/bus/pci/devices/0000:0b:00.0")
        state = {"phase": "trial"}
        with (patch.object(egpu.os, "uname", return_value=SimpleNamespace(release=egpu.KERNEL)),
              patch.multiple(egpu, check_host=lambda: None, check_gpu_path=lambda _: None,
                             check_repair_layout=lambda _: None, check_storage=lambda: None,
                             save=lambda _: None, record_success=lambda *_: None,
                             boot_id=lambda: "boot", radeon_devices=lambda: [gpu],
                             cmdline=lambda: [egpu.FLAG], intel_ready=lambda: True,
                             resources=lambda _: [], bars_ready=lambda _: False),
              patch.object(egpu.Path, "exists", return_value=False),
              patch.object(egpu, "driver", side_effect=[None, "amdgpu", "amdgpu"]),
              patch.object(egpu, "run", side_effect=[str(egpu.MODULE_PATH), egpu.KERNEL, "", ""]) as command,
              contextlib.redirect_stdout(None)):
            egpu.repair(state)
        self.assertEqual([call.args for call in command.call_args_list], [
            ("modinfo", "-k", egpu.KERNEL, "-n", egpu.MODULE),
            ("modinfo", "-k", egpu.KERNEL, "-F", "vermagic", egpu.MODULE),
            ("modprobe", "--first-time", egpu.MODULE, "gpu_addr=0000:0b:00.0"),
            ("modprobe", "amdgpu", "rebar=0", "runpm=0"),
        ])
        self.assertEqual(state["guard"], "boot")


class SecureBootPolicy(unittest.TestCase):
    def check_report(self, code, report):
        result = subprocess.CompletedProcess(["mokutil", "--sb-state"], code, stdout=report)
        with patch.object(egpu.subprocess, "run", return_value=result) as probe:
            try:
                egpu.check_secure_boot()
            finally:
                self.assertEqual(probe.call_args.args[0], ["mokutil", "--sb-state"])
                self.assertEqual(probe.call_args.kwargs["env"]["LC_ALL"], "C")
                self.assertEqual(probe.call_args.kwargs["stderr"], subprocess.STDOUT)

    def test_unsupported_firmware_on_nonzero_exit(self):
        for message in ("This system doesn't support Secure Boot",
                        "This system does not support Secure Boot."):
            with self.subTest(message=message):
                self.check_report(1, message + "\n")

    def test_secure_boot_disabled(self):
        for message in ("SecureBoot disabled", "Secure Boot disabled"):
            with self.subTest(message=message):
                self.check_report(0, message + "\nPlatform is in Setup Mode\n")

    def test_secure_boot_enabled_refuses_unsigned_module(self):
        for message in ("SecureBoot enabled", "Secure Boot enabled"):
            with self.subTest(message=message), self.assertRaisesRegex(RuntimeError, "unsigned kernel module"):
                self.check_report(0, message + "\n")

    def test_unknown_report_includes_diagnostics(self):
        with self.assertRaisesRegex(RuntimeError, "mokutil exit 1.*EFI variables unavailable"):
            self.check_report(1, "EFI variables unavailable\n")
        with self.assertRaisesRegex(RuntimeError, "mokutil exit 0.*no output"):
            self.check_report(0, "")

    def test_conflicting_reports_stop_safely(self):
        for report in ("SecureBoot disabled\nSecureBoot enabled", "SecureBoot disabled\n"
                       "This system doesn't support Secure Boot"):
            with self.subTest(report=report), self.assertRaisesRegex(RuntimeError, "Cannot establish"):
                self.check_report(0, report)

    def test_disabled_report_with_failed_command_stops_safely(self):
        with self.assertRaisesRegex(RuntimeError, "mokutil exit 1.*SecureBoot disabled"):
            self.check_report(1, "SecureBoot disabled\n")


if __name__ == "__main__":
    unittest.main()
