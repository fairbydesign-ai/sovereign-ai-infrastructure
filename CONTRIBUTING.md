# Contributing

Thank you for your interest. This project is at an early stage, and FairByDesign currently maintains it.
There is not yet an established contributor community, so early contributions have a real influence on
its direction.

## Ways to contribute

- **Review**: challenge the framework, the reference architecture or a threat model. Open an issue with your reasoning and sources.
- **Research proposals**: use the *Research proposal* issue template.
- **Independent reproduction**: when a study is published, try to reproduce it and report your findings with the *Reproduction report* template, whether they confirm or contradict ours.
- **Documentation and accessibility**: clearer explanations, translations, and accessibility fixes.
- **Code**: through pull requests (see below). Run `python -m unittest discover -s tests -t .` and `python benchmarks/run_benchmark.py` before opening one.

## Ground rules

1. **No fabricated functionality or results.** Do not present placeholder code as working, and do not report calibration or test output as findings. Mark work as *implemented*, *experimental* or *planned*.
2. **No secrets or personal data.** Never commit credentials, API keys, tokens, `.env` files, real personal data, or raw evidence that contains sensitive information. Use synthetic data.
3. **Cite primary sources**, with dates. Keep law, guidance, standards and FairByDesign recommendations clearly separate.
4. **No implied endorsement.** Do not suggest that any standards body, funder or company endorses this project unless that is formally true.
5. **Licensing.** By contributing, you agree that your code is licensed under Apache-2.0 and your documentation under CC-BY-4.0, as described in the README. Only contribute work you have the right to license this way. Include third-party material only with a compatible licence, and record it.

## Pull requests

1. Open an issue first for anything beyond a small fix, so we can agree the approach.
2. Keep pull requests focused, and describe what changed and why.
3. Add or update tests for code changes. All tests must pass.
4. Add an SPDX licence identifier to new source files.
5. Update `CHANGELOG.md` under **Unreleased**.
6. Sign off your commits (`git commit -s`) to confirm the [Developer Certificate of Origin](https://developercertificate.org/).

## Conduct

Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
