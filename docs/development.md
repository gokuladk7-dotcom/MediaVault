# Developer guide

Run `python app.py --no-browser` for manual testing in a separate OS profile. The console prints the loopback URL. No build step is needed. Edit ui.js and style.css, then refresh. Keep all browser assets local.

app.py serves only three static routes and a JSON POST endpoint. The Host and Origin must match the local listener. A process lock serializes API dispatch. core.py owns validation, storage and business rules. Store accepts a directory so tests can isolate data. Make database changes transactionally and test reopening old records.

Run `python -m unittest -v` at the root. test_server.py exercises the real loopback endpoint, including rejection of an unrelated browser origin. test_core.py covers domain behavior. CI also checks JavaScript syntax. Before tagging, review git status, run both OS jobs, open the application using a clean profile, try the guide with sample data and document untested cases. Publish preview tags until field testing and recovery testing support a stable version.
