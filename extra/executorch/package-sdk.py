#!/usr/bin/env python3
"""Keep bundled PCRE2 private while installing the public ExecuTorch SDK in /usr."""
import argparse
from pathlib import Path
import shutil

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root', type=Path, required=True)
args = parser.parse_args()
root = args.root.resolve()
usr = root / 'usr'
# The bundled version is part of the tested tokenizer build. Do not substitute
# the system PCRE2 archive, or publish a second package's pcre2-dev interface.
private_include = usr / 'include/executorch/third-party/pcre2'
private_include.mkdir(parents=True, exist_ok=True)
shutil.move(usr / 'include/pcre2.h', private_include / 'pcre2.h')
shutil.move(usr / 'lib/libpcre2-8.a', usr / 'lib/libexecutorch-pcre2-8.a')
targets = usr / 'lib/cmake/tokenizers/tokenizers-targets.cmake'
text = targets.read_text()
marker = '  INTERFACE_COMPILE_DEFINITIONS "PCRE2_STATIC"'
assert text.count(marker) == 1, 'Missing tokenizer PCRE2 target'
targets.write_text(text.replace(marker, marker + '\n  INTERFACE_INCLUDE_DIRECTORIES "${_IMPORT_PREFIX}/include/executorch/third-party/pcre2"'))
release = usr / 'lib/cmake/tokenizers/tokenizers-targets-release.cmake'
text = release.read_text()
assert '/lib/libpcre2-8.a' in text, 'Missing tokenizer PCRE2 archive export'
release.write_text(text.replace('/lib/libpcre2-8.a', '/lib/libexecutorch-pcre2-8.a'))
for relative in ['bin/pcre2-config', 'include/pcre2posix.h', 'lib/libpcre2-posix.a',
                 'lib/pkgconfig/libpcre2-8.pc', 'lib/pkgconfig/libpcre2-posix.pc']:
    (usr / relative).unlink(missing_ok=True)
# Generated standalone PCRE2 discovery files describe a system PCRE2 package,
# not the private tokenizer dependency exported above.
for path in (usr / 'lib/cmake').glob('*[Pp][Cc][Rr][Ee]2*'):
    shutil.rmtree(path)

# Upstream also installs duplicate headers in lib. Keep their canonical include
# copies and point the legacy include-directory variable at the portable headers.
# Two operator libraries install Functions.h and NativeFunctions.h into lib, and
# CMake keeps whichever copy has the newer timestamp, so those are not compared.
assert (usr / 'lib/cpuinfo.h').read_bytes() == (usr / 'include/cpuinfo.h').read_bytes(), 'Unexpected header difference: cpuinfo.h'
for name in ('Functions.h', 'NativeFunctions.h'):
    assert (usr / 'include/executorch/kernels/portable' / name).is_file(), f'Missing portable {name}'
for name in ('Functions.h', 'NativeFunctions.h', 'cpuinfo.h'):
    (usr / 'lib' / name).unlink()
config = usr / 'lib/cmake/ExecuTorch/executorch-config.cmake'
text = config.read_text()
marker = '    ${_root}/lib\n)'
assert text.count(marker) == 1, 'Missing legacy include-directory entry'
config.write_text(text.replace(marker, '    ${_root}/include/executorch/kernels/portable\n)'))
