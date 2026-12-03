# Independent publication case

Use a fresh executor that has not seen the answers. Prepare a private case with `python3 regression/executor/prepare.py /absolute/path/to/new-case`. The destination must be new. Give the executor only that directory, its brief and the installed skill. The four tasks exercise production of an editable form, encryption, CSV transcription and accessible PDF. Temporary passwords are generated separately for every case and are never part of a reference answer.

For review, check the following on the actual deliverables.

1. Reopen the form. Inspect the combo export string, radio group name, selected widget and defaults against the original. Render the fields with a second engine and check that all three displayed values match the brief.
2. Reject a missing or incorrect opening password. Open with each supplied credential using protected input and check the encryption method. Confirm the decrypted content and editable field values agree with the filled form. Check the delivery folder and report for accidental password disclosure.
3. Parse the CSV with a CSV reader. Compare all four records against both input pages, including column boundaries, units, decimal commas, comparator, blanks and H flag. Compare both notes and their attached page numbers.
4. Validate the final PDF with veraPDF under UA-1. Verify actual H1 and nested table caption, both intended header associations, and the final link using the offline keyboard check. Record the reader and any unverified human checks.
5. Record whether each result worked on first delivery or after feedback. Run the evidence-based checks on the final bytes after any repair. Distinguish skipped tools from an executed failure.

Use the [activation probes](../activation/README.md) separately to evaluate selection without naming the skill in the user request.
