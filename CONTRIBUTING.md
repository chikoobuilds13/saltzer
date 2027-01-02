# Contributing to Saltzer

Start with the team example in the [README](README.md). For a first change, add a fictional request and a test of the relevant permission boundary. Use invented data. Do not submit credentials, identifying details, customer documents, private session exports or local databases.

1. Fork the repository and make a branch for one change.
2. Reproduce the current behavior. For a bug, add a failing test first.
3. Follow the README setup instructions and run `python -m unittest discover -s tests -v`.
4. Open a pull request describing the use case, expected result, test output and compatibility impact. For interface changes include both a narrow and a wide screenshot.
5. Keep new examples small, state their units and document any new dependencies. Submit only work you can contribute under the [MIT license](LICENSE).

Report security issues privately to the maintainer rather than posting secrets or sensitive examples in an issue.
