# WeChat iLink Bridge for Personal AI Agents

A small, dependency-light bridge that lets a personal AI agent send and receive
WeChat messages through Tencent's **iLink Bot API** (the WeChat ClawBot
plugin channel), so the agent can reach its owner on the messaging app they
actually use — in my case, while flying between cities as flight crew.

This is not a mockup. It has been running daily since early December 2026:
proactive alerts (market moves, flight gates, reminders) go out over WeChat,
and replies come back in and are handled by the agent.

## What it does

- **QR login only.** No WeChat password ever touches the agent or the chat.
  You scan a QR code with WeChat, the bot token is saved to `auth.json`
  with `0600` permissions, and it is never printed to stdout or logs.
- **Long-poll listener.** `bridge.py listen` long-polls `getUpdates`,
  writes each inbound message to `inbox/` as JSON, and keeps a cursor so
  restarts don't replay or drop messages.
- **Verified outbound sending.** `bridge.py send <to_user_id> <text>`
  posts to `/ilink/bot/sendmessage` and checks the response instead of
  assuming delivery.
- **Self-recovery.** A systemd unit (`wechat-listener.service.example`)
  plus a watchdog pattern restarts the listener after VM reboots wipe
  `/etc` — the unit is recreated from a persistent template and the
  listener comes back without manual intervention.
- **Agent skill included.** `SKILL.md` is the operating manual the agent
  follows: login flow, header requirements, token-handling rules, and
  the failure modes we hit in production (intermittent `prepare failed`
  on send, SSL errors when the egress proxy env is missing, shell
  expansion corrupting `$` amounts in message text).

## Quick start

```bash
python3 bridge.py login     # prints a QR code to scan with WeChat
python3 bridge.py status    # check login state (no secrets printed)
python3 bridge.py listen    # long-poll for inbound messages -> inbox/
python3 bridge.py send <to_user_id> "hello from your agent"
```

Requirements: Python 3.10+, no third-party packages for the core bridge.

## Security notes

- `auth.json` (bot token), `proxy.env`, `inbox/`, and logs are all in
  `.gitignore`. Never commit them.
- The bridge never asks for or stores a WeChat password; QR login only.
- Outbound messages should carry the minimum personal information needed
  for the task — the agent-side rules for that live in `SKILL.md`.

## Why I built it

My agent could already watch markets, flights, and schedules, but its
alerts landed in an app I don't open in the air. WeChat is where I
actually read messages. This bridge closed that last mile: the agent
now reaches me where I am, and I can reply in the same thread to steer
it. Next steps are richer message types and evaluating how well
different models handle the long-running, tool-using, bilingual
workflows this enables.

## License

MIT
