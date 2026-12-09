#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""eGPU Lab Fresh-Install Beta 0.9.3-rc1, MacBookPro13,2 + RX 6800 XT.

Staged installer: --check, --prepare (sets up ONE GRUB boot only),
--report, --promote (only after successful trial), --status, --retest,
--disable, --enable, --reset-guard, --uninstall.

No earlier eGPU Lab required. Install mbp132-support separately first.

EXPERIMENTAL: patched kernel PCI memory resources, possible crash/freeze.
Tested hardware: MacBookPro13,2, Razer Core X Chroma, Navi 21 1002:73bf,
Ubuntu 26.04.1, kernel 7.0.0-43-generic. Not for other kernels or cards.
"""

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request

VERSION='0.9.3-rc1-fresh'
KERNEL='7.0.0-43-generic'
MODEL='MacBookPro13,2'
MARK='# MBP132_EGPU_FRESH_V093_OWNED'
ID='mbp132-egpu-v093'
FLAG='mbp132.egpu_v093=1'
INTEL='0000:00:02.0'
GPU_VENDOR='0x1002'
GPU_ID='0x73bf'
GPU_ROOT='0000:00:1c.4'  # ONLY the proven Thunderbolt port topology
LOW,HIGH=0xcc000000,0xdfffffff
MODULE_NAME='mbp132_egpu_partial_v051'
C_SHA256='f3f4b22eefa4632ca91e65d57f46b964d40476260dbeede428b21e9b26e2438e'
EFI_URL='https://github.com/0xbb/apple_set_os.efi/releases/download/v1/apple_set_os.efi'
BASE=Path('/var/lib/mbp132-egpu-fresh')
STATE=BASE/'state.json'
GUARD=BASE/'repair-in-progress.json'
MODULE=BASE/(MODULE_NAME+'.ko')
RUNNER=Path('/usr/local/libexec/mbp132-egpu-fresh.py')
HOOK=Path('/etc/grub.d/42_mbp132_egpu_fresh')
SERVICE=Path('/etc/systemd/system/mbp132-egpu-fresh.service')
DEFAULT=Path('/etc/default/grub.d/zz_mbp132_egpu_fresh.cfg')
ESP=Path('/boot/efi')
EFI=ESP/'EFI/custom/apple_set_os.efi'
GRUB_CFG=Path('/boot/grub/grub.cfg')
GRUB_ENV=Path('/boot/grub/grubenv')
LOG_DIR=Path('/var/log/mbp132-egpu-fresh')
LOCK=Path('/run/lock/mbp132-egpu-fresh.lock')
SYSFS=Path('/sys/bus/pci/devices')
BDF=re.compile(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]')


def cmd(args, timeout=120, check=True):
    try:
        p=subprocess.run([str(x) for x in args], capture_output=True,
                         text=True, errors='replace', timeout=timeout)
        output=((p.stdout or '')+'\n'+(p.stderr or '')).strip()
        if check and p.returncode:
            raise RuntimeError(f'{args[0]} returned {p.returncode}: {output[-2800:]}')
        return p.returncode,output
    except (OSError,subprocess.TimeoutExpired) as err:
        if check: raise RuntimeError(f'{args[0]} unavailable: {err}') from err
        return 99,str(err)


def write(path, value, mode=0o644):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=path.name+'.',delete=False) as f:
        temporary=Path(f.name)
        f.write(value if isinstance(value,bytes) else value.encode())
        f.flush();os.fsync(f.fileno())
    os.chmod(temporary,mode)
    temporary.replace(path)


def sha(data):return hashlib.sha256(data).hexdigest()
def boot_id():return Path('/proc/sys/kernel/random/boot_id').read_text().strip()
def cmdline():return Path('/proc/cmdline').read_text().strip().split()
def kernel():return os.uname().release

def driver(bdf):
    p=SYSFS/bdf/'driver'
    return p.resolve().name if p.is_symlink() else None


def gpus():
    found=[]
    if not SYSFS.is_dir():return found
    for p in SYSFS.iterdir():
        try:
            if ((p/'vendor').read_text().strip().lower()==GPU_VENDOR and
                (p/'device').read_text().strip().lower()==GPU_ID and
                (int((p/'class').read_text().strip(),16)>>16)==3):found.append(p.name)
        except (OSError,ValueError):pass
    return sorted(found)


def intel_ready():
    try:
        p=SYSFS/INTEL
        return (p.is_dir() and (p/'vendor').read_text().strip()=='0x8086' and
                (p/'device').read_text().strip()=='0x1927' and driver(INTEL)=='i915')
    except OSError:return False


def enclosure_present():
    p=Path('/sys/bus/thunderbolt/devices')
    if not p.is_dir():return False
    for name in p.glob('*/device_name'):
        try:
            if 'Razer Core X Chroma' in name.read_text():return True
        except OSError:pass
    return False


def ancestry(bdf):
    path=(SYSFS/bdf).resolve()
    chain=[part for part in path.parts if BDF.fullmatch(part)]
    if chain[-1:]!=[bdf]:raise RuntimeError('Unexpected GPU PCI ancestry')
    return chain[:-1]


def bar_preflight(bdf):
    lines=(SYSFS/bdf/'resource').read_text().splitlines()
    if len(lines)<6:raise RuntimeError('Radeon BAR descriptors missing')
    b0=[int(x,16) for x in lines[0].split()[:3]]
    b2=[int(x,16) for x in lines[2].split()[:3]]
    if b0[0]!=0:raise RuntimeError('BAR0 already allocated; unknown hardware state')
    # The proven cold boot has BAR2 at b0000000-b01fffff.
    # The proven hot-plug test had BAR2 unassigned. Never move any other claim.
    if b2[0] and (b2[0]!=0xb0000000 or b2[1]!=0xb01fffff):
        raise RuntimeError('BAR2 address differs from tested layout: '+lines[2])
    if not b2[0] and b2[1] not in (0,0x1fffff):
        raise RuntimeError('Unexpected unassigned BAR2: '+lines[2])
    return lines[0],lines[2]


def free_gap():
    root=False
    for line in Path('/proc/iomem').read_text().splitlines():
        m=re.match(r'^\s*([0-9a-f]+)-([0-9a-f]+)\s*:\s*(.*?)\s*$',line,re.I)
        if not m:continue
        start,end,name=int(m[1],16),int(m[2],16),m[3]
        if end<LOW or start>HIGH:continue
        if name=='PCI Bus 0000:00' and start<=LOW and end>=HIGH:
            root=True
            continue
        raise RuntimeError('PCI window occupied: '+line.strip())
    if not root:raise RuntimeError('Root PCI memory window is different from tested layout')


def installed():
    if not STATE.is_file():raise RuntimeError('Fresh eGPU Lab not prepared; use --prepare')
    state=json.loads(STATE.read_text())
    if state.get('version')!=VERSION:
        raise RuntimeError('Unknown installer state/version; refusing to modify it')
    return state


def save(state):write(STATE,json.dumps(state,indent=2,sort_keys=True)+'\n',0o600)


def check_model():
    if Path('/sys/class/dmi/id/product_name').read_text().strip()!=MODEL:
        raise RuntimeError('This beta supports only '+MODEL)
    release=Path('/etc/os-release').read_text()
    if not re.search(r'(?m)^ID=ubuntu$',release):
        raise RuntimeError('Ubuntu required')
    if not re.search(r'(?m)^VERSION_ID="?26\.04"?$',release):
        raise RuntimeError('This fresh beta is restricted to Ubuntu 26.04.x')
    if not Path('/sys/firmware/efi').is_dir():
        raise RuntimeError('UEFI mode is required')


def require_tested_kernel():
    if kernel()!=KERNEL:
        raise RuntimeError('Fresh beta currently supports ONLY '+KERNEL+
                           '; running '+kernel()+'. Install and boot the tested kernel first.')


def next_entry():
    output=cmd(['grub-editenv',GRUB_ENV,'list'])[1]
    return dict(l.split('=',1) for l in output.splitlines() if '=' in l).get('next_entry','').strip()


def parse_menuentries(cfg):
    # Proven v0.4.1 cloning approach: use Ubuntu's generated kernel/initrd entry.
    lines=cfg.splitlines(keepends=True)
    entries=[]
    for i,line in enumerate(lines):
        if not line.startswith('menuentry '):continue
        if not re.search(r'\{\s*(?:#.*)?$',line):continue
        depth=0
        for j in range(i,len(lines)):
            scrub=re.sub(r"'(?:[^']*)'|\"(?:[^\"\\]|\\.)*\"",'',lines[j].split('#',1)[0])
            depth+=scrub.count('{')-scrub.count('}')
            if depth==0:
                entries.append(lines[i:j+1]);break
            if depth<0:break
    return entries


def make_grub_entry(cfg):
    matches=[]
    for entry in parse_menuentries(cfg):
        if not re.match(r'^menuentry\s+[\'\"]Ubuntu[\'\"]',entry[0]):continue
        linux=[i for i,s in enumerate(entry) if re.match(r'^\s*linux(?:efi)?\s+',s)]
        if len(linux)!=1:continue
        if not re.search(r'(?<!\w)vmlinuz-'+re.escape(KERNEL)+r'(?=\s|$)',entry[linux[0]]):continue
        if not any(re.match(r'^\s*initrd(?:efi)?\s+',s) for s in entry):continue
        matches.append((entry,linux[0]))
    if len(matches)!=1:
        raise RuntimeError('GRUB has '+str(len(matches))+' stock top-level Ubuntu entries for '+KERNEL+
                           '; need exactly one. Other kernels are not supported yet.')
    orig,ix=matches[0]
    cloned=list(orig)
    cloned[0]=f"menuentry 'eGPU Lab v0.9.3: Intel + Radeon (tested kernel)' --id={ID} {{\n"
    if any(x in '\n'.join(orig) for x in (FLAG,'modprobe.blacklist=amdgpu','amdgpu.rebar=0','egpu=off')):
        raise RuntimeError('Stock Ubuntu entry already has eGPU-specific kernel parameters')
    prefix='''    insmod part_gpt
    insmod fat
    insmod chain
    search --no-floppy --set=apple_esp --file /EFI/custom/apple_set_os.efi
    echo 'eGPU Lab: activating Apple Intel graphics EFI helper...'
    chainloader (${apple_esp})/EFI/custom/apple_set_os.efi
    boot
'''
    # Preserve the rest of Ubuntu's cloned entry, including UUID and initrd.
    cloned.insert(1,prefix)
    # Insertion shifts the Linux line index by one.
    cloned[ix+1]=cloned[ix+1].rstrip('\r\n')+' modprobe.blacklist=amdgpu amdgpu.rebar=0 amdgpu.runpm=0 '+FLAG+'\n'
    result=''.join(cloned)
    if len(re.findall(r'^\s*linux(?:efi)?\s+',result,re.M))!=1 or result.count(FLAG)!=1:
        raise RuntimeError('Generated GRUB kernel command failed validation')
    return result


def make_hook(entry):
    return "#!/bin/sh\n"+MARK+"\ncat <<'MBP132_FRESH_ENTRY'\n"+entry+"MBP132_FRESH_ENTRY\n"


def boot_service():
    return f'''# {MARK}
[Unit]
Description=MBP13,2 eGPU Lab fresh beta (Intel-only fallback)
ConditionKernelCommandLine={FLAG}
ConditionKernelCommandLine=!egpu=off
After=systemd-udev-trigger.service
Before=display-manager.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 {RUNNER} --boot
TimeoutStartSec=125
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=graphical.target
'''


def grub_default():
    return f'''{MARK}
# Pinned to the tested kernel; standard Ubuntu is still a selectable GRUB entry.
GRUB_DEFAULT="{ID}"
GRUB_TIMEOUT_STYLE=menu
GRUB_TIMEOUT=5
'''


def validate_pe(data):
    if len(data)<1024 or len(data)>1024*1024 or data[:2]!=b'MZ':
        raise RuntimeError('EFI file is not a plausible binary')
    off=struct.unpack_from('<I',data,0x3c)[0]
    if off<0x40 or off+26>=len(data) or data[off:off+4]!=b'PE\0\0':
        raise RuntimeError('EFI PE header missing')
    if struct.unpack_from('<H',data,off+4)[0]!=0x8664 or struct.unpack_from('<H',data,off+24)[0]!=0x20b:
        raise RuntimeError('EFI helper is not an x86-64 PE32+ executable')
    return sha(data)


def get_efi(file=None):
    if file:
        print('Using user-provided EFI helper:',file)
        data=Path(file).read_bytes()
    else:
        print('Downloading upstream apple_set_os.efi v1 (MIT license)...')
        req=urllib.request.Request(EFI_URL,headers={'User-Agent':'mbp132-egpu-fresh/0.9.3'})
        try:
            with urllib.request.urlopen(req,timeout=35) as sock:
                data=sock.read(1024*1024+1)
        except Exception as e:
            raise RuntimeError('Cannot retrieve EFI helper; download '+EFI_URL+
                               ' manually and rerun with --efi-file /path/to/apple_set_os.efi') from e
    digest=validate_pe(data)
    print('EFI helper SHA-256:',digest)
    print('NOTE: EFI v1 has no independently pinned SHA-256 in this beta; HTTPS + PE validation')
    print('are NOT equivalent to verifying a known trusted digest. Fingerprint recorded for future checks.')
    return data,digest


def compile_module():
    if sha(C_SOURCE.encode())!=C_SHA256:
        raise RuntimeError('Embedded tested v0.5.1 C source checksum FAILED')
    headers=Path('/lib/modules')/KERNEL/'build'
    if not headers.is_dir():
        raise RuntimeError('Kernel headers missing. Install: sudo apt install linux-headers-'+KERNEL)
    with tempfile.TemporaryDirectory(prefix='mbp132-egpu-fresh-') as d:
        p=Path(d)
        (p/(MODULE_NAME+'.c')).write_text(C_SOURCE)
        (p/'Makefile').write_text('obj-m += '+MODULE_NAME+'.o\n')
        print('Compiling EXACT tested v0.5.1 C source against '+KERNEL+' headers...')
        cmd(['make','-C',headers,'M='+str(p),'modules'],timeout=200)
        result=p/(MODULE_NAME+'.ko')
        if not result.is_file():raise RuntimeError('Module build reported success but .ko was missing')
        return result.read_bytes()


def safe_preflight():
    check_model();require_tested_kernel()
    for prog in ('make','gcc','update-grub','grub-reboot','grub-editenv','modprobe',
                 'insmod','lspci','findmnt','systemctl','udevadm','apt-mark','modinfo'):
        if not shutil.which(prog):raise RuntimeError('Missing '+prog+' (install build-essential/pciutils/grub-efi)')
    for p in (GRUB_CFG,GRUB_ENV,Path('/boot')/('vmlinuz-'+KERNEL),
              Path('/boot')/('initrd.img-'+KERNEL)):
        if not p.is_file():raise RuntimeError('Missing boot component '+str(p))
    if cmd(['findmnt','-n','-o','FSTYPE','-T',GRUB_ENV])[1].strip() not in ('ext2','ext3','ext4'):
        raise RuntimeError('GRUB one-time fallback requires ext2/ext3/ext4 /boot/grub')
    if cmd(['findmnt','-n','-o','FSTYPE','-T',ESP])[1].strip() not in ('vfat','fat'):
        raise RuntimeError('EFI partition must be mounted at /boot/efi (vfat)')
    cfg=GRUB_CFG.read_text()
    if (not re.search(r'save_env\s+next_entry',cfg) or
        not re.search(r'\bset\s+default=["\']?\$\{?next_entry',cfg)):
        raise RuntimeError('GRUB lacks the verified one-time next_entry fallback')
    if next_entry():raise RuntimeError('A different one-time GRUB boot is already pending: '+next_entry())
    if STATE.exists():raise RuntimeError('Fresh installer already prepared; use --status or --retest')
    if not intel_ready():
        raise RuntimeError('Intel i915 not currently working. Install mbp132-support and boot Intel first.')
    # Never co-install side-by-side with the experimental or promoted old scripts.
    old_paths=[Path('/var/lib/mbp132-egpu-v09/state.json'),
               Path('/var/lib/mbp132-egpu-coldboot/state.json'),
               Path('/var/lib/mbp132-egpu-coldboot/dual-v052-state.json'),
               Path('/etc/grub.d/42_mbp132_egpu_coldboot')]
    if any(p.exists() for p in old_paths):
        raise RuntimeError('Existing older Lab installation found; this is FRESH-install only')
    owned=(HOOK,SERVICE,RUNNER,DEFAULT,MODULE,EFI)
    for p in owned:
        if p.exists():raise RuntimeError('Will not overwrite existing file '+str(p))
    if not (Path('/lib/modules')/KERNEL/'build').is_dir():
        raise RuntimeError('Kernel headers required: sudo apt install linux-headers-'+KERNEL)
    if cmd(['modinfo','-p','amdgpu'])[0]:
        raise RuntimeError('Missing/unknown amdgpu module')
    return make_grub_entry(GRUB_CFG.read_text())


def log(message):
    line=dt.datetime.now().isoformat(timespec='seconds')+'  '+message
    print(line,flush=True)
    LOG_DIR.mkdir(parents=True,exist_ok=True)
    with (LOG_DIR/'events.log').open('a') as f:f.write(line+'\n')


def cleanup_files(keep_state=False):
    # Do not overwrite or remove non-owned files.
    if HOOK.exists() and MARK not in HOOK.read_text(errors='replace'):
        raise RuntimeError('Unrecognized GRUB hook; manual review needed')
    if SERVICE.exists() and MARK not in SERVICE.read_text(errors='replace'):
        raise RuntimeError('Unrecognized systemd service; manual review needed')
    if RUNNER.exists() and MARK not in RUNNER.read_text(errors='replace'):
        raise RuntimeError('Unrecognized installed runner; manual review needed')
    if DEFAULT.exists() and MARK not in DEFAULT.read_text(errors='replace'):
        raise RuntimeError('Unrecognized GRUB default override; manual review needed')
    if STATE.exists():
        state=installed()
        for path,key in ((MODULE,'module_sha256'),(EFI,'efi_sha256')):
            if path.exists() and sha(path.read_bytes())!=state.get(key):
                raise RuntimeError('Refusing to erase modified file '+str(path))
    cmd(['systemctl','disable','--now',SERVICE.name],timeout=30,check=False)
    for p in (DEFAULT,HOOK,SERVICE,RUNNER,MODULE):p.unlink(missing_ok=True)
    # Do not remove any other bootloader files; only our named EFI helper.
    EFI.unlink(missing_ok=True)
    GUARD.unlink(missing_ok=True)
    if not keep_state:STATE.unlink(missing_ok=True)
    cmd(['systemctl','daemon-reload'],timeout=30,check=False)
    cmd(['update-grub'],timeout=150)


def prepare(efi_file=None):
    entry=safe_preflight()
    data,digest=get_efi(efi_file)
    binary=compile_module()
    print('\n=== FRESH eGPU Lab v0.9.3 FIRST-BOOT TEST ===')
    print('Only '+MODEL+' / Navi 21 1002:73bf / '+KERNEL+' / tested root TB path')
    print('Installs private support files, adds ONE GRUB test entry, changes NO DEFAULT.')
    print('No mbp132-support files changed. eGPU hot-removal and sleep unsupported.')
    print('Root filesystem: '+cmd(['findmnt','-n','-o','SOURCE','-T','/'])[1])
    print('EFI partition: '+cmd(['findmnt','-n','-o','SOURCE','-T',ESP])[1])
    print('VERIFY both belong to the intended SSD before entering TEST.')
    print('Any freeze: power off, disconnect enclosure, boot standard Ubuntu.')
    if input('Type TEST to prepare the one-time boot: ').strip()!='TEST':
        print('Cancelled. No disk files changed.');return
    BASE.mkdir(parents=True,exist_ok=True)
    state={'version':VERSION,'created':dt.datetime.now().isoformat(),
           'prepared_boot_id':boot_id(),'kernel':KERNEL,'efi_sha256':digest,
           'module_sha256':sha(binary),'c_source_sha256':C_SHA256,
           'last_success_boot_id':None,'promoted':False,
           'pkg_previous_auto':{}}
    save(state)
    try:
        write(MODULE,binary)
        write(EFI,data)
        write(RUNNER,Path(__file__).read_bytes(),0o755)
        write(HOOK,make_hook(entry),0o755)
        write(SERVICE,boot_service())
        cmd(['update-grub'],timeout=160)
        cfg=GRUB_CFG.read_text()
        if cfg.count('--id='+ID)!=1 or cfg.count(FLAG)!=1:
            raise RuntimeError('GRUB did not generate exactly one new boot option')
        cmd(['systemctl','daemon-reload'])
        cmd(['systemctl','enable',SERVICE.name])
        cmd(['grub-reboot',ID])
        if next_entry()!=ID:
            raise RuntimeError('GRUB did not arm the one-time test entry')
    except Exception:
        print('PREPARATION FAILED: attempting to restore clean Ubuntu GRUB...')
        try:
            if next_entry()==ID:cmd(['grub-editenv',GRUB_ENV,'unset','next_entry'])
            cleanup_files()
        except Exception as rollback_err:print('ROLLBACK REQUIRES ATTENTION:',rollback_err)
        raise
    print('\nARMED ONE-TIME TEST. Reboot WITH RAZER CONNECTED.')
    print('GRUB default is unchanged. The following boot returns to standard Ubuntu.')
    print('After the test, run --report, then --promote if both screens work.')


def boot_repair():
    if FLAG not in cmdline() or 'egpu=off' in cmdline():return 0
    if kernel()!=KERNEL:
        log('SKIP: unknown kernel; Intel fallback');return 0
    state=installed()
    if not MODULE.is_file() or sha(MODULE.read_bytes())!=state['module_sha256']:
        log('SKIP: tested module missing/changed');return 0
    if not EFI.is_file() or sha(EFI.read_bytes())!=state['efi_sha256']:
        log('SKIP: EFI helper missing/changed on disk');return 0
    LOCK.parent.mkdir(parents=True,exist_ok=True)
    with LOCK.open('a') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        if not intel_ready():
            for _ in range(25):
                if intel_ready():break
                time.sleep(1)
        if not intel_ready():
            log('SKIP: Intel i915 absent; leave display alone');return 0
        cards=gpus()
        if not cards and enclosure_present():
            log('Razer detected; waiting up to 30s for Navi 21 PCI enumeration')
            for _ in range(30):
                time.sleep(1);cards=gpus()
                if cards:break
        if not cards:
            log('No Radeon found; Intel-only boot');return 0
        if len(cards)!=1:
            log('SKIP: ambiguous Navi 21 devices '+repr(cards));return 0
        card=cards[0]
        if driver(card)=='amdgpu':
            log('ALREADY READY: Radeon bound to amdgpu');return 0
        if driver(card):
            log('SKIP: GPU bound to '+str(driver(card)));return 0
        if GUARD.exists():
            log('RECOVERY GUARD: previous repair incomplete; Intel fallback.');return 0
        if (Path('/sys/module')/MODULE_NAME).exists():
            log('SKIP: repair module already loaded; reboot before retry');return 0
        path=ancestry(card)
        if GPU_ROOT not in path or path[0]!=GPU_ROOT or len(path)!=7:
            log('SKIP: Thunderbolt bridge differs from proven port '+repr(path));return 0
        try:
            bar0,bar2=bar_preflight(card)
            free_gap()
        except Exception as err:
            log('SAFE SKIP before kernel changes: '+str(err));return 0
        log('Repairing '+card+' BAR0='+bar0+' BAR2='+bar2)
        write(GUARD,json.dumps({'boot_id':boot_id(),'gpu':card,'created':dt.datetime.now().isoformat()}),0o600)
        rc,out=cmd(['insmod',MODULE,'gpu_addr='+card],timeout=55,check=False)
        if rc:
            log('MODULE REFUSED/FAILED: '+out[-1400:]+' (guard held until review)')
            return 0
        log('Resource repair accepted. Loading AMDGPU...')
        rc,out=cmd(['modprobe','amdgpu','rebar=0','runpm=0'],timeout=100,check=False)
        if rc:
            log('AMDGPU LOAD FAILED: '+out[-1400:]+' (guard held)');return 0
        rb=Path('/sys/module/amdgpu/parameters/rebar')
        if not rb.is_file() or rb.read_text().strip()!='0':
            log('AMDGPU rebar parameter unexpectedly not 0 (guard held)');return 0
        if driver(card)!='amdgpu':
            try:Path('/sys/bus/pci/drivers_probe').write_text(card+'\n')
            except OSError as err:log('Driver reprobe: '+str(err))
        for _ in range(25):
            if driver(card)=='amdgpu':break
            time.sleep(1)
        if driver(card)=='amdgpu' and intel_ready():
            GUARD.unlink(missing_ok=True)
            state['last_success_boot_id']=boot_id();save(state)
            log('SUCCESS: Intel=i915 Radeon=amdgpu ('+card+')')
            return 0
        log('INCOMPLETE: guard held; reboot and inspect --report')
        return 0


def package_names():
    result=[]
    for name in ('linux-image-'+KERNEL,'linux-image-unsigned-'+KERNEL,'linux-modules-'+KERNEL,
                 'linux-modules-extra-'+KERNEL,'linux-headers-'+KERNEL):
        rc,out=cmd(['dpkg-query','-W','-f=${Status}',name],check=False)
        if rc==0 and 'install ok installed' in out:result.append(name)
    return result


def pin_kernel(state):
    pkgs=package_names()
    if not pkgs:raise RuntimeError('No installed kernel packages found; cannot protect pinned kernel')
    auto=set(cmd(['apt-mark','showauto'])[1].splitlines())
    state['pkg_previous_auto']={p:p in auto for p in pkgs}
    cmd(['apt-mark','manual',*pkgs])
    return pkgs


def unpin_kernel(state):
    old=state.get('pkg_previous_auto',{})
    revert=[p for p,was_auto in old.items() if was_auto and p in package_names()]
    if revert:cmd(['apt-mark','auto',*revert])


def promote():
    state=installed()
    check_model()
    if state['promoted']:
        print('Already promoted; --status shows current boot setup.');return
    if FLAG not in cmdline():
        raise RuntimeError('First successfully boot via --prepare one-time GRUB entry')
    if state.get('last_success_boot_id')!=boot_id() or not intel_ready() or len(gpus())!=1 or driver(gpus()[0])!='amdgpu':
        raise RuntimeError('No confirmed successful dual-GPU repair on CURRENT boot; cannot promote')
    if GUARD.exists():raise RuntimeError('Recovery guard still present; cannot promote')
    if DEFAULT.exists():raise RuntimeError('Will not replace existing GRUB default override')
    print('Confirmed both graphics drivers on successful one-time test.')
    print('Make eGPU entry default, preserve stock Ubuntu entry and pin kernel packages.')
    if input('Type PROMOTE to enable persistent boots: ').strip()!='PROMOTE':
        print('Cancelled. Stock Ubuntu remains default.');return
    pkgs=[]
    try:
        pkgs=pin_kernel(state)
        save(state)  # Preserve pre-existing apt-mark auto status for uninstall.
        write(DEFAULT,grub_default())
        cmd(['update-grub'],timeout=160)
        if GRUB_CFG.read_text().count('--id='+ID)!=1:
            raise RuntimeError('eGPU boot entry missing after promotion')
        state['promoted']=True;save(state)
    except Exception:
        DEFAULT.unlink(missing_ok=True)
        cmd(['update-grub'],timeout=160,check=False)
        if pkgs:unpin_kernel(state)
        raise
    print('\nPERSISTENT eGPU boot ENABLED. Standard Ubuntu stays in the GRUB menu.')
    print('Kernel '+KERNEL+' packages marked manual; do not remove the tested kernel.')
    print('You may now reboot with the enclosure attached; no manual repair needed.')


def status():
    check_model()
    print('eGPU Lab',VERSION,'| kernel',kernel())
    print('Intel:',driver(INTEL),'Radeon:',[(x,driver(x)) for x in gpus()])
    if not STATE.is_file():
        print('Not prepared; use --check then --prepare.');return
    state=installed()
    print('Prepared:',True,' Promoted:',state['promoted'])
    print('Booted eGPU entry:',FLAG in cmdline())
    print('This boot successful:',state.get('last_success_boot_id')==boot_id())
    print('GRUB default override:',DEFAULT.exists())
    print('Next one-time GRUB entry:',next_entry())
    print('Recovery guard:',GUARD.exists())
    print('Module present:',MODULE.exists(), 'EFI helper present:',EFI.exists())
    print('Hot-plug:', 'not included in this fresh first-boot RC')
    if (LOG_DIR/'events.log').is_file():
        print('\nRecent events:\n'+'\n'.join((LOG_DIR/'events.log').read_text().splitlines()[-12:]))


def report():
    check_model()
    person=None
    user=os.environ.get('SUDO_USER','')
    if user and user!='root':person=pwd.getpwnam(user)
    folder=(Path(person.pw_dir)/'Documents/MBP-eGPU-Diagnostics' if person else LOG_DIR)
    folder.mkdir(parents=True,exist_ok=True)
    if person:os.chown(folder,person.pw_uid,person.pw_gid)
    data=[f'eGPU Lab fresh {VERSION} diagnostic',
          'Date: '+dt.datetime.now().isoformat(),
          'Boot ID: '+boot_id(),'Kernel: '+kernel(),
          'Cmdline: '+' '.join(cmdline()),
          'Intel driver: '+str(driver(INTEL)),
          'Radeon: '+repr([(x,driver(x)) for x in gpus()]),
          'Trial/boot marker: '+str(FLAG in cmdline()),
          'Guard: '+str(GUARD.exists()),
          'State: '+(STATE.read_text() if STATE.exists() else '(not installed)')]
    for label,command in [
        ('Boot service',['systemctl','status',SERVICE.name,'--no-pager','-l']),
        ('Boot journal',['journalctl','-b','-u',SERVICE.name,'--no-pager']),
        ('Kernel graphics',['journalctl','-k','-b','--no-pager']),
        ('PCI devices',['lspci','-Dnnk'])]:
        rc,out=cmd(command,timeout=40,check=False)
        if label=='Kernel graphics':
            out='\n'.join(x for x in out.splitlines() if re.search(
                r'egpu_hotfix|amdgpu|i915|00:02\.0|pci.*BAR|thunderbolt|apple-ibridge|apple-touchbar',x,re.I))
        data+=['\n## '+label,out[-80000:]]
    data.append('\n## Connectors')
    for p in sorted(Path('/sys/class/drm').glob('card*-*/status')):
        try:data.append(p.parent.name+': '+p.read_text().strip())
        except OSError:pass
    if (LOG_DIR/'events.log').is_file():data+=['\n## Events',(LOG_DIR/'events.log').read_text()[-20000:]]
    latest=folder/'egpu-fresh-latest.txt'
    write(latest,'\n'.join(data)+'\n')
    if person:os.chown(latest,person.pw_uid,person.pw_gid)
    print('Report saved:',latest)
    print('Intel',driver(INTEL),'Radeon',[(x,driver(x)) for x in gpus()])


def retest():
    state=installed();check_model();require_tested_kernel()
    if state['promoted']:
        raise RuntimeError('Already persistent. --retest is only for unpromoted installations')
    if GUARD.exists():
        raise RuntimeError('Recovery guard present; investigate report, reboot, then --reset-guard')
    if next_entry():raise RuntimeError('Another GRUB one-time entry already scheduled')
    if not intel_ready():raise RuntimeError('Intel GPU must be functional before scheduling a test')
    if not all(p.exists() for p in (MODULE,EFI,HOOK,SERVICE,RUNNER)):
        raise RuntimeError('Install incomplete; cannot retest')
    cmd(['grub-reboot',ID])
    if next_entry()!=ID:raise RuntimeError('GRUB did not arm one-time boot')
    print('ONE-TIME eGPU test rearmed; reboot with the enclosure connected.')


def set_default(yes):
    state=installed()
    if not state['promoted']:
        raise RuntimeError('No persistent setup yet; --promote after successful test')
    if yes:
        if DEFAULT.exists() and MARK not in DEFAULT.read_text():
            raise RuntimeError('Default GRUB override changed; refusing to overwrite')
        write(DEFAULT,grub_default())
    else:
        if DEFAULT.exists() and MARK not in DEFAULT.read_text():
            raise RuntimeError('GRUB override not owned')
        DEFAULT.unlink(missing_ok=True)
    cmd(['update-grub'],timeout=160)
    print('eGPU boot is now '+('DEFAULT' if yes else 'DISABLED; stock Ubuntu is default')+'.')


def reset_guard():
    installed()
    if GUARD.exists():
        try:marker=json.loads(GUARD.read_text())
        except (ValueError,OSError):raise RuntimeError('Guard unreadable; inspect manually')
        if marker.get('boot_id')==boot_id():
            raise RuntimeError('Guard is from current boot; reboot before clearing it')
    GUARD.unlink(missing_ok=True)
    print('Recovery guard cleared. Only retry after reviewing failure logs.')


def uninstall():
    state=installed()
    check_model()
    print('Uninstall will return stock Ubuntu as default and remove only our named files.')
    print('Loaded GPU drivers remain running until reboot; no live GPU removal.')
    if input('Type REMOVE to uninstall: ').strip()!='REMOVE':
        print('Cancelled');return
    if next_entry()==ID:cmd(['grub-editenv',GRUB_ENV,'unset','next_entry'])
    cleanup_files()
    unpin_kernel(state)
    print('Removed eGPU Lab fresh boot configuration. Stock Ubuntu is default.')
    print('mbp132-support package, keyboard, Touch Bar, Wi-Fi and audio untouched.')


def main():
    if os.geteuid()!=0:raise RuntimeError('Run with sudo')
    parser=argparse.ArgumentParser(description='MacBookPro13,2 standalone eGPU Lab beta')
    parser.add_argument('--efi-file',help='Local upstream apple_set_os.efi v1 (if no internet)')
    args,extra=parser.parse_known_args()
    if len(extra)>1:
        parser.error('Please specify exactly one action')
    action=extra[0] if extra else '--status'
    if action not in ('--boot','--check','--prepare','--status','--report',
                      '--promote','--retest','--disable','--enable',
                      '--reset-guard','--uninstall'):
        parser.error('Unknown action: '+action)
    if args.efi_file and action!='--prepare':
        parser.error('--efi-file is only valid with --prepare')
    if action=='--boot':return boot_repair()
    if action=='--check':
        entry=safe_preflight()
        print('CHECK PASSED: compatible hardware/kernel/GRUB and stock Ubuntu setup.')
        print('Root filesystem: '+cmd(['findmnt','-n','-o','SOURCE','-T','/'])[1])
        print('EFI system partition: '+cmd(['findmnt','-n','-o','SOURCE','-T',ESP])[1])
        print('GRUB entry preview: '+entry.splitlines()[0])
        print('No files changed. Prepare with --prepare.')
    elif action=='--prepare':prepare(args.efi_file)
    elif action=='--status':status()
    elif action=='--report':report()
    elif action=='--promote':promote()
    elif action=='--retest':retest()
    elif action=='--disable':set_default(False)
    elif action=='--enable':set_default(True)
    elif action=='--reset-guard':reset_guard()
    elif action=='--uninstall':uninstall()
    else:raise RuntimeError('Actions: --check --prepare --report --promote --retest --status --disable --enable --reset-guard --uninstall')
    return 0


# Byte-for-byte C source from successful v0.5.1 and v0.5.2 tests.
C_SOURCE = '// SPDX-License-Identifier: GPL-2.0\n#include <linux/module.h>\n#include <linux/pci.h>\n#include <linux/ioport.h>\n#include <linux/dmi.h>\n#include <linux/string.h>\n#include <linux/errno.h>\n\n#define TARGET_START 0xcc000000ULL\n#define TARGET_END   0xdfffffffULL\n#define MAX_BRIDGES  12\n#define MAX_CLAIMS   64\n#define PREF (PCI_BRIDGE_RESOURCES + 2)\n\nstatic char gpu_addr[24] = "";\nmodule_param_string(gpu_addr, gpu_addr, sizeof(gpu_addr), 0444);\nMODULE_PARM_DESC(gpu_addr, "Exact GPU PCI address from sysfs, e.g. 0000:44:00.0");\n\nstatic struct pci_dev *chain[MAX_BRIDGES]; // leaf -> root\nstatic struct resource *old_claims[MAX_CLAIMS]; // postorder, leaves first\nstatic struct pci_dev *expected_gpu; // exactly 1002:73bf, verified unbound\nstatic int nchain, nclaims;\n\nstatic int walk_claims(struct resource *root, int depth)\n{\n    struct resource *child;\n    int err;\n    if (depth > MAX_CLAIMS || nclaims >= MAX_CLAIMS)\n        return -E2BIG;\n    for (child = root->child; child; child = child->sibling) {\n        err = walk_claims(child, depth + 1);\n        if (err) return err;\n    }\n    /* EFI trial can assign only this Radeon BAR2 before our repair.\n     * We must release it before its enclosing bridge windows. Refuse to\n     * touch ANY other endpoint resource: notably BAR5 and unrelated devices.\n     * PCI_COMMAND_MEMORY and MASTER are cleared before the release loop.\n     */\n    if (expected_gpu && root == &expected_gpu->resource[2]) {\n        if (!root->parent || root->child ||\n            resource_size(root) != 0x00200000ULL ||\n            !(root->flags & IORESOURCE_MEM) ||\n            !(root->flags & IORESOURCE_PREFETCH) ||\n            !(root->flags & IORESOURCE_MEM_64))\n            return -EBUSY;\n        pr_info("egpu_hotfix: permitted specific unbound GPU BAR2 leaf %pR\\n", root);\n        old_claims[nclaims++] = root;\n        return 0;\n    }\n    // Only bridge windows, or the exact validated BAR2, may be moved.\n    if (!root->name || strncmp(root->name, "PCI Bus ", 8)) {\n        pr_err("egpu_hotfix: refusing to disrupt active resource %pR (%s)\\n",\n               root, root->name ? root->name : "unnamed");\n        return -EBUSY;\n    }\n    old_claims[nclaims++] = root;\n    return 0;\n}\n\n/*\n * On this machine Linux has already tried and failed to assign the Navi 21\n * 256 MiB framebuffer BAR and 2 MiB doorbell BAR before our script starts.\n * Some 7.x kernels drop the *size and flags*, not just the address, on\n * failure.  Restore their known sizes only for the exact GPU model and only\n * after checking that neither has a live parent resource.\n *\n * pci_assign_resource() can then allocate and program the BAR in the newly\n * constructed bridge window. No hand-assigned BAR addresses are needed.\n */\nstatic int validate_gpu_bars(struct pci_dev *gpu)\n{\n    const int indices[] = { 0, 2 };\n    const resource_size_t sizes[] = { 0x10000000ULL, 0x00200000ULL };\n    int n;\n    for (n = 0; n < 2; n++) {\n        struct resource *r = &gpu->resource[indices[n]];\n        if (r->parent) {\n            /* BAR2 may already be allocated by EFI; nothing else may be. */\n            if (indices[n] != 2 || r->child ||\n                resource_size(r) != sizes[n] ||\n                (r->start & (sizes[n] - 1)) ||\n                !(r->flags & IORESOURCE_MEM) ||\n                !(r->flags & IORESOURCE_PREFETCH) ||\n                !(r->flags & IORESOURCE_MEM_64) ||\n                (r->flags & (IORESOURCE_UNSET | IORESOURCE_PCI_FIXED))) {\n                pr_err("egpu_hotfix: BAR%d unexpected claimed resource %pR; stop\\n",\n                       indices[n], r);\n                return -EBUSY;\n            }\n            pr_info("egpu_hotfix: BAR2 allocated by firmware/kernel: %pR (allow relocation after tree preflight)\\n", r);\n            continue;\n        }\n        if (r->flags & (IORESOURCE_IO | IORESOURCE_PCI_FIXED)) {\n            pr_err("egpu_hotfix: unexpected BAR%d flags: %lx\\n",\n                   indices[n], r->flags);\n            return -EINVAL;\n        }\n        if (r->flags && r->start && resource_size(r) != sizes[n]) {\n            pr_err("egpu_hotfix: unexpected BAR%d resource: %pR\\n",\n                   indices[n], r);\n            return -EINVAL;\n        }\n        pr_info("egpu_hotfix: BAR%d initial resource %pR, expected size %pa\\n",\n                indices[n], r, &sizes[n]);\n    }\n    return 0;\n}\n\nstatic void restore_gpu_bar_sizes(struct pci_dev *gpu)\n{\n    const int indices[] = { 0, 2 };\n    const resource_size_t sizes[] = { 0x10000000ULL, 0x00200000ULL };\n    int n;\n    for (n = 0; n < 2; n++) {\n        struct resource *r = &gpu->resource[indices[n]];\n        r->start = 0;\n        r->end = sizes[n] - 1;\n        r->flags = IORESOURCE_MEM | IORESOURCE_PREFETCH | IORESOURCE_MEM_64 |\n                   IORESOURCE_SIZEALIGN | IORESOURCE_UNSET;\n        if (!r->name) r->name = pci_name(gpu);\n        pr_info("egpu_hotfix: restored GPU BAR%d size %pa for allocator\\n",\n                indices[n], &sizes[n]);\n    }\n}\n\nstatic bool on_path(struct resource *r)\n{\n    int i;\n    for (i = 0; i < nchain; ++i)\n        if (r == &chain[i]->resource[PREF]) return true;\n    return false;\n}\n\nstatic int set_bridge_pref(struct pci_dev *dev)\n{\n    u16 base_old, cmd;\n    u32 x;\n    u32 kind;\n    int ret;\n    struct resource *r = &dev->resource[PREF];\n\n    pci_read_config_word(dev, PCI_PREF_MEMORY_BASE, &base_old);\n    // A PCI-to-PCI bridge may advertise 32-bit or 64-bit prefetchable windows.\n    kind = base_old & PCI_PREF_RANGE_TYPE_MASK;\n    x = ((TARGET_START >> 16) & 0xfff0) | (TARGET_END & 0xfff00000);\n    x |= kind | (kind << 16);\n    pci_write_config_dword(dev, PCI_PREF_LIMIT_UPPER32, 0);\n    pci_write_config_dword(dev, PCI_PREF_MEMORY_BASE, x);\n    pci_write_config_dword(dev, PCI_PREF_BASE_UPPER32, 0);\n    pci_write_config_dword(dev, PCI_PREF_LIMIT_UPPER32, 0);\n\n    // Claim the window in Linux\'s hierarchical resource tree.\n    r->start = TARGET_START;\n    r->end = TARGET_END;\n    r->flags &= ~(IORESOURCE_UNSET | IORESOURCE_DISABLED | IORESOURCE_MEM_64);\n    r->flags |= IORESOURCE_MEM | IORESOURCE_PREFETCH;\n    if (kind == PCI_PREF_RANGE_TYPE_64)\n        r->flags |= IORESOURCE_MEM_64;\n    pci_read_config_word(dev, PCI_COMMAND, &cmd);\n    if (!(cmd & PCI_COMMAND_MEMORY))\n        pci_write_config_word(dev, PCI_COMMAND, cmd | PCI_COMMAND_MEMORY);\n    pr_info("egpu_hotfix: bridge %s now pref %pR\\n", pci_name(dev), r);\n    ret = 0;\n    return ret;\n}\n\nstatic int __init hotfix_init(void)\n{\n    struct pci_dev *gpu, *p, *root;\n    struct resource *topr, *parent, *res;\n    struct resource probe = {\n       .name = "MacBook eGPU collision preflight",\n       .start = TARGET_START,\n       .end = TARGET_END,\n       .flags = IORESOURCE_MEM | IORESOURCE_PREFETCH,\n    };\n    int i, ret;\n    u16 cmd;\n\n    if (!dmi_match(DMI_PRODUCT_NAME, "MacBookPro13,2")) {\n        pr_err("egpu_hotfix: only MacBookPro13,2 supported\\n");\n        return -ENODEV;\n    }\n    if (!*gpu_addr) return -EINVAL;\n    pci_lock_rescan_remove();\n    gpu = pci_get_device(0x1002, 0x73bf, NULL);\n    if (!gpu) {\n        pci_unlock_rescan_remove();\n        return -ENODEV;\n    }\n    if (strcmp(gpu_addr, pci_name(gpu))) {\n        pr_err("egpu_hotfix: GPU BDF mismatch %s vs %s\\n", gpu_addr, pci_name(gpu));\n        ret = -ENODEV;\n        goto out_gpu;\n    }\n    expected_gpu = gpu;\n    if (gpu->driver) {\n        pr_err("egpu_hotfix: GPU already bound to a driver, abort\\n");\n        ret = -EBUSY;\n        goto out_gpu;\n    }\n    ret = validate_gpu_bars(gpu);\n    if (ret) goto out_gpu;\n    p = gpu->bus->self;\n    while (p && nchain < MAX_BRIDGES) {\n        if ((p->class >> 8) != PCI_CLASS_BRIDGE_PCI) {\n            ret = -EINVAL;\n            goto out_gpu;\n        }\n        chain[nchain++] = p;\n        if (pci_is_root_bus(p->bus)) break;\n        p = p->bus->self;\n    }\n    if (!p || !pci_is_root_bus(p->bus) || nchain < 3) {\n        pr_err("egpu_hotfix: no validated root bridge\\n");\n        ret = -EINVAL;\n        goto out_gpu;\n    }\n    root = chain[nchain - 1];\n    topr = &root->resource[PREF];\n    parent = topr->parent;\n    if (!parent || parent->start > TARGET_START || parent->end < TARGET_END) {\n        pr_err("egpu_hotfix: root has no suitable parent PCI memory window\\n");\n        ret = -ENOSPC;\n        goto out_gpu;\n    }\n    if (TARGET_START & 0xfffff || (TARGET_END & 0xfffff) != 0xfffff) {\n        ret = -EINVAL; goto out_gpu;\n    }\n    /* A claimed BAR2 must be an actual descendant of the prefetchable\n     * root window we intend to move. Refuse surprising parentage.\n     */\n    if (gpu->resource[2].parent) {\n        struct resource *q = &gpu->resource[2];\n        bool found = false;\n        while (q) {\n            if (q == topr) { found = true; break; }\n            q = q->parent;\n        }\n        if (!found) {\n            pr_err("egpu_hotfix: BAR2 outside target PCI bridge tree, stop\\n");\n            ret = -EXDEV;\n            goto out_gpu;\n        }\n    }\n    // Reserve-and-release candidate to ensure the region is actually free.\n    if (request_resource(parent, &probe)) {\n        pr_err("egpu_hotfix: target range %pR is already allocated\\n", &probe);\n        ret = -EBUSY;\n        goto out_gpu;\n    }\n    release_resource(&probe);\n    for (i = 0; i < nchain; i++) {\n        p = chain[i];\n        pr_info("egpu_hotfix: chain[%d] = %s pref=%pR\\n",\n                i, pci_name(p), &p->resource[PREF]);\n    }\n    ret = walk_claims(topr, 0);\n    if (ret) goto out_gpu;\n    // No other mapped endpoint may occupy any existing PREF resource to be moved.\n    // At this point our preflight is over. Reboot restores original firmware windows.\n    pci_read_config_word(gpu, PCI_COMMAND, &cmd);\n    pci_write_config_word(gpu, PCI_COMMAND,\n                          cmd & ~(PCI_COMMAND_MEMORY | PCI_COMMAND_IO | PCI_COMMAND_MASTER));\n    for (i = 0; i < nclaims; ++i) {\n        res = old_claims[i];\n        if (res->parent && release_resource(res)) {\n            pr_err("egpu_hotfix: release_resource failed at %pR, reboot required\\n", res);\n            ret = -EIO; goto out_gpu;\n        }\n    }\n    // Old empty sibling hotplug reservations cannot remain registered at b0..bd.\n    for (i = 0; i < nclaims; ++i) {\n        res = old_claims[i];\n        if (!on_path(res)) {\n            res->start = 0;\n            res->end = 0;\n            res->flags |= IORESOURCE_UNSET | IORESOURCE_DISABLED;\n        }\n    }\n    // root -> leaf: reprogram every bridge, then claim it beneath its parent.\n    for (i = nchain - 1; i >= 0; --i) {\n        p = chain[i];\n        res = &p->resource[PREF];\n        ret = set_bridge_pref(p);\n        if (ret) goto out_gpu;\n        if (request_resource(parent, res)) {\n            pr_err("egpu_hotfix: request_resource failed for %s, reboot required\\n",\n                    pci_name(p));\n            ret = -EBUSY; goto out_gpu;\n        }\n        parent = res;\n    }\n    restore_gpu_bar_sizes(gpu);\n    ret = pci_assign_resource(gpu, 0);\n    if (ret) { pr_err("egpu_hotfix: BAR0 allocation failed (%d)\\n", ret); goto out_gpu; }\n    ret = pci_assign_resource(gpu, 2);\n    if (ret) { pr_err("egpu_hotfix: BAR2 allocation failed (%d)\\n", ret); goto out_gpu; }\n    pr_info("egpu_hotfix: BAR0 %pR; BAR2 %pR; repairs applied\\n",\n            &gpu->resource[0], &gpu->resource[2]);\n    // No unload handler: the repaired resource tree must remain until reboot.\n    pci_dev_put(gpu);\n    pci_unlock_rescan_remove();\n    return 0;\nout_gpu:\n    pci_dev_put(gpu);\n    pci_unlock_rescan_remove();\n    return ret;\n}\n\nmodule_init(hotfix_init);\nMODULE_LICENSE("GPL");\nMODULE_AUTHOR("Experimental MacBookPro13,2 eGPU Lab");\nMODULE_DESCRIPTION("Runtime 32-bit Thunderbolt PCIe aperture repair for MacBookPro13,2");\n'

if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:print('Cancelled');sys.exit(130)
    except Exception as error:
        print('STOPPED:',error)
        if '--boot' in sys.argv:
            try:log(traceback.format_exc())
            except Exception:pass
        sys.exit(1)
