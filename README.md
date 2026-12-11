<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)"  srcset="design/github/readme-banner-dark-1400x400.png">
    <source media="(prefers-color-scheme: light)" srcset="design/github/readme-banner-light-1400x400.png">
    <img alt="menutile" src="design/github/readme-banner-dark-1400x400.png" width="680">
  </picture>
</p>

# menutile

One menu bar app per status script, each with a real identity.

You have a script that prints a menu bar item in a subset of the SwiftBar or
xbar dialect: a title line, `---`, some rows. menutile runs that script on a
cadence and renders it as a native macOS menu bar item from inside a real,
ad hoc signed `.app` bundle of its own, with its own LaunchAgent. The script
does not change, except that every click command it prints must be listed
when you install the tile (see Dialect).

| A tile in the menu bar | Its menu |
| --- | --- |
| ![A Disk Free tile in the menu bar](docs/screenshots/01-tile-in-menu-bar.png) | ![The tile's menu open](docs/screenshots/02-tile-menu-open.png) |

The screenshots show the "Disk Free" example used in this README, marked SAMPLE VIEW.

## Why not a plugin host

Plugin hosts run every script inside one process, so every item they draw is
attributed to the host. Three things follow:

- Menu bar management tools show one entry named after the host, not your
  items, so you cannot arrange or hide them individually.
- Notification identity belongs to the host. Every banner your script asks
  for is filed under the host's name and permission, and one denied prompt
  silences all of them.
- Force-quit kills every item at once.

macOS attributes a process name and a notification identity only to a real,
LaunchServices-registered `.app` bundle. This is the part that is easy to
get wrong, because the failure is silent: an unbundled interpreter can call
the notification APIs successfully, and the system will file every
notification into Notification Center without presenting a banner, without
a sound, and without creating any entry in System Settings that you could
flip. The call returns cleanly and nothing appears. Tricks short of a bundle
(an `Info.plist` beside the interpreter, the framework Python's own
`Python.app` identity) produce exactly that outcome. The objective test is
`UNUserNotificationCenter` `authorizationStatus`, not "the call returned".

menutile therefore builds, per script, a minimal bundle in `~/Applications`:
a copy of a uv-managed static CPython as the executable, an `Info.plist`
with your bundle identifier, an optional icon, and an ad-hoc signature.
Nothing else lives in the bundle, because `codesign` rejects data files
outside `Resources`; the standard library and site-packages are wired in
through `PYTHONHOME` and `PYTHONPATH` in the LaunchAgent, and the renderer
scrubs both variables from every child process so your script and anything
it starts run on a clean interpreter.

The permission a user grants keys on the bundle identifier, so it survives
rebuilds. Changing the identifier resets it.

## Install a tile

Requires macOS, [uv](https://docs.astral.sh/uv/) (`brew install uv`) and a
uv-managed Python 3.14 (`uv python install 3.14`); the installer stops if uv
finds no uv-managed Python 3.14.

```bash
git clone https://github.com/ShashankKarpal/menutile.git
cd menutile
scripts/install.sh --name "Disk Free" --script /path/to/diskfree.sh --interval 60
```

That installs a shared package venv at `~/.menutile-venv` on that Python
3.14 (rumps 0.4.0 or newer and its pyobjc dependencies), builds
`~/Applications/Disk Free.app`, renders
`~/Library/LaunchAgents/com.menutile.diskfree.plist`, boots it, and fails
loudly if the item did not come up. Re-run the same command any time to
repair; add `--rebuild` to build a fresh venv (the old one is kept beside
it as `~/.menutile-venv.old.<timestamp>`).

Options: `--interval SECONDS` (default 60), `--arg VALUE` (repeatable; each becomes one token for your script,
emitted as `--arg=VALUE` so a value that starts with dashes survives),
`--bundle-id` and `--label` to override the defaults, `--icns FILE` for a
Finder icon, `--allow-action "/abs/program arg ..."` (repeatable) to make
one exact click command available to `bash=` rows (see the dialect below).
`scripts/uninstall.sh --name "Disk Free"` (plus `--label` if you set one)
removes the tile's agent, bundle and log; the shared venv stays for other
tiles.

Before its first install the script checks that no app or process already
carries the name you chose; a second app with the same name or bundle
identifier fights over the bar and the notification permission.

## Dialect

What the renderer understands, parsed tolerantly (unknown parameters are
ignored, never fatal; a tail that does not parse as `key=value` pairs stays
part of the text):

- Title line: text, `color=#rrggbb`, `templateImage=<base64 PNG>`; the
  image-only form `| templateImage=...`.
- Stacked two-line tile (menutile only): `line2="label" line1color=#hex line2color=#hex`.
  Drawn as an image (non-template so each line keeps its colour), redrawn
  every poll.

  ![A stacked two-line tile](docs/screenshots/03-stacked-tile.png)
- One-shot notifications (menutile only): extra lines in the title block carrying
  `notify=true ntitle="..." nmsg="..."`. Your script owns the dedupe (emit
  the line once per condition); the renderer presents it under this app's
  identity, with an `osascript` fallback if the native call fails.
- `---` separates the title block from menu blocks and menu blocks from
  each other (rendered as separators).
- Rows: text, `color`, `size`, `refresh=true` (re-runs the script),
  `refresh=true force=true` (re-runs it once with `MENUTILE_FORCE=1` in its
  environment, so a script that caches can skip its cache for a manual
  click). A forced click during a plain run is queued and runs right after
  that run's result is drawn; a forced click during a forced run is already
  covered by it (a double click costs one run); a timer tick or a plain
  click during any run is skipped. A refresh that lands while a finished
  result waits to be drawn (up to a second) runs right after it is drawn,
  forced if any of those was forced.
  `bash=/path param1=.. paramN=.. terminal=true|false`. Leading `--` marks
  submenu depth, rendered as indentation. A row with both `refresh=true`
  and `bash=` only refreshes; its command does not run.
- A `bash=` row is clickable only when it matches one `--allow-action`
  entry exactly: the entry's program path, or the file that path resolves
  to, with exactly the entry's arguments as `param1` to
  `paramN` (a gap in the numbers refuses the row). The program runs under
  the path you listed. It is checked when the menu is drawn and again on
  the click. No entry means no clickable `bash=` row. A shell, an
  interpreter or a launcher that runs another command (`env`, `sh`, `bash`,
  `zsh`, `osascript`, `python3`, `perl`, `ruby`, `node`, `xargs`, `sudo`,
  `vim`, `ssh` and their relatives; best effort, the exact arguments are the
  real gate) is refused even when listed; put the command in a small script
  file and list that. `install.sh` stops on such an entry, on a program
  that is not an executable file, and on an argument no row can carry
  (` | ` or a control character).
  Any other row is not clickable, and the log names it once. The reason: a
  `bash=` action runs whatever the script printed, and scripts often render
  text that came from somewhere else.
- Only `\n` ends a line. A line holding any other line break (`\r`
  inside the line, `\v`, U+2028 and the like), another control character
  (tab and the ESC of ANSI colour codes excepted) or a bidi control is shown
  as plain text with no parameters. A `\r` right before the `\n` is
  dropped, so CRLF output parses like `\n` output.
  If your script prints text it did not write (a message, a title, a file
  name), still strip `|` and line breaks from it: a `|` in that text starts
  a parameter tail, so it could add a row that runs one of your listed
  commands.

Not supported, and ignored: `href`, `font`, `image`, `sfimage`, `checked`,
`alternate`, `dropdown`, `ansi`, `emojize`, `length` and `tooltip`. A row
that uses xbar's `shell=` instead of `bash=` shows as plain text, is not
clickable and is not logged; write `bash=`. The title is always trimmed,
whatever `trim` says. Only the first title line is shown;
SwiftBar-style cycling through several title lines does not happen.
Submenus are flattened into indented rows. The refresh interval comes from
`--interval`, not from the script's file name or SwiftBar metadata.

Known limits: `terminal=true|false` is not part of an `--allow-action`
entry, so a row can open a listed command in Terminal instead of in the
background; two rows with the same text collapse into one.

Output is read as UTF-8. A byte that is not valid UTF-8 shows as a
replacement mark (U+FFFD) instead of failing the render, so the missing
locale under a LaunchAgent no longer matters.

## Upgrading

Since 2026-11-17 `bash=` rows run only commands you list. A tile installed
before then, once your clone has this code and the tile has restarted,
still starts, but no `bash=` row in it is clickable, and its
log says `--allow-root is no longer supported` if it was installed with
that flag (`install.sh` itself now refuses `--allow-root`). Re-run your
install command with one `--allow-action` per click command your script
prints, for example:

```bash
scripts/install.sh --name "Disk Free" --script /path/to/diskfree.sh --interval 60 \
  --allow-action "/usr/bin/open -a 'Disk Utility'"
```

That entry makes this row clickable, and no other:
`Open Disk Utility | bash=/usr/bin/open param1=-a param2="Disk Utility"`.
A row whose command is not on the list still shows, greyed out:

![Open Disk Utility clickable, an unlisted row greyed out](docs/screenshots/05-unlisted-row-greyed.png)

Quote a path or an argument with spaces inside the entry, as in a shell.

Rows that build a command on the fly, for example
`bash=/usr/bin/open param1=https://example.com/pull/123` with a URL that
changes with each run, can no longer be clickable: every argument must be
listed in advance. Show such a link as plain text, or have a fixed script
of your own (listed with `--allow-action`) work out the URL when clicked.

## Operating it

- Logs: `~/Library/Logs/menutile/<label>.log`, one timestamped line per
  event (start, script failures, notifications, actions, refused actions).
  A quiet log is a healthy one.
- The script runs in a worker thread with a 120 s timeout; a slow script
  never blocks the bar. A failing script renders `<Name> ?` with the error
  and a Retry now row that runs the script once forced (`MENUTILE_FORCE=1`,
  like `refresh=true force=true`) instead of disappearing.

  ![A failing script with its error and Retry now](docs/screenshots/04-error-retry.png)

- Script-only changes need no restart: the renderer re-runs the script every
  poll. A rebuilt bundle needs `launchctl bootout` then `bootstrap` of its
  agent, which `install.sh` does; `launchctl kickstart -k` refuses a
  replaced program because launchd pins the code identity it bootstrapped.
- If an item vanishes, run `launchctl list | grep menutile` and read the
  status column. `78` (`EX_CONFIG`) almost always means `PYTHONHOME` points
  at an interpreter uv has removed or moved; the agent died before Python
  ran a line, so the log says nothing. Re-run `install.sh`.

## Tests

```bash
~/.menutile-venv/bin/python3 -m unittest discover -s tests -v
```

`tests/test_parse.py` covers the dialect parser; `tests/test_actions.py`
covers the click-action allow list and the line splitting (nothing runs:
the process launcher is replaced by a recorder); `tests/test_refresh.py`
covers forced and queued refreshes without starting the menu bar. The venv
exists after your first install. CI runs only gitleaks
(on every push, every pull request and weekly); the tests need macOS with
rumps, so they run locally.

![The test suite passing](docs/screenshots/06-tests-pass.png)

## Design principle

Identity requires a bundle; logic stays in the script. The renderer draws
what the script printed and never reimplements a script's behaviour.

## Status

No numbered releases yet: the `main` branch is the current version. The last
change in behaviour was on 2026-11-17: click actions run only from an exact
`--allow-action` list, and script output splits on newline only (see
Upgrading). No new features scheduled; small fixes only. Each tile's own
bundle reports version 1.0 in Finder; that is the tile's version, not
menutile's.

## License

MIT for the source code; see [LICENSE](LICENSE). The name, logos, icons and other brand assets are not covered; see [TRADEMARKS.md](TRADEMARKS.md). Copyright 2026 Shashank Karpal.

## Author

Built by Shashank Karpal.

> Designed and built with Claude (Anthropic).
