# ExecuTorch 1.3.1 for QNX 8

This package builds the ExecuTorch C++ runtime with the XNNPACK and Vulkan
backends, a static development SDK, and the upstream CTest suite. It builds
natively on QNX with `abuild` for aarch64 and x86_64.

Twelve upstream tests are not built. They load `.pte`/`.ptd` models that
ExecuTorch exports during the build with `torch.export`, and python3-pytorch
2.12.1 cannot be imported on QNX 8. `002-skip-exported-model-tests.patch` adds
the `EXECUTORCH_SKIP_EXPORTED_MODEL_TESTS` switch that leaves them out. The
remaining 78 tests run in `check()` and ship in `executorch-tests`.

## Packages

- `executorch`: `/usr/bin/executorch-runner`, the pinned source manifest, licenses
  and this guide.
- `executorch-dev`: public headers in `/usr/include/executorch`, static libraries
  in `/usr/lib`, and CMake exports in `/usr/lib/cmake/ExecuTorch`. Consumers use
  `find_package(ExecuTorch REQUIRED)` with the normal `/usr` prefix. Bundled
  dependency headers and libraries are private, under
  `/usr/include/executorch/third-party` and `/usr/lib/executorch-bundled`, and
  their imported CMake targets use the `executorch_bundled::` namespace. Bundled
  PCRE2 is `/usr/lib/executorch-bundled/libexecutorch-pcre2-8.a`. GoogleTest
  development files and PCRE2 tools and documentation are not packaged.
- `executorch-tests`: `/usr/bin/executorch-tests`, the generated CTest
  definitions under `/usr/lib/executorch-tests`, the test executables and their
  fixtures. The launcher copies them to a new temporary directory so an ordinary
  user can write test output, and leaves the results there.

The runtime package does not need Python or PyTorch. Vulkan is loaded at run
time, so `qnx-vulkan` is an explicit dependency; the image must also provide a
working driver for its GPU.

The exported Vulkan target uses Boost without finding it. Find Boost before
ExecuTorch in a consumer project:

```cmake
find_package(Boost REQUIRED COMPONENTS stacktrace_addr2line)
find_package(ExecuTorch REQUIRED CONFIG)
```

Bundled dependencies are isolated by file path and CMake target name, not by
symbol. Do not link a second copy of a bundled library, such as a standalone
XNNPACK, into the same executable.

## Building

The build runs PyTorch's `torchgen` code generator, provided by
`python3-pytorch`, and includes ATen/c10 headers from `python3-pytorch-dev`.
Neither is needed after the build.

ExecuTorch's upstream release archive does not include its 24 Git submodules.
`source-repositories.lock.json` pins the top-level commit and every recursive
submodule, and `abuild fetch` runs `bundle-source.py` to export them from Git
into one archive. The script checks each submodule commit against its parent
and normalizes archive metadata, so the archive matches `sha512sums`. Six source
patches are applied in `prepare()`. KleidiAI is a separately pinned archive.

To build the archive from an existing checkout without network access:

```sh
export EXECUTORCH_GIT_OBJECT_SOURCE=/path/to/pinned/executorch-checkout
export EXECUTORCH_OFFLINE=1
abuild fetch
```

The checkout is only read. In offline mode, missing Git objects are an error.

## Running

```sh
executorch-runner --model_path=/path/to/model.pte
executorch-tests
```

`executorch-runner` uses generated inputs unless it is given input options. A
model must be exported for this ExecuTorch version and use operators compiled
into this runtime.
