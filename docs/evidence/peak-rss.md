# Synthetic peak RSS comparison

Run from the repository root with Python 3.14 on Linux or macOS:

```console
python3.14 docs/evidence/measure_peak_rss.py
```

The script generates private temporary fixtures and launches a fresh process for
each sample. It invokes the analysis core directly, not the CLI or renderer, and
does not import or execute the fixtures. Both modes use identical files. Uncapped
means no aggregate file/reference options, not removal of the per-source byte
limit. Capped mode uses 800 files and 2,000 retained references, the same values
as the corresponding CLI options. Peak RSS includes the Python runtime and
analysis but excludes fixture generation, console rendering and JSON report
serialization. Profiles are:

- **Wide:** 6,000 sibling modules, no imports.
- **Sparse:** 2,400 sibling modules, two distinct internal imports per module.
- **Dense:** 360 sibling modules, importing every other module.

## Observed results

```text
macOS-27.0.1-arm64-arm-64bit-Mach-O | Python 3.14.6 | 3 runs per mode
caps: --max-files 800 --max-references 2000
wide   uncapped {'status': 'complete', 'files': 6000, 'references': 0, 'diagnostics': []} | RSS KiB: median 37776; runs [37776, 37792, 37632]
wide   capped   {'status': 'partial', 'files': 800, 'references': 0, 'diagnostics': ['file_budget_exceeded']} | RSS KiB: median 23776; runs [23728, 23792, 23776]
sparse uncapped {'status': 'complete', 'files': 2400, 'references': 4800, 'diagnostics': []} | RSS KiB: median 32816; runs [32752, 32816, 32960]
sparse capped   {'status': 'partial', 'files': 800, 'references': 1600, 'diagnostics': ['file_budget_exceeded']} | RSS KiB: median 25168; runs [25168, 25184, 24992]
dense  uncapped {'status': 'complete', 'files': 360, 'references': 129240, 'diagnostics': []} | RSS KiB: median 181296; runs [180288, 181296, 181936]
dense  capped   {'status': 'partial', 'files': 360, 'references': 2000, 'diagnostics': ['reference_budget_exceeded']} | RSS KiB: median 25152; runs [25184, 25152, 25040]
```

The capped runs all produced the expected partial status and budget diagnostic.
The wide and sparse runs reached the file cap, while the dense run reached the
reference cap. These samples show the effect of retaining less analysis data
for these specific inputs, not an upper bound or a CI threshold.

The file budget does not limit the temporary sorted directory listing or the
diagnostic count. The reference budget does not limit a single file's AST or
temporary extracted references before truncation, and remaining discovered
files can still be parsed for structural metrics. RSS depends on fixture
shape, interpreter, allocator and platform. Linux is supported by the script
but was not measured for this result.
