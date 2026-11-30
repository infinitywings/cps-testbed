# Contributing to PlantArena

PlantArena is a research testbed. Every result in it is meant to be checked by
someone other than the person who produced it, so the rules below matter more than
code style. Issues and pull requests are welcome; please read this page first.

## Reporting problems

Open a GitHub issue with the commit, the command you ran, the host (Windows/WSL2 or
Linux, GPU), and the reader output or traceback. For a failed gate run, attach the
reader's summary, not the raw output tree.

## Research rules

- **Preregister, then run.** Freeze the plan, criteria and source hashes in the
  report and in RKA before any gate run. Make every revision a declared new version
  with a fresh run, and keep every failure beside its revision.
- **Fresh outputs.** Every run writes a new directory under `outputs/`; the runners
  refuse to overwrite one.
- **One owner at a time.** Run one native OpenModelica owner per step, one
  Isaac/ROS instance, and one OpenPLC runtime per distro. Never kill every
  Python/WSL process to clean up.
- **Readers are independent.** They recompute balances, protection logic and
  custody from the raw rows, and never correct the controller.
- **Never commit secrets.** That covers credentials, `runtime/online.dpapi`,
  runtime logs and dependency trees. `sites/` is a separate Git repository.

## Code changes

- Keep changes small and declared: a revision of a frozen plan is a new version with
  a fresh run, never an edit of a finished one.
- Add or update unit tests under `tests/`; the material-flow suite runs without any
  simulator: `uv run python -m unittest discover -s tests -p "test_materialflow_*.py"`.
- Keep raw outputs, logs, credentials and runtime installs out of Git (see
  `.gitignore`).
