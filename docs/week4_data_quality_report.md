# Data Quality, Bias, and Responsible Data Report — JomLah AI

## 1. Data Quality Scorecard
| Dimension | Rating (1–5 / N.V.) | Evidence | Action / limitation |
|---|---:|---|---|
| Completeness | 3 / 5 | Structured transit matrices (`LRT3_Shah_Alam_Line_Fare.csv`: 400 rows; `MRT_Kajang_Line_Fare.csv`: 961 rows; 1,361 total records) have `0` null cells. However, regional tourism PDFs (Penang, Malacca) and attraction ticket schedules are not yet ingested into the active chunk store. | Route structured fare matrices to SQLite (`jomlah_local.db`) and ingest regional tourism PDFs before full RAG retrieval testing. |
| Consistency | 3 / 5 | Pairwise transit matrices maintain symmetric origin-destination station coverage (`F_ij == F_ji`), but fare cells contain string prefixes (`"RM 0.80"`–`"RM 6.40"`), and the Topic 3 lineage JSON left `.metadata['source']` empty (`{}`) during chunk reconstruction. | Strip `"RM "` prefixes and cast fare columns to `float64`; map `source_filename` directly into `.metadata['source']`. |
| Accuracy | 4 / 5 | Transit fares align with official MyRapid cash/token schedules (`RM 0.80`–`RM 4.90` on LRT3; up to `RM 6.40` on MRT Kajang) with `0` corrupted characters (`\x00`, ``). Limitation: cashless Touch 'n Go (~10% discount) and concession fares are not yet separated. | Add `cashless_fare` and `concession_fare` columns in SQLite and cross-verify 20 random OD pairs against official MyRapid tables. |
| Timeliness | 3 / 5 | Reflects 2026 Klang Valley rail network schedules (20 active Phase 1 LRT3 stations and 31 MRT Kajang stations), though `source_version` in the lineage JSON is currently marked `"Not verified"`. | Verify and log official publication dates (`2026 Schedule`) in the lineage manifest and exclude shelved LRT3 Phase 2 stations. |
| Uniqueness | 5 / 5 | Exact SHA-256 deduplication (`Cell 5`) confirmed `0` duplicate records across ingested artifacts (`Before: 1`, `After exact deduplication: 1`, `Exact duplicates found: 0`), and tabular station-pair keys are unique. | Retain SHA-256 hashing (`source_sha256` and chunk-level hashes) in `Cell 5` when ingesting multi-page tourism PDFs. |

---

## 2. Validation and Data-Defect Findings

Automated validation was executed via **Cell 2** (chunk inventory) and **Cell 4** (`pandera.DataFrameSchema` with `lazy=True`), logging failures to `docs/week4_validation_failures.csv`:

1. **Text Present (`text.str.strip() != ""`)**
   * **Quality Concern:** Empty or whitespace-only chunks provide zero semantic evidence for RAG grounding (`NFR2`).
   * **Observable Condition:** `char_count > 0` after `.strip()`.
   * **Failures & Percentage:** `0` failures (`0.0%`).
   * **Examples:** None observed; all loaded records contained non-empty strings.
   * **Decision:** **Hard fail** — block ingestion of any empty chunk.

2. **Source Metadata Present (`source.str.strip() != ""`)**
   * **Quality Concern:** Chunks without provenance metadata cannot be traced or cited in user itineraries (`RAI4`).
   * **Observable Condition:** `meta.get('source', '').strip() != ""`.
   * **Failures & Percentage:** `1` failure out of `1` loaded manifest record (`100.0%` on the raw JSON hand-off test).
   * **Examples:** `Chunk 0` (Lineage JSON for `S01` / `LRT3_Shah_Alam_Line_Fare.csv`) rendered `Source: ? | Page: ?` because `source_filename` was stored inside `page_content` while `.metadata` was initialized as `{}`.
   * **Decision:** **Hard fail** — quarantine unattributed chunks and enforce explicit `metadata={"source": source_filename}` mapping during ingestion.

3. **Minimum Useful Length (`char_count >= 100`)**
   * **Quality Concern:** Truncated text fragments or CSV header artefacts lack sufficient route or pricing context.
   * **Observable Condition:** `len(text.strip()) >= 100`.
   * **Failures & Percentage:** `0` failures in the JSON hand-off run (`0.0%`); flagged during manual tabular review for raw CSV header rows and short minimum-fare notes.
   * **Examples:** Raw LRT3 header row (station code artefact only → **Remove**) vs. MRT minimum fare note (`RM 0.80` base fare rule → **Retain** as valid short exception).
   * **Decision:** **Warning / Manual review** — inspect short chunks (`< 100` chars) to separate header noise from valid fare rules.

4. **Fare & Character Integrity (`~corrupted_char` & `"RM"` format check)**
   * **Quality Concern:** Encoding corruption (`\x00`, ``) or malformed currency strings break numerical itinerary budgeting (`NFR2` & `RAI1`).
   * **Observable Condition:** `('\x00' not in text) and ('' not in text)` and valid `RM` numeric formatting on fare records.
   * **Failures & Percentage:** `0` corrupted-character failures (`0.0%`); formatting warning noted on `"RM "` string prefixes in `prepared_table.csv`.
   * **Examples:** Values formatted as `"RM 2.40"` require string stripping before SQL float casting.
   * **Decision:** **Hard fail** on corrupted characters; **Correct** currency strings via numeric normalization.

---

## 3. Duplicate and Anomaly Findings
* **Exact Duplicates:** `Cell 5` normalized whitespace (`re.sub(r'\s+', ' ', ...)`) and computed SHA-256 digests (`hashlib.sha256`). Across the active chunk inventory, `0` exact duplicates were detected (`docs/week4_duplicate_review.csv` generated with `0` duplicate rows).
* **Suspicious Outliers & Anomalies:**
  * **Lineage-as-Chunk Anomaly:** Loading the Topic 3 lineage JSON directly into `chunks` produced a single metadata manifest chunk rather than granular text chunks or relational rows.
  * **Station-Pair Diagonal Zeros (`RM 0.00`):** Origin-to-same-station diagonal entries (`20` on LRT3, `31` on MRT Kajang) legitimately equal `RM 0.00` and must be excluded from minimum-fare assertions (`RM 0.80`–`RM 6.40`) so they are not misclassified as missing data.
* **Contradictions & Extraction Problems:** No contradictions exist between LRT3 and MRT matrices, though cross-line interchange fares (e.g., Bandar Utama transfer between MRT Kajang and LRT3) are not yet linked in a unified graph table.
* **Provenance Preserved & Actions Taken:** Every ingested file retains `source_id` (`S01`, `S02`), `source_filename`, `source_sha256`, and `prepared_sha256`. Cleaned outputs were serialized to `data/chunks_clean.pkl` and `data/prepared_chunks_clean.jsonl`, and coverage plots were exported to `docs/week4_coverage_by_source.png`.

---

## 4. Representation, Coverage, and Bias Assessment

### Coverage Evaluation Against Project Scope
* **Klang Valley Rail Transit Fares (`NFR2`):** *Expected:* Complete pairwise matrices for LRT3 & MRT Kajang. *Actual:* `1,361` verified rows in `prepared_table.csv` (`0` nulls). *Gap:* **Low** (only interchange transfer mapping pending).
* **Regional Tourism Guides — Penang & Malacca (`RAI1`):** *Expected:* Official heritage/food guides with operating hours and ticket details. *Actual:* `0` active text chunks indexed in the current run. *Gap:* **High**.
* **Demographic Pricing Tiers — MyKad vs. Non-MyKad (`RAI1`):** *Expected:* Dual-tier attraction ticket pricing schedules. *Actual:* `0` attraction pricing documents indexed yet. *Gap:* **High**.

### Evidence-Based Bias Risks & Propagation Paths

1. **Representation Bias (Geographic Skew Toward Klang Valley)**
   * **Propagation Path:** Source selection prioritizes Klang Valley rail CSVs (`1,361` rows) while Penang/Malacca PDFs remain unindexed (`0` chunks) → Prepared corpus contains 100% Klang Valley transit records → Vector retrieval lacks non-KL destination context → User itineraries over-recommend Kuala Lumpur attractions and fail or hallucinate on Penang/Malacca trips.
2. **Historical Bias (MyKad vs. Foreign Tourist Pricing & Shelved LRT3 Stations)**
   * **Propagation Path:** Historical tourism/transit documents mix citizen (`MyKad` / `My50`) and foreign tourist pricing tiers or outdated pre-2026 LRT3 station plans → Prepared corpus lacks explicit `user_tier` tags if uncleaned → Retrieval mixes citizen and tourist rates or retrieves shelved Phase 2 stations → Local users receive inflated budget estimates or invalid transit stops.
3. **Measurement Bias (Cash/Token Fare Proxy vs. Cashless & Concession Rates)**
   * **Propagation Path:** Transit CSVs record single cash/token fares (`RM 0.80`–`RM 4.90`) as a proxy for all riders → Prepared SQLite table omits ~10% cashless Touch 'n Go discounts and 50% concession rates → Cost calculator queries cash-only column → Flowchart budget systematically overestimates travel expenses for cashless commuters and students.

---

## 5. Privacy, Consent, Rights/Access, and Data Governance
* **Source Ownership, Version & Provenance:** Sources `S01` (`LRT3_Shah_Alam_Line_Fare.csv`) and `S02` (`MRT_Kajang_Line_Fare.csv`) are tracked via SHA-256 hashes and file timestamps. *Unresolved Gap:* `source_version` and `source_owner` (`Prasarana / MRT Corp`) are currently marked `"Not verified"` in the lineage JSON.
* **Rights / Access Basis:** Publicly available commuter fare schedules used strictly for non-commercial academic prototype development. *Unresolved Gap:* `access_rights` is flagged `"Not verified"` and requires explicit documentation before adding third-party tourism brochures.
* **Personal / Sensitive Data & Consent Basis:** `0` personal or PDPA-regulated records exist in the corpus (public station names and fares only). Under `RAI3`, user prompts and itinerary inputs follow a stateless **zero-retention policy**, requiring no personal data collection or PDPA consent forms.
* **Update & Version-Control Owner:** **Project Lead (Data Ingestion)** owns SHA-256 hash verification and semesterly updates; superseded fare tables must be flagged `is_active = False` before overwriting `jomlah_local.db`.

---

## 6. Mitigation Plan and Residual Risk
| Issue | Evidence | Action | Owner / timing | Residual risk |
|---|---|---|---|---|
| Missing `.metadata['source']` on JSON hand-off | `Cell 3` & `Cell 4` flagged `Source: ?` (`1` validation failure) | Separate lineage JSON from retrieval chunks; map `source_filename` into `.metadata['source']` for all text/row chunks | Data Pipeline Owner / Before Topic 5 indexing | **Low** — Automated Pandera hard-fail blocks unattributed chunks. |
| Missing Penang & Malacca regional coverage | `Cell 6` shows `0` regional tourism chunks indexed | Ingest official Penang & Melaka tourism PDFs tagged with `region_scope` metadata | Project Lead / Within 1 week | **Moderate** — Outer-state rural towns outside KL, Penang, and Malacca remain out-of-scope. |
| Unverified governance fields (`source_version`, `access_rights`) | Lineage JSON displays `"Not verified"` | Update lineage manifest with `2026 Schedule` version and MyRapid public-use terms | Data Governance Lead / Immediate | **Low** — Public transit schedules carry minimal licensing risk. |
| Cash-only fare proxy & string `"RM "` formatting | `prepared_table.csv` stores `"RM "` strings without cashless/concession columns | Strip `"RM "` prefix, cast to `float64`, and add `cashless_fare` / `concession_fare` columns in SQLite | Backend Engineer / Before SQL tool integration | **Low** — Promotional seasonal passes (e.g., `My50`) still require rule-based notes. |

---

## 7. Impact on Topic 2 Requirements / Evaluation Criteria
If the unresolved data issues above remain, the following Topic 2 requirements and evaluation thresholds are at risk of failing:
* **NFR2 (Correctness & Grounding — $\ge 85\%$ Context Precision & Zero Hallucinated Fares):** Leaving `"RM "` prefixes unparsed or relying on LLM text generation instead of normalized SQLite numeric lookups will cause arithmetic errors in flowchart edge weights and fail exact-match fare evaluations.
* **RAI1 (Fairness — TPR Disparity Ratio between `0.80` and `1.25`):** Without ingesting Penang/Malacca guides and separating `MyKad` vs. `Non-MyKad` pricing tiers, slice-based evaluation across the 40-query stratified benchmark will fall below the `0.80` disparity threshold due to Klang Valley over-representation.
* **RAI4 (Transparency & Explainability):** Unmapped `.metadata['source']` fields (`Source: ?`) will break mandatory citation rendering on generated itinerary nodes.

---

## 8. Topic 4 Quality Gate Decision
**Decision: GO WITH CONDITIONS**

JomLah AI is approved to proceed to downstream RAG indexing and SQLite integration **only under the following mandatory conditions**:
1. **Separate Lineage from Retrieval Chunks & Enforce Source Metadata:** Remove the Topic 3 lineage manifest JSON from the ChromaDB chunk list and verify `0` `missing_source` failures in `Cell 4` (`docs/week4_validation_failures.csv`) for all indexed chunks.
2. **Normalize Transit Fare Schema in SQLite:** Route `prepared_table.csv` (`1,361` LRT3 and MRT Kajang rows) into `jomlah_local.db` with `"RM "` prefixes stripped and cast to `float64` (`0` nulls, `RM 0.80`–`RM 6.40` valid non-diagonal range).
3. **Complete Governance Fields & Regional Coverage Ingestion:** Update `source_version` and `access_rights` from `"Not verified"` to verified 2026 records, and ingest Penang and Malacca tourism documents with `region_scope` and `user_tier` (`mykad` / `tourist`) metadata tags prior to running the 40-query `RAI1` fairness benchmark.