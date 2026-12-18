# AGENTS.md

The rules for building sets ship with the package, in `in2lambda/AGENTS.md`; `in2lambda --guide` prints them. This file holds the rules for changing in2lambda. An agent that changes in2lambda follows both.

## Changing in2lambda

- Format with `black`. Run `pytest --doctest-modules in2lambda tests` before committing.
- A rule that belongs to one response type goes in that type's class: `payload_types`, `_validate`, `_all_tests`, `_serial`, `_grade_params`. `json_convert.py` calls these on every area and names no response type.
- in2lambda checks that content is well formed: types, shapes, required fields. It never reproduces the logic of an evaluation function, such as a tolerance or an equivalence rule.
- A change to the JSON format needs evidence from a real export. Real exports are in `tests/fixtures/exports/`.
