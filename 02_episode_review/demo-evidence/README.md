# Demo evidence snapshot

These JSON files are a sanitized snapshot from the real-service integration run
against the pinned SO-101 public source. They contain no source media, no
personal audio, and no absolute filesystem paths (source-path keys in the
integrity file were replaced with camera labels).

Reproduce with:

```powershell
python 02_episode_review/run_integration_tests.py --sources <sources.json> --workspace <new-empty-dir> --evidence-dir <dir>
```

`run-summary.json` records the pinned episode count and the automated-note
disclaimer. Browser playback and microphone checks remain manual.
