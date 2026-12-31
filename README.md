# Tiny CCTV

A pixel-art macOS screensaver: an office where a worker sits down at a desk for
every coding agent running on this Mac, with a speech bubble showing what it is doing.
Lights are on while `caffeinate` is running and dim when it is not.

## Install

Needs macOS 14 or later, `python3`, `git` and the Xcode Command Line Tools.

    xcode-select -p || xcode-select --install     # install the tools if they are missing
    git clone https://github.com/hichrissy/tiny-cctv.git
    cd tiny-cctv
    ./install.sh

Then choose System Settings > Screen Saver > Other > Tiny CCTV. This last step is manual.

Or ask your coding agent: "Install the screensaver from https://github.com/hichrissy/tiny-cctv. Follow the README."

### For agents

- Run the four commands above. `install.sh` needs no `sudo` and asks no questions. `xcode-select --install` opens a dialog that the user must accept.
- The script writes only to the user's Library:
  - `~/Library/Screen Savers/Tiny CCTV.saver`
  - `~/Library/Application Support/TinyCCTV/`
  - `~/Library/LaunchAgents/local.tinycctv.helper.plist` (starts the helper at login; macOS shows a "python3" background item)
- Check the install: `curl -s http://127.0.0.1:47600/status.json` returns JSON with an `agents` list, and http://127.0.0.1:47600/ shows the office in a browser.
- Do not set the screensaver for the user. Tell them to choose it in System Settings.
- To update: `git pull && ./install.sh`. To remove: `./uninstall.sh`.

## Parts

- `web/` - the page (`index.html`, which draws all the people itself), the empty office (`office.webp`) and its furniture layers (`layers.js`)
- `tools/extract_layers.py` - regenerates `office.webp` + `layers.js` from the layered PSD (`pip install psd-tools`)
- `tools/inline.py` - packs the page into one file; `--demo` adds made-up agents
- `helper/tinycctv.py` - finds agent CLIs and caffeinate, serves status on 127.0.0.1:47600
- `saver/` - the `.saver` wrapper (a web view fed by the helper)

## Notes

- With more than one display, the office plays on the primary display only (the one with the menu bar). The other displays stay black. To change the primary display, go to System Settings > Displays.
- Tested on macOS 27 only, with one, two and three displays.
- The helper only sees agents that run as local command-line processes (claude, codex, gemini, aider, opencode, goose, amp, cursor-agent, copilot). It reads the process list and, for Claude Code, session names and transcripts in `~/.claude`. Nothing leaves the Mac: the helper listens on 127.0.0.1 only.
- Every person drawn is an agent: desks fill first, then walkers, then sofa and standing spots. An empty office means no agents. The pug is the only extra.
- Page preview without the helper: `python3 tools/inline.py design-preview.html --demo`, then open it with `?n=0`, `?n=5`, `?n=32`, `?off` or `?pug`.
- To regenerate the art from a layered PSD: `python3 tools/extract_layers.py art-src/office.psd` (`SKIP_BASE=1` skips the slow office.webp step). The PSD is not in this repo.
- The saver calls one private WebKit method so that the display keeps drawing when more than one is connected. This is why it is not in the Mac App Store.

## Licence

Code: MIT, see `LICENSE`. Pixel art (`web/office.webp`, the images in `web/layers.js`, `saver/thumbnail*.png`): CC BY 4.0, see `LICENSE-ART`.
