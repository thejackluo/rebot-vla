# How the application fits together

ReBot VLA is a local recording-review tool. It reads a dataset, displays footage
and robot traces, checks recording integrity, and stores human annotations
outside the source directory. A mock planner exercises the task interface
without running a policy or moving a robot.

## The four components

**[Data pipeline](../01_data_pipeline/readme.md)** reads supported sources and
provides normalized episode bundles. It owns the workspace, audio assets,
record revisions, and export manifests.

**[Episode review](../02_episode_review/readme.md)** serves the browser interface
and translates user actions into service calls. The production launcher connects
the other three components. The app factory accepts dependencies explicitly so
its API can also be tested in isolation.

**[Recording validation](../03_validation_harness/readme.md)** receives a bundle
and returns findings, check coverage, and errors. Its reusable core has no
filesystem or UI dependency. The legacy checker is a separate CLI path for
loading data and producing reports.

**[Mock task harness](../04_vla_harness/readme.md)** receives a request and optional
episode/annotation context. It checks the instruction binding, creates a
template plan, and returns blockers. It has no model or execution connection.

## Data flow

```text
source registration + read-only dataset
                  |
               adapter
                  |
            episode bundle
                  |
         local API <-> browser
             |           |
       validator      human review
             |           |
             +---- workspace records
                         |
               approved instruction -> mock plan
                         |
               export manifest -> archived revisions
```

Services exchange plain dictionaries using
[`rebot.parallel/1`](data/parallel-contract.md). The protocol fixture is
synthetic test data, not a substitute for the public footage.

## Startup and dependencies

`scripts/manage.py` handles setup, dataset preparation, and server startup.
`02_episode_review/run.py` loads source registrations, resolves the component
package roots, constructs `PipelineService`, and passes the validator, fault
runner, and mock harness to `create_app`.

Python packages live inside numbered folders, for example
`01_data_pipeline/data_pipeline/`. The numbered directory is not an import name.
Each component's test runner adds its own package root; the production launcher
adds sibling roots when composing the application.

The server uses the existing Python web stack and serves plain HTML, CSS, and
JavaScript. There is no separate frontend build, database server, account
service, model download, or required robot software stack.

## Storage and identity

Source registrations contain local paths and immutable revision information.
The browser works with opaque episode/media IDs, not user-supplied disk paths.
Adapters resolve source references within their configured roots.

Review records are stored in workspace JSONL histories. Saves include the
revision the client last read; stale writes fail instead of overwriting changes.
Audio is stored before a record links to it. Reports and mock runs are immutable.
The workspace supports one writer process.

An export captures exact record revisions and source/media references.
Reopening it retrieves those archived records even if active labels have since
changed. It does not copy footage or create compatible training targets.

## Time, units, and missing information

Camera playback maps episode time to the declared video segment offset.
Metadata-only mappings remain labeled as such; playable footage is not proof
of sensor synchronization.

Every numeric stream retains channel names, units, ordering, clock identity,
and its own declared nominal rate. The SO-101 example has five degree-valued
arm channels and a normalized gripper channel. One angular threshold cannot
meaningfully apply to all six.

Invalid numeric observations become nulls with diagnostic quality events.
Missing streams, unknown outcomes, and unavailable calibration stay explicit.
Collector and simulation adapters do not invent absent cameras or pad joint
vectors to fit another robot.

## Boundaries that matter

- Original recordings are read-only. Fault experiments use independent copies.
- Recording integrity, task outcome, annotation approval, and training
  eligibility are separate results.
- Physical, simulated, and synthetic-fixture inputs remain distinguishable.
- Microphone capture requires an explicit user action.
- Human labels and mock actions do not invent expert robot supervision.
- Every mock plan remains non-executable.

Real-model inference, precise cross-sensor alignment, calibrated physical
checks, and hardware control need separate work and evidence.
See the [code walkthrough](code-walkthrough.md) for concrete function paths.
