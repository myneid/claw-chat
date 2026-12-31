# Claw Chat

A native Python curses client for OpenClaw. Switch between named conversations, keep a draft in each chat, and read replies in left- and right-aligned bubbles. Kitty supports the optional graphics preview.

## Try it offline

From the repository directory in a terminal with Python 3 and curses:

```sh
./claw-chat --demo
```

## Use your own sessions

Run `./claw-chat` with the OpenClaw CLI on your PATH and your gateway already configured. Live mode loads recent session history and sends messages to the selected conversation. While waiting for a local send, Claw Chat checks chat history every three seconds for published assistant commentary. Each turn groups public updates in one Progress box above the reply. Click its header or use Ctrl+R, arrows, then Space to expand or collapse it. Command results and errors scroll with the conversation. If no commentary is available you see “Thinking…”. Private reasoning is not shown. No gateway credentials or conversations are bundled.

**Controls:** Enter sends, Ctrl+N inserts a newline, Ctrl+T creates a chat, Tab switches chats, the mouse wheel scrolls three lines over messages, Page Up/Down scrolls half a screen, and Ctrl+X quits. The footer also accepts mouse clicks. The chat header shows the current session model. Type `/model` and press Enter to open the model list, then click a row to change only that chat. Arrow keys, Page Up/Down, and Enter also work; Esc cancels. Demo mode offers two offline sample models.

## Copy and edit

- Click a bubble, then click **Copy** above the draft. Or press Ctrl+R, move with ↑/↓ and press Ctrl+C, Enter or y. Esc cancels. This copies the whole message with original Markdown, not the screen borders or line wrapping.
- Click **Paste** or press Ctrl+V to insert the host clipboard at the cursor. Use your terminal’s Paste command for the device clipboard over SSH. Bracketed paste inserts multiple lines without sending them.
- Ctrl+A / Ctrl+E jump to the start / end of the entire draft. Ctrl+U clears it; Ctrl+K cuts it. Sent messages are read-only.
- Uses macOS pbcopy/pbpaste, Wayland wl-clipboard or X11 xclip. When remote, in tmux, or without a host clipboard, copy also requests terminal clipboard access (OSC 52, subject to terminal settings). Without a working host copy command, Ctrl+V uses the in-app copy.

## Connect to a remote gateway

Claw Chat uses the OpenClaw CLI configuration. To select a remote gateway for this launch only, save a separate configuration file outside the repository, for example at `~/.openclaw/claw-chat-remote.json`:

```json
{"gateway":{"mode":"remote","remote":{"url":"wss://your-gateway.example.com"}}}
```

Configure the authentication required by your gateway, then run:

```sh
OPENCLAW_CONFIG_PATH="$HOME/.openclaw/claw-chat-remote.json" ./claw-chat
```

Use the gateway WebSocket address, not the browser chat page. Do not commit private configuration or credentials.

Run `clawchat --blink-bell` with Blink Bell's configured `ring` on PATH to replace local alerts with a generic “Claw Chat: New reply” push for each detected reply across visible sessions, even while tmux is attached. No chat names or reply text are passed to ring. A failed command falls back to the terminal bell. Use only one instance with this option to avoid duplicate alerts. Demo mode never sends pushes; `--quiet` disables all alerts.

In Wink, ClawChat sends the conversation title and up to 120 characters of each reply via OSC 7501. Previews may appear on the lock screen and travel to other attached tmux clients. Use --private-alerts for plain BEL without text, or --quiet for silence. Other terminals fall back to BEL.

In tmux, passthrough must be enabled. With allow-passthrough on, hidden windows fall back to BEL. To opt into previews while hidden, run "tmux set-option -p allow-passthrough all" inside the intended pane (tmux 3.4+). This allows terminal controls from hidden programs in that pane. In a supporting Wink release, clicking a preview can select the originating pane on the local default tmux server. Clients sharing the same session see the switch too.

### Blink question buttons

Run `clawchat --blink-questions` with a form-capable `ring` on PATH and an
encrypted bell paired to Blink. During live turns you start here, structured
OpenClaw multiple-choice questions are sent to that bell. Anyone paired to
it can see the question and answer it; labels may appear on the lock screen.
Long-press for a single question with up to four choices, or tap to open
Blink for a longer form or multiple selections. Tap to open Blink for a custom answer when Other is available.
The bridge checks the original pending question before resolving it.
If answered elsewhere, the Blink prompt may remain until timeout.

Ordinary prose, secret prompts, manual actions, execution approvals and
rich media prompts are not forwarded. Use OpenClaw itself for these or if delivery fails. Demo, --quiet and --private-alerts
disable forwarding. Normal reply notifications are unchanged.

The sidebar shows ◌ while a chat is thinking and ● for unread messages.
Live mode syncs unread status with OpenClaw. When the selected chat is idle
and its latest messages are displayed at the bottom, ClawChat marks it read
on the Gateway. A terminal left open can therefore mark replies read even
when you are looking at another window. Background chats are not acknowledged.

### tmux OSC 7501 interception

For a trusted pane with an OSC 7501 pipe reader (e.g. Tabby with Blink Bell forwarding),
set `tmux set-option -p @osc7501_bell on` in that pane. With an active pipe, normal
live alerts emit one raw OSC packet instead of terminal passthrough or a generic
push. This works while hidden or detached. Use the default invocation; the
reader takes precedence over --blink-bell for previews. Titles and up to 120
reply characters can appear on the lock screen. Use --private-alerts to
withhold previews or --quiet to disable notifications. Unset the option
before replacing the reader; tmux reports pipe presence, not reader identity.

### Answering live OpenClaw questions

ClawChat checks question.list every four seconds, including on startup. The
first pending supported form per listed chat appears below the messages.
Type /answer 2 for option two, /answer 1,3 for multiple selections, or
/answer 2 1,3 for two questions. This works while the agent is waiting.
When OpenClaw allows Other, type `/answer other I prefer red maple`.
For several questions use one group per question, for example
`/answer 2 "other:Red maple"`. Custom text replaces all selections for
that question. The Gateway record is checked again before submission. If you answer on
another device the card disappears on refresh.

For interactive OSC 7501 pushes, use one trusted pane. Add
`python3 /absolute/path/to/question_pipe.py |` **before** the existing
Tabby command in the pane's pipe-pane shell pipeline, keeping the existing
environment and Tabby arguments. Ensure openclaw and a form-capable ring
are on the pipe's PATH. The helper copies the stream to Tabby unchanged;
it also recognizes raw state=question packets, verifies the form with
question.get, and runs ring ask independently of normal reply previews.
After installing the reader, enable both pane options:

    tmux set-option -p @osc7501_bell on
    tmux set-option -p @osc7501_questions on

When both options are on and no pipe is attached, ClawChat runs
`ring ask` directly for new pending forms. With an active pipe the reader
handles delivery instead. The separate --blink-questions flag limits the
direct fallback to turns you start here. With both options on, eligible pending forms across listed chats
(including background chats) may reach all paired devices and lock screens.
Restarting the client can re-send still pending forms. Turn the questions
option off before removing the reader. --quiet and --private-alerts disable
form pushes, not local answers. Packets over 8192 bytes stay local. There
is no delivery acknowledgement; use /answer if the phone is unavailable.
