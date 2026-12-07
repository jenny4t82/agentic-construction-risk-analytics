# Phase 9A — YOLO Model, Dataset and Risk Validation Architecture Audit

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-11-15
Branch: `revamp/milestone-2`
Checkpoint: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`
Scope: read-only source/artifact audit and validation plan. No inference, training, threshold tuning, data write, model change, or database change was performed.

## Executive result

The repository has two distinct execution paths. The authenticated production image endpoint at `POST /assessments/image` uses the detector adapter, `SiteRiskAgent`, persistence, and the shared decision engine; it does **not** invoke the experimental LangGraph. The separate authenticated `/experimental/safety/detect` endpoint invokes `safety_agent` and the compiled `safety_graph`, returns a preview/routing response, and explicitly does not persist observations or create alerts.

The ignored local `weights/best.pt` exists (6,513,514 bytes). Its SHA-256 is `557a6f58dfe2a285a6a51f1628135485d6d11bac9163e4e35758956240be3a20`, matching the saved 2026-11-02 test evaluation. It is an Ultralytics detection checkpoint with 25 output classes. Only three of the six normalized PPE hazard categories have explicit negative-PPE classes in that checkpoint. The other three categories cannot be inferred merely from absence of their positive PPE classes.

Saved evaluation artifacts are available: one reports a test split of 82 images/806 labeled instances with precision 0.6654, recall 0.3660, mAP@0.5 0.4264, and mAP@0.5:0.95 0.2778; a separate validation analysis reports 114 images/733 instances using a custom fixed-IoU threshold sweep, not AP. These are historical artifact values, not newly reproduced results. The reported test split is declared as a test split, but independence from training and duplicate/near-duplicate leakage have not been established: checkpoint training metadata points to a Colab/Google Drive path that is unavailable here, and no complete split-level deduplication audit was found.

The project scoring function is deterministic and testable, but its category severity values, repetition proxy, exposure thresholds, risk bands, and decision mapping are provisional project policy. Unit tests do not validate these judgments, the detector’s real-world accuracy, or safety effectiveness.

## 1. Source-verified architecture and execution paths

### Production application path

1. Authenticated `POST /assessments/image` in [`backend/app/main.py`](../backend/app/main.py) accepts raw or multipart image upload, enforces a 10 MB body limit, validates/decodes the image, and resolves observation context.
2. `get_hazard_detector()` selects explicit mock mode only when `HAZARD_DETECTOR_MODE=mock`; otherwise it selects `HAZARD_DETECTOR_WEIGHTS`, then repository `weights/best.pt` if present, or an unconfigured detector that fails closed. YOLO instances are cached by resolved path.
3. [`backend/app/detector.py`](../backend/app/detector.py) runs `YOLOv8HazardDetector.detect`: Pillow decodes bytes and Ultralytics `predict` receives `conf=0.25` by default. The adapter does not explicitly pass `imgsz` or `iou`. It retains boxes/confidences, normalizes only supported negative-PPE labels, counts `Person` detections for context, and excludes compliant PPE/equipment from the hazard list.
4. `SiteRiskAgent` maps normalized labels to hazard records and creates a per-finding assessment only when people count, duration, and repetition are all present. Detection confidence is evidence and is not a risk-formula input.
5. The endpoint calls `evaluate_safety_decision(...)` directly. With a configured DB it persists the observation, detected hazards, completed assessments, and original/annotated image metadata/evidence through `persist_observation_bundle`; it returns the assessment and decision. The experimental LangGraph is not called by this route. The image route itself does not call `create_alert_for_hazard`; alert creation/lifecycle uses its separate API/persistence path.

### Experimental agent/graph path

The authenticated `/experimental/safety/detect` route in [`backend/app/main.py`](../backend/app/main.py) uses a temporary image path, `load_model()`, `detect_objects()`, `assess_safety()`, `decide_alert()`, and `run_safety_graph()`. It returns raw boxes, supported findings, assessments/recommendations, decision, and routing fields. It has a hidden compatibility alias `/experimental/detect-safety`. Its docstring and implementation state that it does not write the database, observation history, or alerts. Experimental `detect_objects()` calls `model.predict(source=..., verbose=False)` without explicit confidence, image-size, or IoU arguments; its effective behavior therefore follows installed Ultralytics defaults.

[`backend/app/safety_agent.py`](../backend/app/safety_agent.py) is a set of ordinary Python functions and immutable result objects; it is not itself a LangGraph. [`backend/app/safety_graph.py`](../backend/app/safety_graph.py) compiles `safety_graph` with node `assess_safety`, followed by conditional routing to `create_review`, `record_no_finding`, or `record_incomplete_assessment`, each ending at `END`. The graph only structures a response decision; `create_review` does not create an alert record or send a notification. Missing/malformed assessment data routes to pending, not to no-findings.

### Persistence and latest-result behavior

[`backend/app/assessment_queries.py`](../backend/app/assessment_queries.py) selects the highest `assessment_version` for each finding and accepts a score only if it is an integer in 1..100; the displayed band is derived from the canonical `risk_band()` function. Missing, pending, and malformed/incomplete values stay distinct. `overall_risk_summary()` uses the maximum valid latest score across findings and marks it provisional if another finding is pending/incomplete. It does not sum or average scores. This persistence/query behavior is separate from experimental graph routing.

## 2. Checkpoint and runtime configuration audit

| Property | Observed fact |
|---|---|
| Local checkpoint | `weights/best.pt` exists locally; it is ignored and was not modified. |
| SHA-256 | `557a6f58dfe2a285a6a51f1628135485d6d11bac9163e4e35758956240be3a20`; matches saved evaluation report. |
| Task/model | Ultralytics `detect`; loaded object is `DetectionModel`; 3,143,835 parameters; strides 8/16/32. |
| Configuration shape | `nc=25`, `depth_multiple=0.33`, `width_multiple=0.25`; saved metadata has no `yaml_file` or scale value. This is consistent with a compact YOLOv8-style configuration, but the checkpoint does not identify a specific YAML filename. |
| Training/evaluation library | Saved evaluation metadata identifies Ultralytics 8.4.182. Checkpoint `train_args` reports `imgsz=640`, `epochs=10`, `batch=16`, AdamW, seed 42, pretrained true. Its stored `data` path is `/content/drive/MyDrive/construction_risk_project/dataset/data.yaml`, an environment-specific path. |
| Inference settings | Production adapter explicitly passes confidence 0.25. It does not explicitly set input size or NMS IoU. Checkpoint/evaluation configuration uses 640 input and IoU 0.70, but effective runtime defaults should be pinned and recorded during 9B rather than inferred from training metadata. |
| Training epoch metadata | Saved evaluation record reports `checkpoint_epoch=-1` despite training args listing 10 epochs. This mismatch means epoch provenance should be verified from the original run metadata, not asserted from the checkpoint alone. |

The installed checkpoint was loaded only to read its metadata/class map; no image was passed through it and no weights were written.

### Actual checkpoint classes and application mapping

| ID | Checkpoint class | Application interpretation |
|---:|---|---|
| 0 | Excavator | Context/non-hazard |
| 1 | Gloves | Compliant-PPE class; not mapped as a violation |
| 2 | Hardhat | Compliant-PPE class; not mapped as a violation |
| 3 | Ladder | Non-hazard |
| 4 | Mask | Compliant-PPE class; not mapped as a violation |
| 5 | NO-Hardhat | `no_helmet` → `missing_safety_helmet` |
| 6 | NO-Mask | `no_mask` → `missing_protective_mask` |
| 7 | NO-Safety Vest | `no_vest` → `missing_safety_vest` |
| 8 | Person | Context count used if no explicit people count is provided |
| 9–24 | SUV, Safety Cone, bus, dump truck, fire hydrant, machinery, mini-van, sedan, semi, trailer, truck, truck and trailer, van, vehicle, wheel loader | Context/non-hazard |

The application risk taxonomy additionally supports missing gloves, boots, and goggles (six total normalized hazard types), but the loaded checkpoint has no `NO-Gloves`, `NO-Boots`, or `NO-Goggles` output class. The positive `Gloves`, `Hardhat`, `Safety Vest`, and `Mask` classes do not prove that a violation exists, and their absence does not prove compliance. The checkpoint therefore supplies explicit violation coverage for helmet, mask, and vest only (3/6 taxonomy categories). This is a confirmed model-to-application coverage gap, not a training defect inferred from metrics.

## 3. Dataset provenance and readiness

### Dataset used by the checkpoint/evaluation artifacts

Local dataset documentation identifies **Construction Site Safety v1** from the Roboflow Universe project `bartu/construction-site-safety-qrecb`, declared CC BY 4.0 by the uploader. The dataset README states 717 images, YOLOv8 boxes, auto-orientation and stretch resize to 640×640, and no image augmentation. The local evaluation copy has 521 train, 114 valid, and 82 test image files, each with a corresponding label file (717 total). The saved checkpoint evaluation identifies a source archive `Construction Site Safety.v1i.yolov8.zip`, 82 test images and 806 labeled instances. The archive/checkpoint hashes are recorded in the evaluation output.

The existing test report was generated 2026-11-02 with Ultralytics 8.4.182 and PyTorch 2.14.1+cpu, CPU device, split=test, `imgsz=640`, `batch=16`, built-in confidence sweep, and no custom confidence threshold. Its dataset archive SHA-256 is `9dd90520d099db92a8e2dca7e5509cfe499b1194c03ae0b100f2144084c56d90`. It reports overall P=0.6654, R=0.3660, mAP@0.5=0.4264, mAP@0.5:0.95=0.2778. For the three mapped violation classes it reports:

| Violation class | Test instances | Precision | Recall | mAP@0.5 | mAP@0.5:0.95 |
|---|---:|---:|---:|---:|---:|
| NO-Hardhat | 41 | 0.4659 | 0.3659 | 0.2668 | 0.1398 |
| NO-Mask | 79 | 0.4238 | 0.1392 | 0.1565 | 0.0438 |
| NO-Safety Vest | 90 | 0.7074 | 0.3778 | 0.4634 | 0.2602 |

These are saved artifact results, not re-run in this audit, and do not establish field performance. The checkpoint training metadata points to an unavailable Google Drive data YAML. Although the local split is labeled `test`, no original training manifest or complete train/test duplicate/near-duplicate comparison was available to establish independence. Treat it as a **reported test split with unresolved leakage/independence provenance**, not a verified independent test set.

The validation-analysis artifacts separately report 114 images/733 instances. They use class-aware one-to-one matching at IoU≥0.50 and a confidence sweep from 0.05 to 0.50; at 0.25 they report precision 0.6940 and recall 0.4857. This is custom fixed-IoU error analysis, not mAP, and its confidence sweep is descriptive—not a threshold selection.

### Separate supplementary dataset

[`reports/model-evaluation/ultralytics-dataset-inspection.md`](../reports/model-evaluation/ultralytics-dataset-inspection.md) records a separate official Ultralytics Construction-PPE archive: 1,416 images (1,132 train / 143 val / 141 test), 11 classes, YOLO normalized-box annotation, 10 orphaned training label files (93 rows), no missing/malformed paired label rows, and no duplicate basenames across its own splits. It declares AGPL-3.0 and lacks per-image source/rights manifest; `none` semantics and some annotations need review. This is supplementary data, **not merged into or used to train the current checkpoint**. Do not conflate its class coverage/licensing with the checkpoint's Roboflow source.

### Unverified dataset quality questions

- Cross-split exact and near-duplicate image leakage for the model’s training/evaluation data.
- Per-image source/consent/provenance, annotation agreement, and license scope for underlying photographs; dataset-level declarations do not settle individual photo rights.
- Construction-site representativeness and coverage across PPE type, worker demographics, site types, weather, lighting, distance, occlusion, camera angle, and equipment.
- Per-class annotation quality, person-to-PPE association, ambiguous/out-of-scope labels, and the exact meaning of `none` in the separate supplementary dataset.
- Whether the saved test split was untouched during model/threshold iteration; the artifact says no custom threshold was selected from it, but full experiment history is unavailable.

## 4. Risk and decision policy audit

[`backend/app/scoring.py`](../backend/app/scoring.py) defines `risk_score = severity × likelihood × exposure`, with integer scales severity 1–5, likelihood 1–5, exposure 1–4; valid product range is 1–100. The canonical bands are Low 1–19, Moderate 20–39, High 40–69, Critical 70–100. These are project-defined educational conventions, not OSHA formulas, certified limits, or probabilities of an accident.

[`backend/app/risk_agent.py`](../backend/app/risk_agent.py) defines provisional severities:

| Normalized hazard | Severity |
|---|---:|
| Missing helmet | 5 |
| Missing gloves | 3 |
| Missing boots | 3 |
| Missing goggles | 4 |
| Missing vest | 4 |
| Missing protective mask | 2 |

Likelihood is a heuristic based on `repeated_count`: 0→2; 1–2→3; 3–4→4; ≥5→5. Exposure is a heuristic using people and duration: ≥10 people **or** ≥240 minutes→4; ≥5 **or** ≥120→3; ≥2 **or** ≥30→2; otherwise→1. Missing any of people count, duration, or repetition leaves the assessment pending. Detected `Person` boxes can supply the people count if the caller did not provide one; duration and repetition remain explicit context inputs. Input validation requires people/duration ≥1 and repetition ≥0. The source does not establish that repetition is longitudinally measured recurrence; it is a supplied input/proxy.

`overall_risk_summary()` selects the maximum valid latest per-finding score; pending/incomplete findings make a numeric result provisional, and an all-pending observation has no numeric overall score. This is aggregation, not a new scoring formula.

[`backend/app/decision_engine.py`](../backend/app/decision_engine.py) is separate from scoring: Low/Moderate map to warning (routine/medium priority), High/Critical to alert (high/urgent). Incomplete/missing/mismatched assessment data yields pending; complete detection with no supported findings yields no-alert. This is policy version `milestone2-decision-v1-provisional`, not an expert-validated operational rule. The production image API returns a decision; safety case/alert records follow their separate persistence lifecycle.

Expert review is needed for the severity ordering, repetition thresholds and meaning, exposure buckets, whether duration and people should be combined by maximum bucket, risk band boundaries, alert-versus-warning actions, confidence review thresholds, handling of low-confidence/high-consequence findings, and how to communicate missing model classes.

## 5. Correctness claims kept separate

1. **Detector accuracy:** object-box matching against ground-truth labels; measured by precision/recall/AP with fixed, documented matching and data splits.
2. **PPE class mapping:** correctness/completeness of raw model class names → normalized hazard categories; checkpoint coverage currently 3/6 categories.
3. **Risk implementation:** deterministic arithmetic, input validation, canonical bands, latest-version and provisional behavior; unit tests can verify these code paths.
4. **Risk validity:** whether severity/likelihood/exposure assumptions and boundaries reflect site hazards; requires safety-professional/mentor judgment and evidence.
5. **Decision implementation:** whether the code applies the stated band-to-warning/alert/pending policy correctly; unit tests verify implementation only.
6. **End-to-end reliability:** upload, detector selection/load, image decoding, duplicate protection, persistence, evidence, pending completion, decisions, alert lifecycle, and recovery under failure; requires isolated integration cases and operational evidence.

Passing unit tests does not establish model accuracy, policy validity, or real-world safety effectiveness.

## 6. Phase 9B — YOLO detection evaluation

Dependencies/blockers: confirm the training source and license; obtain the original split manifest; run exact/near-duplicate checks; establish a frozen, independent annotated test set (or explicitly document that current test-set independence cannot be established); review labels and the three missing violation classes. Do not tune on the final holdout.

Plan:

1. Record checkpoint SHA-256, class names/IDs, library versions, hardware/device, preprocessing, image size, confidence threshold, NMS IoU, max detections, dataset/archive hashes, split manifest, and annotation policy. Resolve and pin effective runtime settings instead of relying on implicit Ultralytics defaults.
2. Validate paired image/label integrity and class IDs; manually review a stratified sample for annotation and PPE-to-person association; report class counts and conditions.
3. On validation data, use a documented confidence sweep for threshold analysis. On the frozen test set, report object-level precision/recall, mAP@0.5 and mAP@0.5:0.95, per-class precision/recall/AP, confusion/error examples, and false positives/negatives. Include confidence and IoU matching criteria.
4. Separately evaluate image-level violation presence by category (any ground-truth/predicted object per image) because box AP alone does not measure the app’s image-level hazard list. Report person-count error if that count is used as exposure context.
5. Stratify error review by available conditions (lighting, distance, occlusion, PPE visibility, site/non-site context); do not claim a subgroup result where labels/data are insufficient.
6. Report inference latency with warm-up, batch/image shape, CPU/GPU model, software versions, and whether preprocessing is included. Keep the current production threshold unchanged; any proposed threshold remains a separately reviewed recommendation.

Do not claim clinical/regulatory-grade or production-grade accuracy from the existing small reported test split.

## 7. Phase 9C — Risk formula and decision validation

Use deterministic table-driven tests for all scale validation and boundaries: score 19/20, 39/40, 69/70 and 1/100; repetition 0/1/2/3/4/5; exposure transitions around people 1/2/4/5/9/10 and duration 1/29/30/119/120/239/240; missing inputs; booleans/non-integers/out-of-range values; each hazard severity; and mixed completed/pending/incomplete latest assessments. Verify maximum-based overall risk, canonical band recomputation, and provisional/no-score behavior.

Test decision mapping independently at each band and for no findings, pending, malformed/mismatched findings, and duplicate findings. Run sensitivity tables showing how the project score changes when one context input crosses a threshold; label these as rule behavior, not empirical risk. Review cases with safety officers/mentor and record disagreements/approval without silently changing policy in the test phase.

## 8. Phase 9D — End-to-end reliability and checkpoint

Use synthetic images/fixtures and isolated test storage only. Cover detector selection (mock/configured/missing checkpoint), upload validation and size errors, supported/unsupported mappings, per-box confidence retention, missing context/pending completion, score/decision consistency, persistence/evidence failures, idempotency/duplicate IDs, alert creation/review-required reconciliation, API authorization, and assessment correction audit. Keep model evaluation evidence separate from fixture-based reliability evidence. Re-run focused detector/scoring/decision/API tests and the full isolated backend plus frontend build/lint. Capture deterministic test artifacts with secrets and personal evidence excluded. Review database/artifact preservation and the baseline refs before a separately authorized checkpoint.

## Reproducibility and preservation

- Keep `weights/best.pt`, datasets, original images, and user evidence local/unchanged; record hashes rather than copying them into Git.
- Do not overwrite existing output runs. Use a new timestamped, ignored output directory for any future evaluation; record the exact command and environment.
- Keep source data, validation data used for threshold development, and final test data disjoint by verified image/group identity. If identities are unavailable, state that limitation.
- Save annotation policy/version, split manifest/hash, code commit, checkpoint hash, package versions, command line, thresholds, seed, and hardware with every result.
- Use isolated fixtures for risk-policy and integration tests. Never use `safesite_local`/`safesite_demo` for destructive evaluation.
- Preserve branch/tag `milestone-2-baseline` / `milestone-2-demo-stable`; this audit did not stage or commit anything.

## Source inventory

- Production detection and persistence: [`backend/app/main.py`](../backend/app/main.py), [`backend/app/detector.py`](../backend/app/detector.py), [`backend/app/persistence.py`](../backend/app/persistence.py).
- Rule scoring and mapping: [`backend/app/risk_agent.py`](../backend/app/risk_agent.py), [`backend/app/scoring.py`](../backend/app/scoring.py), [`backend/app/decision_engine.py`](../backend/app/decision_engine.py), [`backend/app/assessment_queries.py`](../backend/app/assessment_queries.py).
- Experimental orchestration: [`backend/app/safety_agent.py`](../backend/app/safety_agent.py), [`backend/app/safety_graph.py`](../backend/app/safety_graph.py), [`docs/safety-graph.md`](./safety-graph.md).
- Relevant tests: [`backend/tests/test_yolo_detector.py`](../backend/tests/test_yolo_detector.py), [`backend/tests/test_risk_agent.py`](../backend/tests/test_risk_agent.py), [`backend/tests/test_decision_engine.py`](../backend/tests/test_decision_engine.py), [`backend/tests/test_safety_graph.py`](../backend/tests/test_safety_graph.py), plus the main API/integration tests.
- Dataset/model evidence: [`reports/model-evaluation/ultralytics-dataset-inspection.md`](../reports/model-evaluation/ultralytics-dataset-inspection.md), [`reports/model-evaluation/ultralytics-dataset-provenance.json`](../reports/model-evaluation/ultralytics-dataset-provenance.json), [`reports/model-evaluation/evaluate_yolo.py`](../reports/model-evaluation/evaluate_yolo.py), [`reports/model-evaluation/analyze_validation.py`](../reports/model-evaluation/analyze_validation.py), and local ignored outputs under `reports/model-evaluation/outputs/`.

Phase 9A is documentation-only. Phase 9B is blocked on provenance/leakage review and class-coverage decisions; Phase 9C requires expert policy review; Phase 9D follows both without changing production behavior until separately approved.
