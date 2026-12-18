# Contributing

## Issues

- Search existing issues before opening a new one.
- Use the provided templates for bug reports, feature requests, false positives and dead lists.

## Pull Requests

- Fork the repo and create your branch from `master`.
- Keep PRs focused — one change per PR.
- Ensure your changes don't break existing functionality.
- Update documentation if needed.

## Code Style

- Follow the `.editorconfig` settings (LF line endings, UTF-8, trailing newline).
- Shell scripts should be POSIX-compatible where possible, or explicitly target bash.

## Blocklist entries

- Edit `lists.toml`, keeping entries sorted by `url`, then run `python3 tools/build.py`. Do not edit `Blocklist.txt` or `light.txt` by hand.
- A list the weekly health check warns about (archived upstream, no update in a year) can stay if someone has looked at it: add `reviewed = "YYYY-MM-DD"` and a `review_note` saying why. The warning returns after a year. Unreachable or empty lists always fail.
- Keep `allowlist.txt` and `regex-deny.txt` sorted, one entry per line.
- Check your change with `python3 tools/lint.py` and `python3 -m unittest discover -s tests`.
