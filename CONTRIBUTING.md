# Contributing to Prospectus2D

Follow the [README](README.md) to install the project in editable mode. Make changes in `src/prospectus2d/`. Code contributions are licensed under GNU GPL version 3.

1. Create a branch for your change.
2. For changes to import, interpolation, project storage or export, include a synthetic test case that demonstrates the expected behavior.
3. Run `python -m unittest discover -s tests -v` in the installation environment. Interface tests require Tk and a graphical session.
4. For distribution changes, build the wheel and run the synthetic example from the installed package.
5. In your pull request, explain how the change affects users and how you tested it. Update the [user guide](docs/user-guide.md) if the workflow changes.

Keep private field data in `local-data/` during development. Only commit examples you have permission to share.
