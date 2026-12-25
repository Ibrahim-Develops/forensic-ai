# Requirements: where they are and how they are tested

This table follows section 3.2, chapter 4 and section 6.1 of the [SRS](SRS_Forensic_AI_Sketch_FYP.pdf). Test names are functions in `backend/tests`. The search `pytest -k tc_gen_02` runs the tests of one test case.

## Functional requirements

| Requirement | Where | Test case and test |
| --- | --- | --- |
| FR-AUTH-01 Login | `routers/auth.py`, `security.py`, page Sign in | TC-AUTH-01 `test_tc_auth_01_login_opens_the_system` |
| FR-AUTH-02 Roles | `security.py`, `access.py` | TC-AUTH-02 `test_tc_auth_02_…` (2 tests), `test_every_route_needs_a_login` |
| FR-AUTH-03 Account creation | `routers/admin.py`, page Investigators | TC-AUTH-03 `test_tc_auth_03_only_the_admin_creates_accounts` |
| FR-CASE-01 Create case | `routers/cases.py`, page Cases | TC-CASE-01 `test_tc_case_01_create_case` |
| FR-CASE-02 List, search, filter | `routers/cases.py`, page Cases | TC-CASE-02 `test_tc_case_02_search_by_number_title_date_and_status` |
| FR-CASE-03 History | `routers/cases.py`, tab History | TC-CASE-03 `test_tc_case_03_timeline_shows_everything_in_order` |
| FR-DESC-01 Free text | `routers/descriptions.py`, tab Description | TC-DESC-01 `test_tc_desc_01_free_text_is_saved_with_the_case` |
| FR-DESC-02 Guided form | Tab Description, Guided form | TC-DESC-02 `test_tc_desc_02_guided_form` |
| FR-DESC-03 Missing and unclear details | `nlp/extractor.py`, `nlp/schema.py` | TC-DESC-03 `test_tc_desc_03_missing_details_are_listed_but_do_not_block`, `test_unclear_words_are_pointed_out` |
| FR-NLP-01 Extraction | `nlp/extractor.py` | TC-NLP-01 `test_tc_nlp_01_extraction_accuracy` |
| FR-NLP-02 Normalisation | `nlp/lexicon.py` | TC-NLP-02 `test_tc_nlp_02_everyday_words_become_schema_values` |
| FR-NLP-03 Edit attributes | Tab Attributes | TC-NLP-03 `test_tc_nlp_03_corrected_attributes_are_used` |
| FR-GEN-01 Prompt builder | `services/prompts.py` | TC-GEN-01 `test_tc_gen_01_…` (2 tests). The example of SRS 5.6 is matched word for word |
| FR-GEN-02 Four variants with seeds | `worker/engine.py`, `worker/run.py` | TC-GEN-02 `test_tc_gen_02_…`, with the real model in `test_gpu.py` |
| FR-GEN-03 Front-face guidance | `services/face_outline.py`, `worker/guide.py` | TC-GEN-03 `test_tc_gen_03_the_outline_is_centred_and_follows_the_description` |
| FR-GEN-04 Queue | `services/queue.py`, `worker/run.py` | TC-GEN-04 `test_tc_gen_04_jobs_wait_in_order_and_show_progress` |
| FR-REF-01 Change one feature | `nlp/instructions.py`, `worker/regions.py` | TC-REF-01 `test_tc_ref_01_…`, with the real model in `test_gpu.py` |
| FR-REF-02 Region edit | `services/sketches.py`, brush in Refine | TC-REF-02 `test_tc_ref_02_…`, with the real model in `test_gpu.py` |
| FR-REF-03 Version tree | `models.py`, version tree in Sketches and Refine | TC-REF-03 `test_tc_ref_03_three_refinements_make_a_chain_of_four` |
| FR-VER-01 Side by side | `routers/sketches.py`, tab Compare | TC-VER-01 `test_tc_ver_01_compare_shows_what_differs` |
| FR-VER-02 Final sketch | `routers/sketches.py`, Mark as final | TC-VER-02 `test_tc_ver_02_one_final_sketch_per_case` |
| FR-REP-01 PDF report | `services/reports.py`, tab Report | TC-REP-01 `test_tc_rep_01_report_contains_the_whole_case` |
| FR-REP-02 AI label | `services/labels.py`, `services/reports.py` | TC-REP-02 `test_tc_rep_02_notice_on_every_page_and_image` |
| FR-ADM-01 User management | `routers/admin.py`, page Investigators | TC-ADM-01 `test_tc_adm_01_deactivate_and_reset` |
| FR-ADM-02 Audit log | `services/audit.py`, page Audit log | TC-ADM-02 `test_tc_adm_02_audit_log`, `test_the_audit_log_cannot_be_changed` |
| FR-ADM-03 Model settings | `routers/admin.py`, page Image model | TC-ADM-03 `test_tc_adm_03_model_settings_are_used_for_the_next_generation` |

## Other requirements

| Requirement | How it is met | Checked by |
| --- | --- | --- |
| NFR-PERF-01 Queries within 2 s | Indexed PostgreSQL queries, lists come in pages | `test_queries_answer_within_two_seconds_on_average` |
| NFR-PERF-02 Extraction within 2 s | A few milliseconds per description | `test_extraction_takes_less_than_two_seconds` |
| NFR-PERF-03 Four variants within 60 s on 8 GB | Not tested: no 8 GB card was available. Every real time is stored and shown on the page Image model | See [EVALUATION.md](EVALUATION.md) |
| NFR-PERF-04 Five waiting jobs | The queue is a database table, so waiting jobs also survive a restart | `test_tc_gen_04_…`, `test_interrupted_jobs_return_to_the_queue` |
| NFR-SEC-01 bcrypt, cost 10 or more | Cost 12. The backend does not start with less than 10 | `test_passwords_are_stored_as_bcrypt_hashes` |
| NFR-SEC-02 HTTPS, JWT expiry | See "HTTPS" below. Tokens end after 8 hours, and at once when an account is deactivated or its password changes | `test_tokens_expire_and_cannot_be_forged` |
| NFR-SEC-03 Own cases only | `access.py` checks the owner on every route. Administrators can read but not change | `test_admins_can_look_but_not_change_case_content` |
| NFR-SEC-04 Everything is logged | `services/audit.py`. No route changes or removes an entry | `test_tc_adm_02_audit_log` |
| NFR-SEC-05 Files only for authorised users | Files are never served directly, only through routes that check the user | `test_tc_auth_02_nothing_of_another_users_case_can_be_reached` |
| 4.3 Daily backups | `services/backup.py`, `restore_backup.bat` | `test_daily_backup_can_be_restored` |
| 4.3 A failed job deletes nothing | Each sketch is saved as soon as it is drawn. A retry continues after the finished ones | `test_a_failed_job_keeps_finished_sketches_and_can_be_retried` |
| 4.4 One feature without retyping | Refine | `test_tc_ref_01_…` |
| 4.4 Missing details as prompts | "Ask the witness" with one question per detail | `test_tc_desc_03_…` |
| 4.5 Labels, no claim of identity | Notice in the picture itself, in its file details and on every page | `test_tc_rep_02_…`, `test_no_wording_claims_an_identity` |
| 4.5 Licences | Only models from the fixed list in `worker/catalogue.py` can be chosen | `test_tc_adm_03_…` |
| 4.5 Word filter | `services/word_filter.py`. A refused description is logged | `test_descriptions_that_insult_a_group_are_refused_and_logged` |
| 3.1.1 WCAG 2.1, responsive | Labels, keyboard use, visible focus, contrast, reduced motion. Looked at in 375, 768 and 1360 pixels width | By hand |

The database schema follows SRS 5.4 and 5.5 with the additions listed below.

## Where the system differs from the SRS, and why

1. **HTTPS.** On the same computer the address is `http://127.0.0.1:8000`, because that traffic never leaves the machine and a self-made certificate would show a browser warning. As soon as other computers may connect, the system only starts with HTTPS.
2. **Changing one feature.** The same seed with a changed prompt still alters the whole face a little. Therefore only the area of the chosen feature is drawn anew with the same seed and the new prompt. All other pixels are copied from the parent sketch. Without the front-face guide the area is unknown, and the whole face is drawn again with the same seed.
3. **Scars, moles and birthmarks** are drawn by the program as pencil strokes at the described place. The image model cannot tell left from right and spreads such marks over the face. A mark without a known place is not drawn at all.
4. **Features nobody described** are left to the image model, with one exception: a man whose facial hair was not described is drawn clean-shaven. The model would otherwise give most men a beard.
5. **Image model.** The default is DreamShaper 8, a version of Stable Diffusion 1.5 that draws clearer faces. The original Stable Diffusion 1.5 can be chosen on the page Image model.
6. **4 GB graphics cards.** The worker moves the parts of the model in and out of the graphics memory, so the system also runs below the 8 GB of SRS 2.4. This costs time.
7. **Several attribute sets per description.** Sketches keep the attributes they were drawn with. A later correction creates a new set instead of changing the history.
8. **Additional tables and columns**: jobs of the queue, model settings, the state of the worker, reviewer notes, and the time of deletion. Deleted cases disappear from all lists but stay in the database, because the audit log refers to them.
9. **Tailwind CSS 3.4** instead of version 4, which no longer supports all browsers named in SRS 2.4.
