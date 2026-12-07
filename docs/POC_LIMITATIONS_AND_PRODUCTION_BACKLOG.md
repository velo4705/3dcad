# POC Limitations & Production Backlog

This project is a **proof of concept**. It is deliberately local, offline-capable
and honest about what is real, simulated, optional and future work. Read this
before interpreting any screen or metric.

## Capability classification

| Capability | Status | What it actually is |
| --- | --- | --- |
| Dashboard metrics, assets, components, BOM references | **Real (local)** | Seeded synthetic records in SQLite. Clearly labelled Demo data. |
| 3D pump viewer and component selection | **Real (local)** | Procedurally generated illustrative geometry in Three.js. Selection, highlight and context hand-off genuinely work. |
| Handwritten / detail-rich tracing | **Real (local, experimental)** | Adaptive thresholding, small-detail preservation and deterministic self-verification (IoU). Still a silhouette extrusion, not volumetric. |
| ML/DL-trained tracing | **Not implemented** | No training data, GPU or worker in this POC. The self-verification loop is deterministic inference-time feedback, not training. |
| Multi-view 3D reconstruction | **Real (separate views), silhouette limit** | `POST /conversion/multi-view` intersects front/side/top silhouettes into a visual hull. Concavities invisible in every view are lost. |
| Single-photo object 3D | **Real (local, assumed depth/scale)** | With one photo, the subject is segmented (PNG alpha or the subject box), inflated into a closed volumetric surface whose depth follows the apparent width, and textured from the same photo. Depth and absolute scale are estimates from one view, reported as `depth_source: estimated-from-silhouette` and `scale_source: target-length-assumed`; hidden concavities are lost. Multi-view input keeps using the visual hull. Not a metrology-grade reconstruction. |
| Hand injury colour flag | **Experimental (adaptive colour heuristic)** | Regions redder than the detected hand's own baseline colour are measured relative to the hand region. A coherent patch covering **≥2% of the hand** is reported as `possible`; anything smaller is reported as `none`. Spots are **not repainted** onto the mesh, so the source photo stays visible. Absolute darkness is deliberately **not** used: it mislabels dark skin and creases. Visual triage only — not a medical diagnosis or validated burn measurement. The flagged surface area is also measured on the reconstructed mesh in cm² (photographed side only); for hand input an explicitly illustrative TBSA line applies the Lund-Browder hand = 2.5% total (1.25% per surface) convention to that fraction and is labelled non-clinical. The headline **Accuracy** is a documented heuristic composite (texture coverage × hand-detection confidence), not a validated 3D accuracy metric. |
| Hand 3D from photos | **Real (local, photo-volume)** | MediaPipe detects the hand; GrabCut segments the **actual hand outline in the photo**, and a smooth closed surface is inflated from that outline: local thickness follows distance to the edge, so the palm is full and fingers taper. The **source photo is the PBR UV texture**, with everything outside the segmented hand filled with skin colour so the scene background never appears on the model. Landmarks set millimetre scale and seed segmentation, not the shape. A visible forearm is segmented along the wrist axis up to the requested maximum and trimmed where support ends. Colour support is burn-aware (red-orange tissue hues, bridged pale/char gaps), so burn tissue does not cut the forearm; because colour alone cannot separate burned skin from brown fabric, a brown sleeve may be read as forearm. Only the photographed side is observed: palm/dorsum is reported when visible nails support it, otherwise it is `unknown`. When the silhouette pass fails, the result falls back to a landmark-driven hand **without any synthetic forearm** and reports `forearm_source: not_visible`. If two hand views are detected in one frame, each surface is textured from its own view and the result reports `front+back` as a **paired, inferred** assignment; otherwise the opposite side is `estimated`. Draft/Balanced/Ultra change surface resolution. Illustrative surface reconstruction — not a dimensional or medical model. Worker-only; model auto-downloads on first use. The Vercel deployment runs no worker, so these pages are local-only there unless `PHOTOGRAMMETRY_WORKER_URL` points at a reachable worker. |
| Hand/forearm 3D from video sweep | **Real (local, strongest-detection fit)** | `POST /api/v1/photogrammetry/hand/video/reconstruct` samples up to 60 evenly spaced frames, detects hands locally and fits the mesh to the strongest detection. When no hand is found, the frame with the largest forearm region is reconstructed instead. The forearm is **read from the photographed pixels** along the wrist axis up to the requested maximum; it is trimmed where skin width or colour support ends (for example at a sleeve), and reported as `forearm_mm` with `forearm_source: photo` or `not_visible`. The result also reports frames analysed, detections and source frame area. It is **not** full multi-view photogrammetry or a tracked 3D scan; hidden surfaces remain anatomical estimates. |
| Forearm-only 3D from photos | **Real (local, assumed scale)** | When no hand is detected, the limb is segmented without landmarks (GrabCut seeded from the frame border, validated as an elongated skin-toned region), inflated volumetrically and textured from the same photo. A forearm-only photo has no anatomical scale reference, so the visible forearm's long axis is scaled to the requested target length and reported as `scale_source: target-length-assumed`; the `forearm_mm` cap is ignored because the forearm is the subject. The hidden surface is estimated. Not a dimensional or medical model. |
| CPU depth fusion from photos | **Prototype, not validated** | OpenCV rectified SGBM produced no usable disparity on calibrated synthetic cube views. Plane-sweep stereo produced a mesh but it was not watertight and had inverted volume. Neither path is wired into the worker. |
| Detail presets | **Real (local worker)** | Quality maps to voxel resolution, image size and cleanup target faces: Low 24³/768, Medium 48³/1024, High 96³/1536, Ultra 128³/2048. CPU/memory determine feasibility; measured Low and High both produced watertight synthetic meshes. |
| Mesh cleanup | **Real (Trimesh), Blender optional** | Reconstructed GLBs are repaired, Taubin-smoothed and optionally decimated. `backend/blender/cleanup.py` is used only when Blender is installed; otherwise the worker falls back to Trimesh. Both are deterministic and labeled in the result. |
| Transparent background-removed photos | **Real (local worker)** | RGBA PNG alpha is used directly as the subject mask; transparent pixels are composited onto white before GrabCut fallback. HTTP test: 3 transparent views complete a job. |
| Photogrammetry worker API | **Real (local worker, calibrated)** | `POST /reconstruct` starts a background job and `GET /jobs/{id}` returns progress and the watertight GLB. This avoids browser/proxy read timeouts on high-detail CPU work. HTTP test: synthetic views → watertight mesh, extents ~1.1–1.3 vs true 1.0. Requires OpenCV/scikit-image via `requirements-worker.txt`. |
| Photogrammetry from many photos | **Calibrated path real, SfM path experimental** | `app/convert/photogrammetry_sfm.py` builds a watertight visual-hull mesh when camera poses are known (`reconstruct_known_poses`). Synthetic cube: `watertight=true`, extents `~1.1–1.3` vs true `1.0`. Uncalibrated SfM from SIFT/PnP still failed on the synthetic set and is not production-ready. Worker deps are in `requirements-worker.txt`; OpenCV/scikit-image are excluded from Vercel because of the 500 MB limit. |
| Async conversion jobs | **Real (local), inline on serverless** | `POST /convert-async` returns a job id and the UI polls `/jobs/{id}` locally. On Vercel, where `/tmp` is not shared between invocations, it runs the bounded conversion inline and returns the result in the same response. A durable queue/store is still needed for production-grade async jobs. |
| Demo pump geometry | **Simulated** | Procedural illustrative shapes only. Not CAD truth, not a dimensional inspection model, not engineering-validated. |
| DXF/SVG → 3D converter | **Real (local, dimensional)** | Reads vector coordinates and units, builds solids by extrusion/revolution, verifies bbox against source dimensions, exports real OBJ/GLB/STL. See `docs/CAD_CONVERSION.md`. |
| Raster image → 3D | **Real (local, outline) + optional Gemini Vision** | Local tracer or Gemini Vision material mask produces a polygon spec that the local extruder builds. Works best on clean 2D engineering line drawings. Shaded/2.5D/figure-like images yield a **silhouette extrusion**, not volumetric reconstruction; the result is flagged. Not engineering-validated. Blender MCP, Rodin and Claude Design routes stay `not_configured`. |
| PDF / TXT / Markdown ingestion and chunking | **Real (local)** | Text extracted locally (PyMuPDF for PDF), chunked, stored with source/page/section metadata. |
| Search / retrieval | **Real (local)** | SQLite FTS5 full-text retrieval over ingested chunks with basic scoring. Not a production vector/semantic RAG stack. |
| Copilot answers without Azure credentials | **Real (local fallback)** | Deterministic local logic that returns *actual retrieved excerpts*, builds citations only from real chunk IDs, and abstains when evidence is weak. |
| Copilot answers with Azure OpenAI configured | **Optional (real if configured)** | Azure OpenAI via the official SDK, grounded in retrieved excerpts. Unconfigured = local mode. |
| Azure AI Search | **Optional adapter** | Stub/adapter only; not required locally, not exercised in local mode. |
| Citations | **Real (local)** | Every citation references a chunk that was actually retrieved. The client never invents citations. |
| Specialist workflow trace | **Real (bounded orchestration)** | An explicit, typed 5-step orchestrator in Python. Durations are labelled simulated. Not unrestricted autonomous agents. |
| Parts lookup | **Mock** | In-process ERP/BOM adapter with realistic sample data. No real ERP/PLM call. |
| Work orders and approvals | **Real (local state machine), simulated approval** | Draft → pending approval → approved/rejected with history. The approver is a demo user; no real CMMS is called. |
| Asset Studio image-to-3D | **Simulated** | File intake, validation, persisted job record and a generated/downloadable task package. No uploaded file is executed and no model is actually generated. For a real model use the CAD Converter with a vector drawing. |
| ERP/BOM & CMMS integrations | **Mock** | Clearly labelled mock integrations with realistic data. "Test" performs a local check, not a real connection. |
| Object storage | **Local** | Filesystem under `backend/data/uploads` with generated names. Azure Blob is optional/future. |
| Plant telemetry / PLC / machine control | **None** | No connection to any machine, PLC, historian or safety system. Ever. |
| Identity, tenants, RBAC | **Out of scope** | Single local demo context. Plant/tenant concepts exist in the model but are not enforced. Do not use for multiple real customers. |

## Explicit POC boundaries

- No live ERP / PLM / MES / CMMS connections.
- No engineering-validated CAD reconstruction. DXF/SVG conversion is dimensionally faithful to the source drawing coordinates, but it is not GD&T validation, feature recognition, or PLM-authoritative model review.
- No production-grade vector RAG, embeddings evaluation or model benchmarking.
- No real-time OT connectivity or machine-control writes.
- No production HA, SRE, compliance certification or scale testing.
- No autonomous maintenance execution — consequential actions require human review.
- No OIDC, enterprise RBAC, row-level security or multi-tenancy.

## What would be needed for real use (productionization backlog)

1. **Identity & access** — OIDC/SSO, enterprise RBAC, tenant isolation and row-level security; audit logging.
2. **Engineering truth** — authoritative CAD/PLM ingestion, reviewed model ↔ component mappings, revision control and model validation against approved engineering records.
3. **AI quality** — production RAG with semantic/vector retrieval, reranking, embeddings evaluation, groundedness/citation-precision/abstention metrics, prompt management and regression evaluation sets.
4. **Enterprise integrations** — real ERP/BOM, PLM, CMMS/EAM and MES/historian adapters with retries, idempotency, credential management and IT/OT boundary controls.
5. **Security & safety** — secret management, hardened upload pipeline/malware scanning, full audit trail, human-in-the-loop enforcement, and strict read-only guarantees toward operational technology.
6. **Reliability & operations** — managed database, object storage, observability, HA/DR, backups, rate limiting and SLOs.
7. **Measurement** — controlled pilot with baselines for time-to-identify, time-to-find-procedure, work-order completeness/rework, first-time-right / MTTR, AI groundedness and workflow override rates. **No productivity or cost-saving claim should be made until measured against a customer baseline.**

## Legal / branding note

Working concept / POC. Not an official Infosys product or endorsement. All
names, plants, assets, documents and metrics are synthetic demo data.
