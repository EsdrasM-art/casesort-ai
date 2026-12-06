# Validation evidence

Run with `pytest`. All 62 tests pass with the offline extractor (no key, no network). CI runs them on every push.

## Functional requirements

| ID | Requirement (short) | Test(s) | Result |
|---|---|---|---|
| FR-01 | Register each document under one matter with source, type, timestamp | `test_fr01_documents_register_under_one_matter_with_metadata` | Pass |
| FR-02 | Extracted facts are labeled "candidate" until reviewed | `test_fr02_extracted_facts_start_as_candidates` | Pass |
| FR-03 | Extracted dates match their source and link back to it | `test_fr03_dates_match_source_and_link_back` (date read from a PDF) | Pass |
| FR-04 | A matter with no date is flagged, not hidden | `test_fr04_matter_with_no_date_is_flagged_not_hidden`, `test_nfr08_nothing_is_ranked_before_staff_review` | Pass |
| FR-05 | Conflicting dates are flagged with both values and sources | `test_fr05_conflicting_dates_are_flagged_with_both_values` | Pass |
| FR-06 | Queue is soonest-first across appointments, hearings and deadlines | `test_fr06_queue_is_soonest_first_across_date_types`, `test_priority_mode_orders_by_level_then_date` | Pass |
| FR-07 | Staff confirm, correct or reject; a correction re-ranks the queue | `test_fr07_correction_updates_value_and_requeues`, `test_correction_needs_a_reason_and_a_real_date`, `test_conflict_clears_when_staff_reject_one_value` | Pass |
| FR-08 | Manual override records who, when and why | `test_fr08_override_needs_reason_and_is_logged`, `test_pinned_matter_goes_first` | Pass |
| FR-09 | All documents for a matter come back together | `test_fr09_all_documents_for_a_matter_come_back_together` | Pass |
| FR-10 | Every action logged with identity and time; history can be rebuilt | `test_fr10_history_of_a_matter_can_be_rebuilt` | Pass |
| FR-11 | Never contacts a client or outside party | `test_fr11_code_has_no_way_to_contact_anyone` (scans the code: no mail/SMS libraries; the only URL is the optional Claude API) | Pass |
| FR-12 | Never shows legal advice, case value or a recommended action | `test_fr12_prohibited_language_is_detected`, `test_fr12_ai_output_with_advice_is_dropped`, `test_every_page_renders_without_advice_language` (renders 31 pages) | Pass |
| FR-13 (new) | Every flag becomes a task with an owner and a due date | `test_every_flag_has_a_task_with_owner_and_due_date`, `test_overdue_task_is_detected` | Pass |
| FR-14 (new) | Hearing or filing-deadline conflicts go to the attorney; only the attorney closes them | `test_hearing_conflict_goes_to_the_attorney`, `test_date_tasks_cannot_be_closed_by_hand` | Pass |
| FR-15 (new) | Show the names of the individuals on each document | `test_fr15_names_of_individuals_are_read_from_documents`, `test_fr15_names_are_shown_per_document_with_review_status` | Pass |
| FR-16 (new) | "Coming in": upcoming appointments in arrival order, with every file on the case linked; unconfirmed or conflicting times shown and labeled | `test_fr16_coming_in_lists_visits_in_arrival_order_with_files`, `test_fr16_unconfirmed_or_conflicting_visit_is_shown_not_hidden`, `test_fr16_coming_in_respects_matter_access`, `test_home_page_is_coming_in` | Pass |
| FR-17 (new) | Documents list sorted by priority (most urgent, needs attention, case priority, newest), type filter, star important documents | `test_fr17_documents_sorted_most_urgent_first`, `test_fr17_important_document_goes_to_the_top`, `test_fr17_needs_attention_puts_problem_files_first`, `test_fr17_case_priority_and_type_filter`, `test_star_from_the_browser` | Pass |
| FR-19 (new) | Staff add their own follow-up task to a case with an owner and a due date | `test_staff_can_add_their_own_task`, `test_add_task_from_the_browser` | Pass |
| FR-20 (new) | Filter the audit log by field, action, person, case or text | `test_audit_log_can_be_filtered`, `test_audit_filter_page` | Pass |
| FR-18 (new) | Search by name, case number, file name or document text, only within the user's cases; open the original file | `test_fr18_search_by_name_case_and_file`, `test_fr18_search_finds_words_inside_documents`, `test_fr18_search_only_returns_cases_the_user_can_see`, `test_search_box_works_from_the_browser`, `test_original_file_opens_only_for_allowed_users`, `test_opening_a_file_is_logged` | Pass |

## Non-functional requirements

| ID | Category | How it was checked | Result |
|---|---|---|---|
| NFR-01 | Response time | Queue is computed on every page load from the database, so a confirmed change shows on the next load. `test_fr07…` checks the re-rank right after a correction. | Pass (immediate, target was 2 min) |
| NFR-02 | Source traceability | `test_nfr02_every_candidate_has_a_source_found_in_its_document`, `test_made_up_quote_is_dropped_by_grounding_check` | Pass |
| NFR-03 | Privacy | Default extractor makes no network call. Claude mode is opt-in and documented as synthetic-data only. | By design, not automated |
| NFR-04 | Security / access | `test_nfr04_paralegal_cannot_see_or_change_other_matters`, `test_sam_is_blocked_from_pats_matter_in_the_browser`, `test_attorney_is_read_only_for_staff_actions`, `test_audit_log_is_admin_only`, `test_pages_require_login` | Pass |
| NFR-05 | Review-status visibility | Database `CHECK` constraints allow only fixed status values; every row in the UI shows its status tag. | Pass (by schema) |
| NFR-06 | Readability | Queue shows matter, client, next date, type, priority, follow-up and next task in one row (see screenshot). | Manual check |
| NFR-07 | AI operating context | AI only proposes items; `test_ai_answer_is_checked_before_it_is_stored`, `test_ai_failure_falls_back_to_offline_rules_and_is_logged`, `test_bad_json_from_ai_raises_so_fallback_runs` | Pass |
| NFR-08 | Retained human authority | `test_nfr08_nothing_is_ranked_before_staff_review`, `test_hearing_conflict_goes_to_the_attorney` | Pass |
| NFR-09 | Auditability | `test_fr10_history_of_a_matter_can_be_rebuilt`; audit rows are insert-only in code | Pass |
| NFR-10 | Reliability | `test_nfr10_unreadable_document_is_kept_and_flagged`, `test_ai_failure_falls_back…` | Pass |

## What was not validated

- Live calls to the Claude API. The AI path was tested with a fake client that returns a fixed reply or raises a network error.
- Real documents or real users. Everything is synthetic.
- Load, concurrency, or production deployment.
