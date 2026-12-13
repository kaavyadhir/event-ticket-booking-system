# Deploying to a single Linux box

One EC2 instance, nginx in front, the API on localhost. Tested shape:
Ubuntu 24.04, t3.micro.

## 1. Packages

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip nginx git
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

## 2. Code and virtual environment

```bash
cd ~
git clone https://github.com/<you>/event-ticket-booking-system.git
cd event-ticket-booking-system/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`requirements.txt`, not `requirements-dev.txt` - pytest and httpx are not
needed on the server.

## 3. Secret and database location

```bash
sudo mkdir -p /etc/showpass /var/lib/showpass
printf 'JWT_SECRET=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  | sudo tee /etc/showpass/api.env > /dev/null
sudo chmod 600 /etc/showpass/api.env
sudo chown ubuntu:ubuntu /var/lib/showpass
```

The database lives outside the checkout so a redeploy cannot delete it.

With `ENVIRONMENT=production` the API refuses to start on the published
development secret, or on one shorter than 32 characters. If it exits
immediately, read the message - that guard is usually what fired.

## 4. Seed once

```bash
cd ~/event-ticket-booking-system/backend
ENVIRONMENT=production DATABASE_PATH=/var/lib/showpass/app.db \
  $(grep -h JWT_SECRET /etc/showpass/api.env | xargs) \
  .venv/bin/python -m scripts.seed
```

## 5. Run the API

```bash
sudo cp deploy/showpass-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now showpass-api
curl -s localhost:8000/api/health     # {"status":"ok"}
```

## 6. Build and serve the frontend

```bash
cd ~/event-ticket-booking-system/frontend
npm ci
npm run build
sudo mkdir -p /var/www/showpass
sudo cp -r dist/* /var/www/showpass/

sudo cp ../deploy/nginx.conf /etc/nginx/sites-available/showpass
sudo ln -sf /etc/nginx/sites-available/showpass /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

Leave `VITE_API_BASE_URL` unset. nginx proxies `/api` on the same origin,
so the relative path the app already uses is correct, and there are no
CORS preflights at all.

## 7. Security group

Inbound 80 and 443 from anywhere, 22 from your own address. Nothing else -
the API listens on localhost only, so port 8000 never needs to be open.
Port 80 has to stay open even after HTTPS is on: certbot proves control of
the domain over it at every renewal, and nginx redirects it to 443.

## 8. HTTPS

`nginx.conf` here ships with `server_name _;` so it serves on any hostname,
which is what you want before a domain exists. Set it to the real name
first, or certbot has no server block to attach the certificate to:

```bash
sudo sed -i 's/server_name _;/server_name YOUR.DOMAIN;/' /etc/nginx/sites-available/showpass
sudo nginx -t && sudo systemctl reload nginx

sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d YOUR.DOMAIN
```

certbot rewrites this file in place - adds the 443 block, the certificate
paths and the redirect - so edit the live file rather than recopying this
one over it afterwards. `sudo certbot renew --dry-run` proves renewal works
while you are still watching; the certificate lasts 90 days and the timer
renews at 60.

An Elastic IP is worth attaching before any of this. Without one the public
address changes when the instance stops, which breaks both the DNS record
and every link that points at it.

## Checks when something is wrong

| Symptom | Look at |
| --- | --- |
| API will not start | `sudo journalctl -u showpass-api -n 50` - usually the secret guard |
| 502 from nginx | the service is down, or not listening on 127.0.0.1:8000 |
| Page loads, every request fails | `/api` proxy block missing or misspelled |
| Refreshing /events gives 404 | the `try_files ... /index.html` line is missing |
| Login fails for seeded users | the seed ran against a different `DATABASE_PATH` |

## A note on HTTPS

Over plain HTTP the access token travels in clear text, which is why step 8
is not optional for anything public. The deployment this repository
describes runs with a Let's Encrypt certificate.
