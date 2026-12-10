# Feature design notes

These notes explain individual features, including ideas beyond the current
release. They are not separate applications or an additional implementation
backlog.

For current commands and code maps, start with the component guides:

- [Data pipeline](../../01_data_pipeline/readme.md): ingestion, storage, and exports.
- [Episode review](../../02_episode_review/readme.md): video, traces, text/audio
  labels, and human error review.
- [Recording validation](../../03_validation_harness/readme.md): integrity checks,
  fixture experiments, and reports.
- [Mock task harness](../../04_vla_harness/readme.md): instruction binding and plans.

## By feature

- [Episode reviewer](episode-reviewer.md)
- [Audio and action labels](audio-labeling.md)
- [Error analysis](error-analysis.md)
- [Recording validation](validation-harness.md)
- [Training export](training-export.md)
- [VLA harness](vla-harness.md)

The reviewer, audio, and error features share one browser workbench. Exports
belong to the pipeline, not a separate training application. The
[service contract](../data/parallel-contract.md) defines implemented field names;
the [milestones](../milestones/readme.md) summarize delivery goals.
