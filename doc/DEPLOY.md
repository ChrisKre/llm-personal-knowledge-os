# Put the app on a server

You need this once. Afterwards the app is reachable from your phone.

> These steps have not been run on a real server yet. Correct them when that happens.

**What you need**
- A small Linux server with 4 GB of memory and [Docker](https://docs.docker.com/engine/install/). Turn on the provider's automatic backups, since your notes live there.
- A web address (domain) whose DNS A record points to the server.
- API keys for Claude and, for YouTube videos, Gemini.

**On the server**

```bash
git clone https://github.com/ChrisKre/llm-personal-knowledge-os.git
cd llm-personal-knowledge-os
cp .env.example .env && chmod 600 .env
nano .env                              # password, keys and APP_DOMAIN
mkdir -p data && sudo chown 1000:1000 data
docker compose up -d --build
```

Leave ports 80 and 443 open in the firewall. The HTTPS certificate is set up on its own.

**On your Android phone**
1. Open the address in Chrome and sign in.
2. Tap *Install* in the app, or *Add to home screen* in Chrome's menu.
3. In any app, tap *Share* and choose *Learn*. It can take a minute to show up the first time.

**Update:** `git pull && docker compose up -d --build`

**If something fails:** `docker compose logs app`
