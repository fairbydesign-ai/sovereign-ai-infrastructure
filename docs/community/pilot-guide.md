<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Pilot guide: trying the Developer Preview safely

**Current status (December 2026):** no external organisation has piloted the preview yet. This guide explains
how to try it safely and how to tell us what happened. We will publish pilot numbers only when they are real,
counted by a stated method, and shared with the participants' permission.

## Who this is for

The project is built for organisations that need to show control over AI without enterprise budgets:

- small non-profits and civil-society organisations,
- small and medium-sized enterprises in sensitive sectors,
- researchers, journalists and auditors who need to verify claims about AI systems,
- educational and public-interest institutions.

People affected by AI decisions are the beneficiaries of this work and are welcome as design participants,
even if they never operate the software.

## What a pilot is, and is not

| A pilot of v0.1.0 is | A pilot of v0.1.0 is not |
|---|---|
| Installing the preview on one computer and running the synthetic workflow | Connecting it to real tools, accounts, documents or people |
| Judging whether the controls and evidence make sense for your context | Evidence that your organisation's AI use is controlled or compliant |
| Trying to break it (please report what you find) | A security audit of the preview |

## Rules for a safe trial

1. **Synthetic data only.** Do not type real names, personal data, confidential information or credentials
   anywhere, including approval notes.
2. **One computer, loopback only.** Do not expose the port to a network.
3. **Keep checkpoints elsewhere** if you test evidence integrity.
4. If you find a security problem, report it **privately** following [SECURITY.md](../../SECURITY.md), not
   in a public issue.

## What to try (about 30 minutes)

1. Install it following the [quickstart](../deployment/quickstart.md). Note how long it takes and what went wrong.
2. Complete the five-minute walkthrough.
3. Export a bundle and verify it on a **different** computer with your own copy of `verify.py`.
4. Run the benchmark: `python benchmarks/run_benchmark.py`.
5. Read the [threat model](../threat-models/preview.md). Does it match the risks you care about?

## How to give feedback

Open a **Pilot feedback** issue (template in this repository). It asks for:

- whether installation succeeded, on which platform and Python version,
- whether you completed the workflow, and where you got stuck,
- whether export and independent verification worked,
- usability and accessibility problems (screen reader, keyboard-only, zoom, colour),
- what would need to change before you could use something like this for real work.

Only share what you are comfortable making public. Do not include personal data about anyone. If you would
rather give feedback privately, write to info@fairbydesign.org.

## How results will be reported

| Metric | Definition | Reported as |
|---|---|---|
| Installation success | pilots reporting a working install / pilots reporting | count with denominator |
| Task completion | pilots completing the walkthrough / pilots reporting | count with denominator |
| Independent verification | pilots verifying a bundle on another computer / pilots attempting | count with denominator |
| Issues found | confirmed issues, by category | linked issues |

Developer and maintainer tests are reported separately from pilot use, and internal use separately from
external use. Unknown values are reported as unknown, not as zero. No organisation will be named without its
written permission.

## Accessibility

The interface uses semantic HTML, labelled form controls, visible keyboard focus, a skip link, status text
that does not rely on colour, and a layout that works when zoomed or on narrow screens. It has **not** been
tested with assistive technology by disabled users yet. That testing is a goal for the pilot phase.
