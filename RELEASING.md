# Releasing vis-everystate

1. To update the engine, change the fork (`Blockether/everystate`). Keep `python/Cargo.toml` at the
   engine version and tag the commit `python-v<version>`. The
   [Python wheels workflow](https://github.com/Blockether/everystate/actions/workflows/python-wheels.yml)
   tests and publishes wheels for macOS arm64, Linux x86_64 and aarch64, and Windows x64. Copy the
   four wheel URLs into `pyproject.toml` and keep their platform markers. Set `wheel-version` in
   `babashka/src/vis_everystate/core.clj` to the same wheel version.
2. Set the same version in `pyproject.toml`, `extension.py`, and `vis-extension.json`. Update the lockfile and run the CI
   checks:

   ```bash
   uv lock
   uv sync --locked
   uv run --with ruff ruff format --check .
   uv run --with ruff ruff check .
   VIS_CONTRACT_SCHEMA_DIR=/path/to/vis/packages/vis-contract/resources/vis-contract/schema \
     uv run --with pytest --with jsonschema pytest tests -q
   (cd babashka && bb test)
   ```

3. Commit and push `main`. Tag the tested commit `v<version>` and push the tag. The
   [Release workflow](https://github.com/Blockether/vis-everystate/actions/workflows/release.yml)
   runs the platform CI, creates the GitHub release and starts the publication in the Vis
   Extension Center. A new release is visible after moderation.
4. Install the approved version and run `/reload` in Vis:

   ```bash
   vis-agent extension install blockether/vis-everystate --global --version <version> --trust
   ```
