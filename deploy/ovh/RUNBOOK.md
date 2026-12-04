# Deploying the demo on the it-doc VPS

Same pattern as every application of the platform: one directory under `/srv`, a
production compose overlay, the shared Docker network `edge_itdoc`, a vhost kept in the
`sitesv2` repository, a certificate obtained by pausing the front nginx for a few seconds.

| | |
|---|---|
| Server | `deployer@135.125.75.39` (Debian, Docker, sudo) |
| Directory | `/srv/moodys` |
| Public host | `moodys.sitems.org` (A record, Gandi LiveDNS) |
| Container | `moodys-app-1`, alias `moodys_app` on `edge_itdoc`, port 8089 inside the network only |
| Volume | `moodys_demo-data` (ledger and checkpoints) |

## 1. DNS
From the `odoo` repository, which holds the Gandi token in its `.env`:
```bash
scripts/dns-gandi.sh set moodys 135.125.75.39
scripts/dns-gandi.sh show moodys
```

## 2. Code
The repository is on GitHub. The server pulls with the `deployer` SSH key, declared as a
read-only deploy key of the repository.
```bash
git clone git@github.com:ctitdoc/moodys-agentic-demo.git /srv/moodys
cd /srv/moodys && cp .env.example .env   # then set OPENAI_API_KEY
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```
Later deployments: `git pull --ff-only` (without sudo), then the same `up -d --build`.

## 3. Certificate
```bash
cd /srv/sitesv2 && sudo docker compose stop nginx
sudo certbot certonly --standalone -d moodys.sitems.org
cd /srv/sitesv2 && sudo docker compose start nginx
```
Renewal is handled by the existing `certbot.timer`.

## 4. Reverse proxy
Copy `deploy/ovh/moodys.conf` to `/srv/sitesv2/docker/nginx/vhosts.d/moodys.conf` (and
commit the same file in the it-doc `sitesv2` repository), then:
```bash
cd /srv/sitesv2 && sudo docker compose exec nginx nginx -t && sudo docker compose exec nginx nginx -s reload
```

## 5. Checks
```bash
curl -sI https://moodys.sitems.org/            # 200
curl -s  https://moodys.sitems.org/api/health  # {"ok":true,...}
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=50 app
```
