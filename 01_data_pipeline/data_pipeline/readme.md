# Inside the pipeline package

Use the [component guide](../readme.md) for commands. This page explains the
Python modules and where to put a change.

## Public entry point: `service.py`

[`PipelineService`](service.py) connects one workspace with a list of source
registrations. Its constructor builds adapters, indexes episode summaries, and
rejects duplicate episode keys.

Read operations are grouped by purpose:

- `list_episodes()` returns summaries for navigation.
- `get_episode(episode_key)` loads the adapter's normalized bundle.
- `get_records(episode_key)` returns each record's latest saved revision.
- `resolve_media(media_id)` returns an internal registered-media descriptor.

Writes go through `save_record` and `put_audio`; exports use
`preview_export`, `export_episode`, and `reopen_export`. `describe_sources`
provides startup summaries without source paths.

Keep source-specific parsing out of this class. Put it in an
[adapter](adapters/readme.md), then let the service work with the normalized data.

## Record rules: `records.py`

[`records.py`](records.py) owns the envelope and payload checks:

- `validate_episode_bundle` checks the shared bundle's structure and references.
  It is not a substitute for scientific integrity validation.
- `validate_annotation_payload` handles annotation kinds, intervals, review
  fields, and whether a semantic edit occurred.
- `validate_finding_review_payload` and `validate_error_event_payload` keep
  finding dispositions separate from human task-error observations.
- `validate_report_payload` checks the basic evidence payload; the HTTP layer
  performs the more specific report/run checks.
- `make_record` and `validate_record_envelope` define saved record wrappers.
- `stable_id`, `episode_key_for`, and `media_id_for` provide repeatable opaque
  identities. IDs are not local paths.
- `ensure_json_finite` rejects values that cannot be represented honestly in
  the wire format. Invalid source observations belong in nulls plus quality
  events, not silently repaired numbers.

`domain_error` raises `ValueError` with `{code, message, details}` in its first
argument. Callers use that structure to distinguish a stale revision from an
invalid interval or missing source. Do not replace it with prose-only errors.

## Persistence: `workspace.py`

[`WorkspaceStore`](workspace.py) stores histories and generated assets.

`read_history` returns all readable revisions; `read_latest` reduces them to the
latest record per `(kind, record_id)`. `read_revision` retrieves a particular
revision, and `latest` is the dictionary-shaped convenience view.

`save` checks the current revision under the process lock, refuses immutable
evidence updates, and appends the next record. The previous history remains the
source of truth after a partial final append:

- A final invalid JSON/UTF-8 tail is ignored by readers and removed on repair.
- A complete final record without a newline is kept, and repair adds the missing
  separator before the next append.
- Invalid data before the final line is an explicit error, not silently repaired.

This distinction matters for interrupted non-ASCII labels as well as ordinary
ASCII JSON. The regression cases live in
[`test_workspace.py`](../tests/test_workspace.py).

`write_asset` writes audio or JSON bytes, computes their hash, and publishes an
index entry after the file is in place. `asset_descriptor` and
`asset_descriptors` expose registered assets; `asset_availability` distinguishes
missing from unknown IDs. The filesystem store supports one writer process.

## Export snapshots: `exports.py`

[`select_records`](exports.py) returns exact revision references and exclusions.
`build_export` adds source/media identity, limitations, and eligibility; its
`write` flag distinguishes preview from persistence.

A saved manifest embeds selected records, so `reopen_export` can return the
original labels after active edits. `load_manifest` reads a known manifest
asset, and `rebind_manifest` checks source binding rather than silently attaching
an old export to another revision.

Annotation evidence and robot training targets are different things.
`robot_action_candidate` stays blocked; a successful annotation export does not
establish compatible actions, permission to train, or controller safety.

## Package initialization

[`__init__.py`](__init__.py) exposes the schema version and lazily resolves the
service/export helpers. That keeps importing shared records independent of
source loading. Public service imports remain available from
`data_pipeline.service`; do not import the numbered folder as a Python module.
