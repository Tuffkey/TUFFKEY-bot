# TUFFKEY Discord Bot (starter)

This is the first working build of TUFFKEY. It includes slash commands:
- `/help`
- `/balance`
- `/daily`
- `/work`
- `/pay`
- `/blackjack` with Hit, Stand, and Double Down buttons

## Run it
1. Install Python 3.10 or newer.
2. Install packages: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env`.
4. Put your Discord bot token in `.env` as `DISCORD_TOKEN=...`.
5. Run: `python bot/main.py`

Keep `.env` private. Never upload it to GitHub or send the token in chat.

## Discord Developer Portal
- Enable **Server Members Intent** only if/when you add member-event features.
- Invite scopes: `bot` and `applications.commands`.
- Permissions needed for this starter: View Channels, Send Messages, Embed Links, Read Message History.

## Important
SQLite data is stored in `tuffkey.db`. Use a host with persistent storage or switch to a managed database before production.
Free hosting rarely guarantees uninterrupted 24/7 Gateway connections. Oracle Cloud Always Free can run a persistent VM, but setup and availability vary.
