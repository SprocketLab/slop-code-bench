# Suite maintenance

Prepare with `bash scripts/gate.sh --prepare-only`, then use the same environment for the offline CI gate and the commit hook. The gate requires zero skips in the selected suite and treats missing preparation as a failure.

To measure T1 use `uv run --offline --no-sync pytest -p no:cacheprovider -m 'not boundary and not live' --durations=1`. Time the whole command, including collection, and record Python version and test count. Run the combined offline suite with branch coverage before changing the coverage floor.

PR checks use the offline gate via nuc-ci when the repository is registered. The Docker workflow runs on main, weekly, or by manual dispatch.
