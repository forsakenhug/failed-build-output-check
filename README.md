# Failed Build Output Check

Catch compilers that edit a release output directory even though the command
returns failure. Capture a snapshot **outside** the output directory, run your
existing build, and compare the files with the actual exit code.

```sh
python failed_build_output_check.py snapshot ./dist > before.json
rc=0
your-build-command || rc=$?
python failed_build_output_check.py check ./dist before.json --exit-code "$rc"
```

The checker reports added, removed and byte-changed files. The output directory
may not exist yet. The checker exits **1** only when the build failed and the
files changed, **2** if it could not check, or **0** if the contract held.
A zero means no violation, **not** that the build itself succeeded. Keep the
build exit code separately when the build is expected to pass.

This is a read-only, before/after check for ordinary files in a trusted,
quiescent local build directory, limited to 5,000 entries and 512 MiB. It does
not run a build, prevent writes, track temporary changes undone by the end, or
compare timestamps and empty directories. Links and junctions are refused.

Tested on Windows with Python 3.14: `python -m unittest -v` exercises the actual
CLI against a harmless failing writer, a clean failure, a successful writer,
and a malformed snapshot. [Poly #1234](https://github.com/scoizzle/Poly/issues/1234)
describes a case this gate is intended to detect. The tests do not run Poly.
