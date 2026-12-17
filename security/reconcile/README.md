# Compare the recorded candidate image scans

Run these commands from the repository root with Python 3.12 or newer.

```sh
python -B -m security.reconcile
python -B -m security.reconcile --roles
python -B -m unittest discover -s tests -p test_candidate_reconciliation.py
```

The comparison reads six checked-in reports without launching Docker, contacting a registry or changing the host. It prints JSON to standard output. Exit code zero means the evidence comparison succeeded. Production approval and redistribution clearance remain open.

## Read the two comparisons separately

In the [December 16 paired scans](../../docs/validation/openexr-perl-security.md), the same frozen scanner databases were used before and after each package patch. The two **application images** went from 12 critical and 398 high occurrences to 7 critical and 380 high. These scans measured the effect of the OpenEXR and Perl patches.

The [December 13 ledger](../../docs/validation/candidate-security-license-triage.md) already included both roles. Replace their 12 critical and 379 high occurrences with the two patched rows. Retain the other 38 rows on their original dates.

| Recorded population | Image roles | Critical | High |
| --- | ---: | ---: | ---: |
| December 13 ledger | 40 | 93 | 3,295 |
| Unchanged rows | 38 | 81 | 2,916 |
| Patched application rows | 2 | 7 | 380 |
| Mixed-date comparison | 40 | 88 | 3,296 |

The last row has 32 distinct critical CVE IDs and 31 critical package occurrences with a scanner-reported fixed version. Repeated matching package findings count separately. A newer baseline accounts for the difference of 19 high occurrences between the two comparisons. There was no new scan of the entire set.

AFFiNE's trial rebuilt the application baseline with the same pinned inputs and a different image ID. Both applications' database companion image IDs differed from the older ledger. Those database images have no fresh scan in the package trial, so the output retains the older database records and identifies the unmatched IDs separately. The optional FlareSolverr registry result remains outside the 40 roles. The earlier license review, advisory applicability decisions and publication blockers remain in force.

## Reuse the arithmetic

```python
from security.reconcile import reconcile, summarize

report = reconcile()
assert summarize(report["roles"]) == report["summary"]
```

The comparison binds the Git LF bytes of the package review to a SHA-256 digest and follows its earlier evidence hashes to the four batch reports. It accepts uniform LF or CRLF checkouts to reproduce the recorded Windows digests. It checks image IDs, producer commits, SBOM identities and finding counts against the earlier reports. It does not redownload raw artifacts.

For a later trial, independently verify each new image, scan, SBOM and recovery result first. Replace the matching `(batch, profile, variant)` entry in a copy of the role list. Pass that full list to `summarize`, which checks the reviewed roster and occurrence counts only. Keep future provenance and authorization decisions separate. Never use a successful arithmetic check to promote a module or clear an advisory.
