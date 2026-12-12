# Claw Chat

A native Python curses client for OpenClaw. Switch between named conversations, keep a draft in each chat, and read replies in left- and right-aligned bubbles. Kitty supports the optional graphics preview.

## Try it offline

From the repository directory in a terminal with Python 3 and curses:

```sh
./claw-chat --demo
```

## Use your own sessions

Run `./claw-chat` with the OpenClaw CLI on your PATH and your gateway already configured. Live mode loads recent session history and sends messages to the selected conversation. Live replies appear when complete. No gateway credentials or conversations are bundled.

**Controls:** Enter sends, Ctrl+N inserts a newline, Ctrl+T creates a chat, Tab switches chats, Page Up/Down scrolls, and Ctrl+X quits. The footer also accepts mouse clicks. The chat header shows the current session model. Type `/model` and press Enter to open the model list, then click a row to change only that chat. Arrow keys, Page Up/Down, and Enter also work; Esc cancels. Demo mode offers two offline sample models.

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
