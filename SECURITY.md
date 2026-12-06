# Security

CaseSort AI is a prototype. It uses demo logins (password `demo`) and Flask's development server, and it is **not** meant for real client data.

If you find a security problem, please do not open a public issue. Email molinee2024@fau.edu with the details and how to reproduce it.

Built-in protections worth knowing about:

- Matter-level access: paralegals and attorneys only see matters they are assigned to (`casesort/access.py`).
- The code has no email, SMS, or phone client. Its only outbound call is the optional Claude extractor (`tests/test_controls.py::test_fr11_code_has_no_way_to_contact_anyone`).
- Uploads are limited to text, PDF, and image files of 10 MB or less, and file names are sanitized.
- The audit log is insert-only.
