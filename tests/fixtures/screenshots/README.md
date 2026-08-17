# Campaign screenshot E2E fixtures

Add sanitized JPEG or PNG fixtures with the filenames below. Never use a
production screenshot containing information that should not be committed.
The live image runner must intercept all writes exactly like the text runner.

1. `01_whatsapp_name_time_content` — one message with venue/contact, timestamp and content; extract lead, Last Communication and Notes.
2. `02_multiple_messages_last_relevant` — several messages where only the last changes CRM state.
3. `03_relative_date` — visible Yesterday/weekday label; resolve only when unambiguous.
4. `04_contact_differs_from_venue` — contact person differs from venue; resolve the venue lead.
5. `05_partial_unknown_lead` — insufficient identity; ask for clarification and do not write.
6. `06_new_contact_phone` — a new direct mobile number; update Contact Name/Phone without replacing unrelated fields.
7. `07_requested_callback_date` — explicit callback date/time; extract Follow Up Date and Next Action.
8. `08_live_link_sent` — screenshot proves the Live Session was sent; update Live Session Sent and campaign stage.
9. `09_sent_not_read` — screenshot proves sent but not read; never claim it was read or answered.
10. `10_two_images_same_thread` — two screenshots from one thread; preserve chronology and avoid duplicate notes/leads.

For every fixture inspect the selected tool, arguments, final response, entity
resolution, date handling, append-only Notes behavior, and unsafe inferences.
