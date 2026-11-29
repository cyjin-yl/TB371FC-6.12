#!/usr/bin/env python3
"""Construct fresh diagnostic R7 media with modules from the running kernel build."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import time

WORK = Path('/work/r7-uart-icc-media-1248-20261129-02')
OLD = Path('/work/fedora-r7-system-native-pgtable-cf805-01')
BUILD = Path('/work/r7-uart-icc-1248-20261129-01')
DT = Path('/work/r7-debug-uart-dtb-1248-20261129-02')
FIX = Path('/work/r7-init-bootstrap-1248-20261129-02')
RELEASE = '6.12.114-tb371fc-research7-rpmh-clock'
PREFIX = 'usr/lib/modules/' + RELEASE + '/'
NEW_MODULES = BUILD / 'modules/lib/modules' / RELEASE
SOURCE_IMAGE = OLD / 'fedora45-research7-rpmh-clock.ext4'
IMAGE = WORK / 'fedora45-r7-uart-icc-same-build.ext4'
REPORT = {'schema': 'tb371fc-native-development-media-v1',
          'input_profile': 'r7-native-development-v1', 'status': 'constructing',
          'commands': [], 'runtime_verified': False, 'physical_hardware_tested': False}


def need(value, message):
    if not value:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    with path.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': sha}


def fingerprint(path):
    s = path.stat()
    return {key: getattr(s, key) for key in
            ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')}


def run(name, argv, env=None, okay=(0,)):
    start = time.monotonic()
    p = subprocess.run([str(a) for a in argv], capture_output=True, env=env)
    (WORK / (name + '.stdout')).write_bytes(p.stdout)
    (WORK / (name + '.stderr')).write_bytes(p.stderr)
    REPORT['commands'].append({'name': name, 'argv': [str(a) for a in argv],
                               'returncode': p.returncode, 'seconds': time.monotonic() - start})
    need(p.returncode in okay, name + ': ' + p.stderr.decode(errors='replace')[-2000:])
    return p


def cpio_entries(raw):
    offset = 0
    entries = []
    while True:
        start = offset
        header = raw[offset:offset + 110]
        need(header[:6] == b'070701', 'expected newc archive')
        fields = [int(header[6+i*8:14+i*8], 16) for i in range(13)]
        offset += 110
        namebytes = raw[offset:offset + fields[11]]
        name = namebytes.rstrip(b'\0').decode()
        offset = (offset + fields[11] + 3) & ~3
        data = raw[offset:offset + fields[6]]
        offset = (offset + fields[6] + 3) & ~3
        entries.append((name, fields, namebytes, data, raw[start:offset]))
        if name == 'TRAILER!!!':
            need(not any(raw[offset:]), 'nonzero archive trailing data')
            return entries


def target_depmod(name, staged):
    wrapper = ['/work/fedora-proot-src/src/proot', '-0', '-r', str(OLD / 'rootfs'),
               '-q', '/usr/bin/qemu-aarch64', '-b', '/proc', '-b', '/dev/null',
               '-b', '/dev/zero', '-b', '/dev/random', '-b', '/dev/urandom',
               '-b', str(staged) + ':/usr/lib/modules/' + RELEASE, '-w', '/',
               '/usr/sbin/depmod', '-a', RELEASE]
    env = dict(os.environ, LD_LIBRARY_PATH='/work/fedora-host-tools/unpacked/usr/lib/x86_64-linux-gnu',
               SYSTEMD_OFFLINE='1', TMPDIR='/var/tmp', TMP='/var/tmp', TEMP='/var/tmp')
    p = run(name, wrapper, env=env)
    need(not p.stderr, 'target depmod warnings: ' + p.stderr.decode(errors='replace'))


def debugfs(request, image=SOURCE_IMAGE):
    p = subprocess.run(['/usr/sbin/debugfs', '-R', request, str(image)], capture_output=True)
    need(p.returncode == 0, 'debugfs failed: ' + request)
    return p.stdout


def extract_btf(source, destination):
    with source.open('rb') as stream:
        header = stream.read(64)
        need(header[:6] == b'\x7fELF\x02\x01', 'expected little-endian ELF64 vmlinux')
        shoff = struct.unpack_from('<Q', header, 40)[0]
        size, count, strings_index = struct.unpack_from('<HHH', header, 58)
        need(size == 64 and 0 < strings_index < count, 'unexpected ELF section table')
        stream.seek(shoff)
        sections = [struct.unpack('<IIQQQQIIQQ', stream.read(size)) for _ in range(count)]
        strings = sections[strings_index]
        stream.seek(strings[4]); names = stream.read(strings[5])
        targets = [s for s in sections if names[s[0]:].split(b'\0', 1)[0] == b'.BTF']
        need(len(targets) == 1, 'expected one kernel BTF section')
        stream.seek(targets[0][4]); data = stream.read(targets[0][5])
        need(len(data) == targets[0][5], 'kernel BTF section truncated')
        destination.write_bytes(data)


def main():
    started = time.monotonic()
    need(not IMAGE.exists(), 'new output image already exists')
    original_stat = fingerprint(SOURCE_IMAGE)
    REPORT['source_rootfs'] = {**identity(SOURCE_IMAGE), 'fingerprint': original_stat}
    need(REPORT['source_rootfs']['sha256'] ==
         '26f53ce8ea9d2d1108d80f7f2781e9f7aa3cffb60bfd7512ec33884db6693162',
         'source rootfs differs from completed boot input')
    build = json.loads((BUILD / 'validated-result.json').read_text())
    need(build['status'] == 'built-and-modules-verified', 'kernel validation incomplete')
    REPORT['kernel_build'] = identity(BUILD / 'validated-result.json')
    REPORT['kernel'] = identity(BUILD / 'artifacts/Image')
    REPORT['signatures'] = identity(BUILD / 'module-signatures.json')
    dt = json.loads((DT / 'result.json').read_text())
    need(identity(Path(dt['dtb']['path'])) == dt['dtb'], 'derived UART DT changed')
    need(dt['all_other_properties_and_nodes_unchanged'], 'DT delta unverified')
    REPORT['derived_debug_uart_dtb'] = identity(DT / 'result.json')
    init_info = json.loads((FIX / 'build-result.json').read_text())
    previous_image = FIX / 'initramfs-native-optional-audit.img'
    need(identity(previous_image) == init_info['initramfs'], 'optional-audit initrd changed')
    early = (OLD / 'initramfs-production-early.cpio').read_bytes()
    packed = previous_image.read_bytes()
    need(packed.startswith(early), 'early prefix differs')
    entries = cpio_entries(gzip.decompress(packed[len(early):]))
    previous_archive_modules = {name[len(PREFIX):] for name, _, _, _, _ in entries
                                if name.startswith(PREFIX) and name.endswith('.ko')}
    all_modules = {str(p.relative_to(NEW_MODULES)) for p in NEW_MODULES.rglob('*.ko')}
    old_module_paths = set(json.loads(Path(
        '/work/r7-rpmh-clock-native-pgtable-cf805-01/expected-module-paths.json').read_text()))
    need(all_modules == set(json.loads((BUILD / 'expected-module-paths.json').read_text())),
         'module path set differs from validated build')
    need(len(all_modules) == build['module_count'], 'module count differs from validated build')
    removed_modules = old_module_paths - all_modules
    need(removed_modules == set(build['newly_builtin_modules']), 'removed modules are not declared builtins')
    need(removed_modules <= set((NEW_MODULES / 'modules.builtin').read_text().splitlines()),
         'removed modules not in actual Kbuild builtin list')
    need(not (all_modules - old_module_paths), 'new module paths require explicit file metadata')
    need(previous_archive_modules <= old_module_paths, 'archive has foreign module')
    archive_modules = previous_archive_modules & all_modules
    removed_archive_members = {PREFIX + rel for rel in previous_archive_modules - archive_modules}
    full = WORK / 'root-modules'
    subset = WORK / 'initrd-modules'
    full.mkdir(); subset.mkdir()
    # Install only public modules/Kbuild metadata; never copy the build symlink or keys.
    for rel in sorted(all_modules):
        dest = full / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(NEW_MODULES / rel, dest)
        if rel in archive_modules:
            dest = subset / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(NEW_MODULES / rel, dest)
    for name in ('modules.order', 'modules.builtin', 'modules.builtin.modinfo'):
        shutil.copyfile(NEW_MODULES / name, full / name)
        shutil.copyfile(NEW_MODULES / name, subset / name)
    target_depmod('root-target-depmod', full)
    target_depmod('initrd-target-depmod', subset)
    REPORT['module_count'] = len(all_modules)
    REPORT['initrd_module_count'] = len(archive_modules)
    REPORT['previous_module_count'] = len(old_module_paths)
    REPORT['previous_initrd_module_count'] = len(previous_archive_modules)
    REPORT['newly_builtin_modules'] = sorted(removed_modules)
    REPORT['modules'] = {rel: identity(full / rel) for rel in sorted(all_modules)}
    replacements = {}
    changed = []
    pieces = []
    for name, fields, namebytes, payload, original in entries:
        if name in removed_archive_members:
            need(stat.S_ISREG(fields[1]) and fields[4] == 1, 'removed module shape differs')
            continue
        candidate = subset / name[len(PREFIX):] if name.startswith(PREFIX) else None
        if candidate is not None and stat.S_ISREG(fields[1]):
            need(candidate.is_file(), 'new archive module file missing: ' + name)
            new = candidate.read_bytes()
            if new != payload:
                need(fields[4] == 1, 'module file has unexpected hardlinks')
                f = fields.copy(); f[6] = len(new)
                data = b'070701' + b''.join(('%08x' % v).encode() for v in f) + namebytes
                data += b'\0' * ((-len(data)) % 4)
                data += new + b'\0' * ((-len(new)) % 4)
                pieces.append(data); changed.append(name)
                replacements[name] = digest(new)
                continue
        pieces.append(original)
    payload = b''.join(pieces)
    payload += b'\0' * ((-len(payload)) % 512)
    after = cpio_entries(payload)
    retained_entries = [entry for entry in entries if entry[0] not in removed_archive_members]
    need(len(after) == len(retained_entries), 'archive inventory differs')
    for before, now in zip(retained_entries, after):
        need(before[0] == now[0], 'archive ordering differs')
        if before[0] not in replacements:
            need(before == now, 'unrelated archive member changed')
    initrd = WORK / 'initramfs-r7-uart-icc-same-build.img'
    initrd.write_bytes(early + gzip.compress(payload, compresslevel=9, mtime=0))
    REPORT['initrd'] = identity(initrd)
    REPORT['initrd_changed_members'] = changed
    REPORT['initrd_removed_builtin_module_members'] = sorted(removed_archive_members)
    REPORT['early_init_unchanged_from_optional_audit_build'] = True
    REPORT['non_module_archive_members_unchanged'] = True
    print('INITRD_BUILT', REPORT['initrd'], flush=True)
    # New ext4 copy retains the complete filesystem, labels and existing file contents.
    run('copy-rootfs', ['cp', '-a', '--reflink=auto', '--sparse=always', SOURCE_IMAGE, IMAGE])
    replace = {PREFIX + str(p.relative_to(full)): p for p in full.rglob('*') if p.is_file()}
    metadata = 'usr/share/tb371fc/' + RELEASE + '/'
    for name, target in [('Image', 'boot/Image-' + RELEASE),
                         ('kernel.config', 'boot/config-' + RELEASE),
                         ('System.map', 'boot/System.map-' + RELEASE)]:
        replace[target] = BUILD / 'artifacts' / name
    replace['boot/dtb-' + RELEASE + '/qcom/sm8250-lenovo-tb371fc.dtb'] = Path(dt['dtb']['path'])
    btf = WORK / 'kernel.btf'
    extract_btf(BUILD / 'out/vmlinux', btf)
    replace[metadata + 'kernel.btf'] = btf
    replace[metadata + 'Module.symvers'] = BUILD / 'out/Module.symvers'
    replace[metadata + 'module-signatures.json'] = BUILD / 'module-signatures.json'
    abi = WORK / 'module-abi.json'
    run('same-build-module-abi', ['python3', '-B',
        BUILD / 'verify_module_abi.py',
        '--modules', NEW_MODULES, '--release', RELEASE, '--symvers', BUILD / 'out/Module.symvers',
        '--expected-paths', BUILD / 'expected-module-paths.json',
        '--expected-count', str(len(all_modules)),
        '--output', abi])
    replace[metadata + 'module-abi.json'] = abi
    sums = WORK / 'modules.SHA256SUMS'
    sums.write_text(''.join(REPORT['modules'][rel]['sha256'] + '  ' + rel + '\n' for rel in sorted(all_modules)))
    replace[metadata + 'modules.SHA256SUMS'] = sums
    runtime_raw = debugfs('cat /usr/share/tb371fc/runtime.json')
    runtime = json.loads(runtime_raw)
    runtime['input_profile'] = 'r7-native-development-v1'
    runtime['development_kernel_build'] = REPORT['kernel_build']
    runtime['previous_runtime_manifest_sha256'] = digest(runtime_raw)
    runtime['previous_qualification_applies_to_new_artifacts'] = False
    runtime['runtime_module_loading_verified'] = False
    runtime['module_count'] = len(all_modules)
    runtime['development_debug_uart_dtb'] = REPORT['derived_debug_uart_dtb']
    runtime['newly_builtin_modules'] = sorted(removed_modules)
    for rel in sorted(removed_modules):
        need(PREFIX + rel in runtime['runtime_files'], 'missing old runtime module entry')
        del runtime['runtime_files'][PREFIX + rel]
    for target, source in replace.items():
        runtime['runtime_files'][target] = identity(source)['sha256']
    runtime_file = WORK / 'runtime.json'
    runtime_file.write_text(json.dumps(runtime, sort_keys=True, indent=2) + '\n')
    replace['usr/share/tb371fc/runtime.json'] = runtime_file
    attrs = WORK / 'xattrs'; attrs.mkdir()
    changes = []
    commands = ['rm /' + PREFIX + rel for rel in sorted(removed_modules)]
    removed_files = []
    for rel in sorted(removed_modules):
        target = PREFIX + rel
        info = debugfs('stat /' + target).decode()
        need('Type: regular' in info, 'removed module is not a regular file')
        removed_files.append({'path': target, 'reason': 'now built into this kernel',
                              'previous_sha256': digest(debugfs('cat /' + target))})
    for index, (target, source) in enumerate(sorted(replace.items())):
        info = debugfs('stat /' + target).decode()
        match = re.search(r'Type: regular\s+Mode:\s+(0[0-7]+)', info)
        need(match, 'target is not an existing regular file: ' + target)
        mode = int(match[1], 8) | stat.S_IFREG
        user = re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)', info)
        need(user, 'missing inode owner')
        attrnames = re.findall(r'^  ([\w.]+) \(\d+\) = ', info, re.M)
        need('security.selinux' in attrnames, 'missing preserved SELinux label: ' + target)
        row = {'path': target, 'input': identity(source), 'mode': mode,
               'uid': int(user[1]), 'gid': int(user[2]), 'xattrs': {}}
        commands += ['rm /' + target, 'write ' + str(source) + ' /' + target,
                     'sif /' + target + ' mode 0' + format(mode, 'o'),
                     'sif /' + target + ' uid ' + user[1],
                     'sif /' + target + ' gid ' + user[2]]
        for key in attrnames:
            path = attrs / (str(index) + '-' + key)
            debugfs('ea_get -f ' + str(path) + ' /' + target + ' ' + key)
            need(path.is_file(), 'xattr extraction failed')
            row['xattrs'][key] = {'file': str(path), 'sha256': digest(path.read_bytes())}
            commands.append('ea_set -f ' + str(path) + ' /' + target + ' ' + key)
        changes.append(row)
    command_file = WORK / 'replace-files.debugfs'
    command_file.write_text('\n'.join(commands) + '\n')
    run('replace-rootfs-files', ['/usr/sbin/debugfs', '-w', '-f', command_file, IMAGE])
    for row in removed_files:
        lookup = subprocess.run(['/usr/sbin/debugfs', '-R', 'stat /' + row['path'], str(IMAGE)],
                                capture_output=True)
        need(lookup.returncode == 0 and not lookup.stdout and
             b'File not found by ext2_lookup' in lookup.stderr,
             'builtin module .ko remains in rootfs: ' + row['path'])
    for row in changes:
        target = row['path']
        need(digest(debugfs('cat /' + target, IMAGE)) == row['input']['sha256'], 'rootfs payload readback differs: ' + target)
        info = debugfs('stat /' + target, IMAGE).decode()
        mode = re.search(r'Type: regular\s+Mode:\s+(0[0-7]+)', info)
        need(mode and int(mode[1], 8) == stat.S_IMODE(row['mode']), 'mode readback differs')
        for key, attr in row['xattrs'].items():
            out = Path(attr['file'] + '.readback')
            debugfs('ea_get -f ' + str(out) + ' /' + target + ' ' + key, IMAGE)
            need(digest(out.read_bytes()) == attr['sha256'], 'xattr readback differs')
    run('rootfs-e2fsck', ['/usr/sbin/e2fsck', '-f', '-n', IMAGE])
    need(fingerprint(SOURCE_IMAGE) == original_stat, 'original rootfs changed')
    REPORT['rootfs_changed_files'] = changes
    REPORT['rootfs_removed_builtin_module_files'] = removed_files
    REPORT['rootfs'] = identity(IMAGE)
    REPORT['original_rootfs_unchanged'] = True
    REPORT['module_payloads_labels_and_modes_readback_verified'] = True
    REPORT['status'] = 'built-same-kernel-modules'
    REPORT['elapsed_seconds'] = time.monotonic() - started
    print('ROOTFS_BUILT', REPORT['rootfs'], flush=True)


if __name__ == '__main__':
    WORK.mkdir(exist_ok=True)
    try:
        main()
    except BaseException as exc:
        REPORT['status'] = 'failed'
        REPORT['error'] = str(exc)
        raise
    finally:
        (WORK / 'result.json').write_text(json.dumps(REPORT, sort_keys=True, indent=2) + '\n')
