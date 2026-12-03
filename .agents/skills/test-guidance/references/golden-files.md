# Golden files

The scoring golden in `tests/metrics/fixtures/scoring_golden.json` captures expected harness scoring behavior. Review a mismatch against the scoring contract and the underlying inputs. Update the golden only when the requested behavior changes and inspect the semantic diff.

Protected experiment snapshots and checkpoint assets are read-only. For new harness tests, generate separate inputs under `tmp_path`.
