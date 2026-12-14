# S16 verification maintenance: prior-report reader boundary

Frozen2026-12-14 Asia/Singapore before the repair implementation, within the same #134/#48 selected5h verification/decision work. No new story, experiment admission, capacity or live model execution. PR136 acceptance remains606dc46a/sourcebf7/CIfea/sametreef2f; PR137 candidate09145d7/CI8fcf69f is NOT yet qualified.

## Observed failure

Engineering49290296839 A1 macOS job151658611539 actually failed backup rehearsal prerequisite reading, not runner nonexecution. Failed artifact16753897502 and upstream16753822446 preserve accepted=false/file_limit, no observations,0children and[0,0,0]grants, protected originals unchanged. The accepted installed_job_controls_acceptance_v1 prior report is1095952B (SHA recorded in actual inventory), exceeding read_file default1048576B. It had already passed the original64MiB-per-file protected inventory and complete artifact-files manifest. Old evidence and original FAIL must remain unchanged; no retry is a substitute for this fix.

## Narrow repair and unchanged experimental bounds

Use a named8MiB maximum only for the three fixed prior qualification JSON reports read by smoke_dataset_backup.py after check_prior. This matches the existing minimum-recovery JSON-record reader boundary. Keep ordinary read_file default1MiB, write_json default1MiB, Catalog/CAS1MiB, manifest16KiB, fixture8MiB, raw-images64MiB, transcripts8MiB, combined child stdout/stderr1MiB and backup own outer-report1MiB exactly unchanged. Preserve safe owner/type/no-follow/hardlink/fingerprint checks; validate expected kind and accepted=true as before. Do not trim, edit or substitute upstream reports, relax an oracle, modify any protected input, or open old Catalogs. A report above8MiB still refuses before opening it.

All24child/32operation/8SQL/8restore/30s/shared180s and original17job/caps/SDK32/SAME180s remain. This changes a metadata admission bound, not an experimental operation budget; record the distinction explicitly. Publicsrc/SDK/CLI/schema and both old frozen contracts remain untouched.

## Remote regression

Retain existing driver tests and add real file-boundary tests: valid prior JSON above1MiB but within8MiB is accepted; exact8MiB accepted; over8MiB refuses beforeopen; generic1MiB reads still refuse the same oversized metadata file. Use the actual helper used bymain. All Python/import/test/lint/build/install only remoteGHA CPU. Parent preserves old091 failed raw/ZIP and zero-child observation, then qualifies the new source with the unchanged required remote checks. No modelworkflowdispatch, GLM call, new research, budget refund/reset, AWS, old24/ACK rerun, new gate, beta orS17; M1DISABLED/humanPENDING/securityNOT_PERFORMED.
