#!/usr/bin/env python3
"""Isolated development build: make the native GENI UART ICC closure built-in."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

WORK = Path('/work/r7-uart-icc-1248-20261129-01')
OLD = Path('/work/r7-psci-domains-1248-20261129-01')
SOURCE = Path('/work/r7-rpmh-clock-native-pgtable-cf805-01/linux')
RELEASE = '6.12.114-tb371fc-research7-rpmh-clock'
OUT = WORK / 'out'
REPORT = {'schema': 'tb371fc-r7-uart-icc-incremental-v1',
          'input_profile': 'r7-native-development-v1', 'status': 'building',
          'started_unix': time.time(), 'commands': [],
          'source': str(SOURCE), 'old_output': str(OLD / 'out'), 'new_output': str(OUT),
          'fresh_recipe_qualification_claimed': False, 'source_changes': False,
          'source_key_material_printed': False}


def identity(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': digest}


def run(name, argv):
    start = time.monotonic()
    with (WORK / (name + '.log')).open('wb') as log:
        result = subprocess.run([str(x) for x in argv], stdout=log, stderr=subprocess.STDOUT)
    REPORT['commands'].append({'name': name, 'argv': [str(x) for x in argv],
                              'exit_code': result.returncode, 'seconds': time.monotonic() - start})
    save('progress.json')
    if result.returncode:
        raise RuntimeError(f'{name} exited {result.returncode}; see its retained log')
    print(name, 'complete', flush=True)


def save(name):
    (WORK / name).write_text(json.dumps(REPORT, indent=2) + '\n')


def config(path):
    result = {}
    for line in path.read_text().splitlines():
        if line.startswith('CONFIG_'):
            key, value = line.split('=', 1)
            result[key] = value
        else:
            match = re.fullmatch(r'# (CONFIG_\w+) is not set', line)
            if match:
                result[match[1]] = 'n'
    return result


def main():
    if OUT.exists() or (WORK / 'modules').exists():
        raise RuntimeError('Fresh output required; refusing to reuse a partially built output')
    old_receipt = json.loads((OLD / 'result.json').read_text())
    old_artifacts = {name: identity(Path(row['path'])) for name, row in old_receipt['artifacts'].items()}
    assert old_artifacts == old_receipt['artifacts']
    REPORT['prior_build'] = identity(OLD / 'result.json')
    REPORT['prior_artifacts'] = old_artifacts
    paths = ('drivers/tty/serial/qcom_geni_serial.c', 'drivers/soc/qcom/qcom-geni-se.c',
             'drivers/interconnect/qcom/Kconfig', 'drivers/interconnect/qcom/icc-rpmh.c',
             'drivers/interconnect/qcom/bcm-voter.c', 'drivers/interconnect/qcom/sm8250.c',
             'drivers/clk/clk.c')
    REPORT['dependency_sources'] = {rel: identity(SOURCE / rel) for rel in paths}
    previous = config(OLD / 'out/.config')
    old_certificate = identity(OLD / 'out/certs/signing_key.x509')['sha256']
    run('copy-build-cache', ['cp', '-a', '--reflink=auto', OLD / 'out', OUT])
    run('enable-uart-icc-providers', [SOURCE / 'scripts/config', '--file', OUT / '.config',
                                    '--enable', 'INTERCONNECT_QCOM',
                                    '--enable', 'INTERCONNECT_QCOM_SM8250'])
    make = ['make', '-C', SOURCE, 'O=' + str(OUT), 'KCONFIG_CONFIG=.config',
            'ARCH=arm64', 'LLVM=1', 'CC=clang --sysroot=/work/research5-services/target-sysroot']
    run('olddefconfig', make + ['olddefconfig'])
    current = config(OUT / '.config')
    delta = {key: {'before': previous.get(key), 'after': current.get(key)}
             for key in previous.keys() | current.keys() if previous.get(key) != current.get(key)}
    required = {'CONFIG_INTERCONNECT_QCOM', 'CONFIG_INTERCONNECT_QCOM_SM8250',
                'CONFIG_INTERCONNECT_QCOM_BCM_VOTER', 'CONFIG_INTERCONNECT_QCOM_RPMH_POSSIBLE',
                'CONFIG_INTERCONNECT_QCOM_RPMH'}
    assert set(delta) == required and all(row == {'before': 'm', 'after': 'y'} for row in delta.values()), delta
    REPORT['config_changes'] = delta
    for name in ('SERIAL_QCOM_GENI', 'SERIAL_QCOM_GENI_CONSOLE', 'QCOM_GENI_SE',
                 'QCOM_COMMAND_DB', 'QCOM_RPMH', 'QCOM_RPMHPD', 'SM_GCC_8250',
                 'PINCTRL_SM8250', 'PM_OPP'):
        assert current['CONFIG_' + name] == 'y', name
    run('kernel-and-modules', make + ['-j4', 'Image', 'modules'])
    assert (OUT / 'include/config/kernel.release').read_text().strip() == RELEASE
    assert identity(OUT / 'certs/signing_key.x509')['sha256'] == old_certificate
    artifacts = WORK / 'artifacts'
    artifacts.mkdir()
    for name, source in (('Image', OUT / 'arch/arm64/boot/Image'), ('kernel.config', OUT / '.config'),
                         ('System.map', OUT / 'System.map'), ('signing-cert.der', OUT / 'certs/signing_key.x509')):
        shutil.copyfile(source, artifacts / name)
    REPORT['artifacts'] = {p.name: identity(p) for p in artifacts.iterdir()}
    run('modules-install', make + ['INSTALL_MOD_PATH=' + str(WORK / 'modules'),
                                  'INSTALL_MOD_STRIP=1', 'modules_install'])
    module_root = WORK / 'modules/lib/modules' / RELEASE
    module_paths = sorted(str(p.relative_to(module_root)) for p in module_root.rglob('*.ko'))
    old_root = OLD / 'modules/lib/modules' / RELEASE
    old_paths = {str(p.relative_to(old_root)) for p in old_root.rglob('*.ko')}
    removed = old_paths - set(module_paths)
    expected_removed = {'kernel/drivers/interconnect/qcom/' + name + '.ko'
                        for name in ('interconnect_qcom', 'icc-bcm-voter', 'icc-rpmh', 'qnoc-sm8250')}
    assert removed == expected_removed and not set(module_paths) - old_paths, removed
    assert removed <= set((module_root / 'modules.builtin').read_text().splitlines())
    REPORT['module_count'] = len(module_paths)
    REPORT['newly_builtin_modules'] = sorted(removed)
    expected = WORK / 'expected-module-paths.json'
    expected.write_text(json.dumps(module_paths, indent=2) + '\n')
    run('same-build-module-abi', ['python3', '-B',
        '/work/native-pgtable-cf805-20261128/scripts/research/system-kernel/research7-rpmh-clock/verify_module_abi.py',
        '--modules', module_root, '--release', RELEASE, '--symvers', OUT / 'Module.symvers',
        '--expected-paths', expected, '--output', WORK / 'module-abi.json'])
    run('new-module-signatures', ['python3', '-B',
        '/work/native-pgtable-cf805-20261128/scripts/research/display/verify_module_signatures.py',
        '--modules', WORK / 'modules', '--certificate', artifacts / 'signing-cert.der',
        '--expected-count', str(len(module_paths)), '--output', WORK / 'module-signatures.json'])
    assert {name: identity(Path(row['path'])) for name, row in old_artifacts.items()} == old_artifacts
    assert {rel: identity(SOURCE / rel) for rel in paths} == REPORT['dependency_sources']
    REPORT.update(status='built-and-modules-verified', original_artifacts_unchanged=True,
                  certificate_unchanged=True, dependency_sources_unchanged=True)


if __name__ == '__main__':
    WORK.mkdir(exist_ok=True)
    try:
        main()
    except BaseException as exc:
        REPORT['status'] = 'failed'
        REPORT['error'] = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        REPORT['finished_unix'] = time.time()
        save('result.json')
