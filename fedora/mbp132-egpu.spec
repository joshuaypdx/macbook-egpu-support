%global kernel_release 7.3.8-300.fc45.x86_64
%global module_dir %{_prefix}/lib/modules/%{kernel_release}
%global debug_package %{nil}

Name:           mbp132-egpu
Version:        0.1.0
Release:        0.6.alpha6.3%{?dist}
Summary:        Radeon eGPU startup for Fedora on MacBookPro13,2
License:        GPL-2.0-only AND MIT
Source0:        %{name}-%{version}.tar.gz
ExclusiveArch:  x86_64

BuildRequires:  gcc
BuildRequires:  make
BuildRequires:  kernel-devel = 7.3.8-300.fc45
BuildRequires:  python3
BuildRequires:  grub2-tools
BuildRequires:  systemd-udev
BuildRequires:  systemd-rpm-macros
Requires:       python3
Requires:       grub2-tools
Requires:       grub2-tools-minimal
Requires:       systemd
Requires:       systemd-udev
Requires:       util-linux
Requires:       kmod
Requires(posttrans): kmod
Requires(postun): kmod
Requires:       mokutil
Requires:       amd-gpu-firmware
Requires:       mesa-vulkan-drivers%{?_isa}
Requires:       vulkan-tools

%description
A separate Fedora 45 boot profile for the Radeon RX 6800 XT on a
MacBookPro13,2, including the targeted PCIe aperture repair, Apple EFI
helper, and per-boot Mutter GPU preference. Alpha 6.3 targets kernel
%{kernel_release}.

%prep
%autosetup
cp efi/LICENSE LICENSE.apple-set-os

%build
python3 efi/quiet.py efi/apple_set_os.efi efi/apple_set_os_quiet.efi
%make_build -C /usr/src/kernels/%{kernel_release} M="$PWD/src" modules

%install
install -Dm0755 mbp132-egpu %{buildroot}%{_bindir}/mbp132-egpu
install -Dm0644 src/mbp132_egpu_partial_v051.ko %{buildroot}%{module_dir}/extra/mbp132-egpu/mbp132_egpu_partial_v051.ko
install -Dm0644 efi/apple_set_os_quiet.efi %{buildroot}%{_libexecdir}/mbp132-egpu/apple_set_os_quiet.efi
install -Dm0644 mbp132-egpu.service %{buildroot}%{_unitdir}/mbp132-egpu.service
install -Dm0644 61-mbp132-egpu-mutter.rules %{buildroot}%{_udevrulesdir}/61-mbp132-egpu-mutter.rules
install -d %{buildroot}%{_unitdir}/graphical.target.wants
ln -s ../mbp132-egpu.service %{buildroot}%{_unitdir}/graphical.target.wants/mbp132-egpu.service

%check
%{__cc} %{build_cflags} %{build_ldflags} -o test-bridge-slots tests/test_bridge_slots.c
./test-bridge-slots
python3 -W error tests/test_alpha.py
python3 -W error tests/test_quiet_efi.py
udevadm verify 61-mbp132-egpu-mutter.rules
printf '%%s  %%s\n' 61eaebe0e6bde527099864c728c0656b176dc776fa05b4591cb6c47f78ef10c8 '%{buildroot}%{_libexecdir}/mbp132-egpu/apple_set_os_quiet.efi' | sha256sum -c -

%preun
if [ "$1" -eq 0 ] && [ -e /var/lib/mbp132-egpu/alpha1.json ]; then
    echo "Boot normal Fedora and run sudo mbp132-egpu --rollback before removing this package." >&2
    exit 1
fi

%posttrans
if [ -d %{module_dir}/kernel ]; then
    %{_sbindir}/depmod -a %{kernel_release}
fi

%postun
if [ -d %{module_dir}/kernel ]; then
    %{_sbindir}/depmod -a %{kernel_release}
fi

%files
%license LICENSE LICENSE.apple-set-os
%doc README.md
%{_bindir}/mbp132-egpu
%{_libexecdir}/mbp132-egpu/
%{module_dir}/extra/mbp132-egpu/
%{_unitdir}/mbp132-egpu.service
%{_unitdir}/graphical.target.wants/mbp132-egpu.service
%{_udevrulesdir}/61-mbp132-egpu-mutter.rules

%changelog
* Tue Dec 08 2026 Fedora eGPU Lab - 0.1.0-0.6.alpha6.3
- Group Intel-only recovery and refresh the existing profile in place.

* Tue Dec 08 2026 Fedora eGPU Lab - 0.1.0-0.6.alpha6.2
- Respect Fedora menu visibility and suppress routine EFI messages.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.6.alpha6.1
- Add an Intel-only recovery entry and check the retained boot files before selecting eGPU startup.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.6.alpha6
- Apply the validated Mutter preference rule and guide permanent eGPU startup.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.5.alpha5
- Correct the kernel's slot/function validation for the confirmed bridge path.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.4.alpha4
- Install the repair module in Fedora's kernel module tree and load it with modprobe.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.3.alpha3
- Resolve Fedora's optional TuneD BLS variables and preserve initrd ordering.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.2.alpha2
- Recognize firmware without Secure Boot and reject ambiguous preflight results.

* Sun Dec 06 2026 Fedora eGPU Lab - 0.1.0-0.1.alpha1
- Build the initial Fedora 45 cold-boot trial for kernel 7.3.8.
