#!/usr/bin/env python3
"""Isolate pinned dependency files and imported targets, retaining public SDK paths."""
import argparse, re, shutil, json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args();usr=a.root.resolve()/'usr'
# Keep ExecuTorch and its tokenizer API public. The dependency SDK is private.
inc=usr/'include/executorch/third-party';inc.mkdir(parents=True,exist_ok=True)
headers=['absl','re2','nlohmann','kai','cpuinfo.h','pthreadpool.h','fxdiv.h','xnnpack.h']
for name in headers:
    src=usr/'include'/name
    if src.exists(): shutil.move(src,inc/name)
lib=usr/'lib'; private=lib/'executorch-bundled';private.mkdir(exist_ok=True)
archives=[]
for f in lib.glob('*.a'):
    if f.name.startswith(('libabsl_', 'libxnnpack-microkernels')) or f.name in {'libXNNPACK.a','libcpuinfo.a','libpthreadpool.a','libkleidiai.a','libeigen_blas.a','libflatccrt.a','libre2.a','libsentencepiece.a','libexecutorch-pcre2-8.a','libregex_lookahead.a'}:
        archives.append(f.name);shutil.move(f,private/f.name)
# The test-only archive has no SDK export and all test executables are static.
(lib/'libtest_backend_compiler_lib.a').unlink(missing_ok=True)
# Object paths are namespaced too; their exports remain part of ExecuTorch.
objects=lib/'objects-Release'
if objects.exists():shutil.move(objects,private/objects.name)
# Remove redundant standalone discovery. cpuinfo is already in ExecuTorchTargets,
# re2 is already in tokenizers-targets, and KleidiAI in ExecuTorchTargets.
for d in [usr/'share/cpuinfo',lib/'cmake/re2',lib/'cmake/KleidiAI']:
    if d.exists(): shutil.rmtree(d)
# Abseil has its own target set: load it explicitly at its existing depth inside
# ExecuTorch's private metadata, never via global find_package(absl).
absl=lib/'cmake/absl'; dest=lib/'cmake/ExecuTorchBundled';dest.mkdir(exist_ok=True)
for f in absl.glob('abslTargets*.cmake'):shutil.move(f,dest/f.name)
shutil.rmtree(absl)
files=list((lib/'cmake').rglob('*.cmake'))
alltext='\n'.join(f.read_text() for f in files)
targets=re.findall(r'add_library\(([^\s)]+)',alltext)
def is_private(t):
    return t.startswith(('absl::','xnnpack-')) and t not in {'xnnpack_backend','xnnpack_schema'} or t in {'cpuinfo','pthreadpool','pthreadpool_interface','fxdiv','XNNPACK','kleidiai','eigen_blas','tokenizers::re2','tokenizers::sentencepiece-static','tokenizers::pcre2-8-static','tokenizers::regex_lookahead'}
mapping={t:'executorch_bundled::'+t.replace('::','_') for t in targets if is_private(t)}
pattern=re.compile(r'(?<![A-Za-z0-9_./+-])('+ '|'.join(re.escape(t) for t in sorted(mapping,key=len,reverse=True))+r')(?![A-Za-z0-9_:./+-])')
for f in files:
    s=f.read_text()
    s=pattern.sub(lambda m:mapping[m[0]],s)
    for old,new in mapping.items():
        s=s.replace('_cmake_import_check_files_for_'+old+' ', '_cmake_import_check_files_for_'+new+' ')
    for name in archives:s=s.replace('/lib/'+name,'/lib/executorch-bundled/'+name)
    s=s.replace('${TOKENIZERS_LIBDIR}/libsentencepiece.a', '${TOKENIZERS_LIBDIR}/executorch-bundled/libsentencepiece.a')
    s=s.replace('/lib/objects-Release/','/lib/executorch-bundled/objects-Release/')
    # Only dependency targets receive the private include directory. Public
    # headers that expose dependencies also receive it transitively below.
    s=s.replace('${_IMPORT_PREFIX}/include"','${_IMPORT_PREFIX}/include;${_IMPORT_PREFIX}/include/executorch/third-party"')
    if f.name=='tokenizers-config.cmake':
        s=s.replace('find_dependency(re2 REQUIRED)\nfind_dependency(absl REQUIRED)', 'find_dependency(Threads REQUIRED)\ninclude("${CMAKE_CURRENT_LIST_DIR}/../ExecuTorchBundled/abslTargets.cmake")')
    f.write_text(s)
# Transitive public headers use bundled JSON/threadpool etc. Keep that include
# root target-scoped, not a global compiler include or standalone package.
f=lib/'cmake/ExecuTorch/ExecuTorchTargets.cmake';s=f.read_text();s+='\nforeach(_et_target executorch_core executorch extension_threadpool custom_ops)\n  set_property(TARGET ${_et_target} APPEND PROPERTY INTERFACE_INCLUDE_DIRECTORIES "${CMAKE_CURRENT_LIST_DIR}/../../../include/executorch/third-party")\nendforeach()\n';f.write_text(s)
f=lib/'cmake/tokenizers/tokenizers-targets.cmake';s=f.read_text();s+='\nset_property(TARGET tokenizers::tokenizers APPEND PROPERTY INTERFACE_INCLUDE_DIRECTORIES "${CMAKE_CURRENT_LIST_DIR}/../../../include/executorch/third-party")\n';f.write_text(s)
(usr/'share/executorch').mkdir(parents=True,exist_ok=True)
(usr/'share/executorch/bundled-sdk-map.json').write_text(json.dumps({'headers':headers,'archives':sorted(archives),'targets':mapping},indent=2)+'\n')
