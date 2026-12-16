# Connect Muse to WeChat with iLink

## What this skill is

- Connect Muse to personal WeChat only through the Tencent iLink Bot API and the WeChat ClawBot plugin.

- Use QR login only and never ask the user for a WeChat password in chat.

- Treat this as a custom bridge, not a native Muse connection, because Muse has no built-in WeChat connector and WeChat is not listed in the side chat connections.

- Name the exact package when the user asks for it, because no package with the name muse-wechat-ilink-skill exists in the Muse skill catalog or in web search, and the method below adapts the Tencent openclaw-weixin protocol and the NanoClaw add-wechat reference.

## Check the prerequisites

- Ask the user to open WeChat on their phone and check Me, Settings, Plugins for ClawBot.

- Tell the user to enable ClawBot there, because a WeChat ClawBot contact appears in their chat list after it is enabled.

- Tell the user that ClawBot is in phased rollout, so update WeChat to the newest build or try another account when it is not visible.

- Confirm the user has an active Muse account and a phone that can scan a QR code.

## Read the protocol before you build

- Read the Tencent protocol at https://github.com/tencent/openclaw-weixin/blob/HEAD/docs/protocol_zh_CN.md before you write any bridge code.

- Use https://ilinkai.weixin.qq.com as the API base URL.

- Use POST for ordinary API calls and GET for QR status polling.

- Send the headers from the protocol on authenticated calls, including AuthorizationType ilink_bot_token, Authorization Bearer with the bot token, X-WECHAT-UIN, iLink-App-Id bot, and base_info with channel_version and bot_agent.

- Read the NanoClaw add-wechat reference at https://nanoclaw.dev/skills/wechat/ for the long polling pattern and the QR login flow, and adapt it instead of copying its NanoClaw adapter verbatim, because that adapter is built for NanoClaw and not for Muse.

## Build the bridge

- Put the bridge under ~/workspace/wechat-bridge/ and keep its auth file at ./auth.json (next to bridge.py).

- Write a bridge script in Python that can request a QR code, poll its status, long poll for messages, send messages, and upload media.

- Request a QR code with POST https://ilinkai.weixin.qq.com/ilink/bot/get_bot_qrcode?bot_type=3 and a body that contains only local_token_list for a self binding.

- Show the qrcode_img_content from the response to the user as an image or a link and tell them the code is valid for about 5 minutes.

- Poll GET /ilink/bot/get_qrcode_status?qrcode= with a 35 second wait and keep polling while the status is wait.

- Handle need_verifycode by asking the user for the number shown on their phone and sending it on the next poll as verify_code.

- Save bot_token, ilink_bot_id, baseurl, and ilink_user_id only to ./auth.json (next to bridge.py) when the status is confirmed.

- Never write a bot token, password, or verification code into chat, memory, a skill file, or a log, and never commit auth.json.

## Run the listener and the worker

- Run a listener that calls POST /ilink/bot/getupdates with the saved get_updates_buf cursor and writes each new incoming message as a file under ~/workspace/wechat-bridge/inbox/.

- Run a worker that scans the inbox about every 15 seconds, claims each unhandled file by moving it to ~/workspace/wechat-bridge/running/, answers it with Muse tools, and sends the reply with POST /ilink/bot/sendmessage.

- Keep the listener and the worker running as a supervised background service, because a one-off command stops when the VM restarts and WeChat messages then get no reply.

- Check the service with a harmless status read before you tell the user it is live, and restart it when the process is dead.

- Tell the user that a short reply usually takes 1 to 2 minutes, because polling takes about 35 seconds and the worker scan and startup add the rest.

## Send text and images

- Send a text reply with POST /ilink/bot/sendmessage and the saved bot token.

- Upload an image first with POST /ilink/bot/getuploadurl and then send it, because the first version of a bridge often returns text only and tells the user to open Muse to see the image.

- Test image delivery with a small image generation request from WeChat and confirm the image arrives in the chat, not only in the Muse media library.

- Keep replies short in WeChat and put long results, links, and files in the Muse chat when WeChat truncates them.

## Test the connection

- Ask the user to send a greeting in the WeChat ClawBot conversation and confirm that Muse replies there.

- Ask the user to send one real task, such as a reminder or a search, and confirm the answer arrives back in WeChat.

- Ask the user to send an image request and confirm the image arrives in WeChat.

- Stop and report the exact step that failed when any of these tests fails, instead of claiming the connection works.

## Fix the common failures

- Tell the user to update WeChat and check Settings, General, Auxiliary Features or Plugins when ClawBot is missing.

- Check that the bridge process is running and that the inbox hook is active when WeChat messages get no reply.

- Generate a fresh QR code when the old one expires after about 5 minutes.

- Treat ret -14 on getUpdates as a one hour pause for that account and do not keep retrying inside that hour.

- Refresh the QR code when the status is expired or verify_code_blocked, and stop after 3 refreshes and ask the user to try again later.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.

## Websites

- Use the Tencent protocol for the exact API, headers, QR flow, and error codes at https://github.com/tencent/openclaw-weixin/blob/HEAD/docs/protocol_zh_CN.md.

- Use the WeChat Open Platform ClawBot docs at https://developers.weixin.qq.com/doc/aispeech/knowledge/openapi/Clawbotrelated.html for the official ClawBot description.

- Use the NanoClaw add-wechat reference for the long polling and QR pattern at https://nanoclaw.dev/skills/wechat/.

- Use the Muse to WeChat guide for the Muse specific bridge layout at https://upgpts.com/en/tutorials/muse/muse-wechat.
