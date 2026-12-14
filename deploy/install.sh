#!/usr/bin/env bash
# Deploy Namaa and Muzawed on one Ubuntu server (Oracle Cloud ARM or x86) with
# HTTPS, a demo account and automatic restarts. Safe to run again: it updates
# the code, keeps the data and secrets, and restarts the apps.
#
#   curl -fsSL https://raw.githubusercontent.com/RaghadAlqarrni/UNIT-PROJECT-2/ai-upgrade/deploy/install.sh -o install.sh
#   sudo DEMO_PASSWORD='your-demo-password' bash install.sh
#
# Optional variables:
#   DEMO_USER          demo account username (default: raghad)
#   GEMINI_API_KEY     turns on the AI analyst in Namaa with Google Gemini (kept for later runs)
#   GEMINI_MODEL       optional, default gemini-3.8-flash
#                      (also turns on AI triage of support reports in Muzawed)
#   ANTHROPIC_API_KEY  used by both apps only when no Gemini key is set
#   BASE_DOMAIN        your own domain; default is <server-ip>.sslip.io (no DNS needed)
#   BRANCH             git branch to deploy (default: ai-upgrade)

set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Run with sudo: sudo DEMO_PASSWORD='...' bash install.sh" >&2
  exit 1
fi
: "${DEMO_PASSWORD:?Set DEMO_PASSWORD, for example: sudo DEMO_PASSWORD='...' bash install.sh}"
DEMO_USER="${DEMO_USER:-raghad}"
BRANCH="${BRANCH:-ai-upgrade}"
APP_USER="webapps"
APP_ROOT="/srv/webapps"
ENV_DIR="/etc/webapps"

log() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- checks
log "Checking the server"
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || fail "This script supports Ubuntu only (found ${ID:-unknown})."
# An existing site on this server keeps working: if Nginx already owns ports
# 80/443 our two sites are added to it; otherwise Caddy serves them.
PROXY=caddy
for port in 80 443; do
  owner="$(ss -ltnpH "sport = :$port" 2>/dev/null | grep -o 'users:(("[^"]*' | head -1 | cut -d'"' -f2 || true)"
  case "$owner" in
    ""|caddy) ;;
    nginx) PROXY=nginx ;;
    *) fail "Port $port is used by '$owner'. This script can share it with Nginx or Caddy only." ;;
  esac
done
echo "Web server: $PROXY"

# Pick local ports for the two apps that nothing else on the server uses.
pick_port() {  # start service-name
  local p=$1
  if systemctl is-active -q "$2" 2>/dev/null && [ -f "/etc/systemd/system/$2.service" ]; then
    grep -o '127.0.0.1:[0-9]*' "/etc/systemd/system/$2.service" | cut -d: -f2 && return
  fi
  while ss -ltnH "sport = :$p" 2>/dev/null | grep -q .; do p=$((p + 1)); done
  echo "$p"
}
NAMAA_PORT="$(pick_port 8701 namaa)"
MUZAWED_PORT="$(pick_port 8711 muzawed)"

PUBLIC_IP="$(curl -fsS --max-time 10 https://api.ipify.org || curl -fsS --max-time 10 https://ifconfig.me || true)"
[ -n "$PUBLIC_IP" ] || fail "Could not detect the public IP address."
BASE_DOMAIN="${BASE_DOMAIN:-${PUBLIC_IP//./-}.sslip.io}"
NAMAA_HOST="namaa.${BASE_DOMAIN}"
MUZAWED_HOST="muzawed.${BASE_DOMAIN}"
echo "Public IP: $PUBLIC_IP"
echo "Namaa:     https://$NAMAA_HOST"
echo "Muzawed:   https://$MUZAWED_HOST"

# ---------------------------------------------------------------- packages
log "Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-dev git curl gnupg debian-keyring debian-archive-keyring \
  apt-transport-https build-essential libjpeg-dev zlib1g-dev libpq-dev iptables-persistent >/dev/null
if [ "$PROXY" = "nginx" ]; then
  apt-get install -y -qq certbot python3-certbot-nginx >/dev/null
fi

if [ "$PROXY" = "caddy" ] && ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq
  apt-get install -y -qq caddy >/dev/null
fi

PY_OK="$(python3 -c 'import sys; print(sys.version_info >= (3, 10))')"
[ "$PY_OK" = "True" ] || fail "Python 3.10 or newer is required (Ubuntu 22.04 or later)."

# ---------------------------------------------------------------- firewall
log "Opening ports 80 and 443 in the server firewall"
for port in 80 443; do
  iptables -C INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null \
    || iptables -I INPUT 1 -p tcp --dport "$port" -m state --state NEW -j ACCEPT
done
netfilter-persistent save >/dev/null 2>&1 || true

# ---------------------------------------------------------------- app user
id "$APP_USER" >/dev/null 2>&1 || useradd --system --create-home --home-dir "$APP_ROOT" --shell /usr/sbin/nologin "$APP_USER"
mkdir -p "$APP_ROOT" "$ENV_DIR"
# The app user must be able to enter this folder to read its own .env files.
chown root:"$APP_USER" "$ENV_DIR"
chmod 750 "$ENV_DIR"

new_secret() { python3 -c 'import secrets; print(secrets.token_urlsafe(50))'; }

# Values are read before the file is rewritten: "cat > file" empties the file first,
# so reading it inside the here-document would always find nothing.
# An AI key saved for either app is reused by both, so it is only ever typed once.
saved_value() {
  grep -h "^$1=." "$ENV_DIR"/namaa.env "$ENV_DIR"/muzawed.env 2>/dev/null | head -1 | cut -d= -f2- || true
}

write_env() {  # name host port
  local file="$ENV_DIR/$1.env" secret anthropic gemini gemini_model
  if [ -f "$file" ]; then
    secret="$(grep '^DJANGO_SECRET_KEY=' "$file" | cut -d= -f2-)"
  fi
  secret="${secret:-$(new_secret)}"
  anthropic="${ANTHROPIC_API_KEY:-$(saved_value ANTHROPIC_API_KEY)}"
  gemini="${GEMINI_API_KEY:-$(saved_value GEMINI_API_KEY)}"
  gemini_model="${GEMINI_MODEL:-$(saved_value GEMINI_MODEL)}"
  cat > "$file.new" <<EOF
DJANGO_SECRET_KEY=$secret
DJANGO_ALLOWED_HOSTS=$2
DJANGO_CSRF_TRUSTED_ORIGINS=https://$2
TRUSTED_PROXY_COUNT=1
SERVE_MEDIA=true
DJANGO_HSTS_SECONDS=31536000
ANTHROPIC_API_KEY=$anthropic
GEMINI_API_KEY=$gemini
GEMINI_MODEL=$gemini_model
EOF
  mv "$file.new" "$file"
  chown root:"$APP_USER" "$file"
  chmod 640 "$file"
}

# ---------------------------------------------------------------- apps
deploy_app() {  # name repo django_dir wsgi_module port host
  local name="$1" repo="$2" subdir="$3" module="$4" port="$5" host="$6"
  local dir="$APP_ROOT/$name" project
  log "Deploying $name"
  if [ -d "$dir/.git" ]; then
    sudo -u "$APP_USER" git -C "$dir" fetch -q origin "$BRANCH"
    sudo -u "$APP_USER" git -C "$dir" checkout -q "$BRANCH"
    sudo -u "$APP_USER" git -C "$dir" reset -q --hard "origin/$BRANCH"
  else
    sudo -u "$APP_USER" git clone -q --branch "$BRANCH" "https://github.com/RaghadAlqarrni/$repo.git" "$dir"
  fi
  project="$dir/$subdir"

  [ -d "$dir/venv" ] || sudo -u "$APP_USER" python3 -m venv "$dir/venv"
  sudo -u "$APP_USER" "$dir/venv/bin/pip" install -q --upgrade pip
  sudo -u "$APP_USER" "$dir/venv/bin/pip" install -q -r "$dir/requirements.txt"

  write_env "$name" "$host"
  manage() { sudo -u "$APP_USER" bash -c "set -a; . '$ENV_DIR/$name.env'; set +a; cd '$project' && '$dir/venv/bin/python' manage.py $*"; }
  manage migrate --noinput -v0
  manage createcachetable
  manage collectstatic --noinput -v0
  sudo -u "$APP_USER" env DEMO_PASSWORD="$DEMO_PASSWORD" bash -c "set -a; . '$ENV_DIR/$name.env'; set +a; cd '$project' && '$dir/venv/bin/python' manage.py seed_demo --public-demo" | tail -2
  # Muzawed: triage the open demo reports once an AI key is configured.
  if [ "$name" = "muzawed" ] && grep -qE '^(GEMINI|ANTHROPIC)_API_KEY=.+' "$ENV_DIR/$name.env"; then
    manage triage_reports --limit 20 || log "AI triage did not finish; the reports page still works without it."
  fi

  cat > "/etc/systemd/system/$name.service" <<EOF
[Unit]
Description=$name (Django)
After=network.target

[Service]
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$project
EnvironmentFile=$ENV_DIR/$name.env
ExecStart=$dir/venv/bin/gunicorn $module.wsgi --bind 127.0.0.1:$port --workers 2 --timeout 180 --access-logfile -
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable -q "$name"
  systemctl restart "$name"
}

deploy_app namaa UNIT-PROJECT-2 Project Project "$NAMAA_PORT" "$NAMAA_HOST"
deploy_app muzawed MuzawedProject Muzawed Muzawed "$MUZAWED_PORT" "$MUZAWED_HOST"

# ---------------------------------------------------------------- accounts
log "Creating the demo account '$DEMO_USER' and the admin accounts"
ADMIN_FILE="$ENV_DIR/admin-credentials.txt"
FIRST_ADMIN=false; [ -f "$ADMIN_FILE" ] || FIRST_ADMIN=true
ADMIN_PASSWORD="$(grep '^password=' "$ADMIN_FILE" 2>/dev/null | cut -d= -f2- || true)"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(14))')}"
printf 'username=%s_admin\npassword=%s\n' "$DEMO_USER" "$ADMIN_PASSWORD" > "$ADMIN_FILE"
chmod 600 "$ADMIN_FILE"

run_py() {  # name subdir python-code
  sudo -u "$APP_USER" env DEMO_USER="$DEMO_USER" DEMO_PASSWORD="$DEMO_PASSWORD" ADMIN_PASSWORD="$ADMIN_PASSWORD" \
    bash -c "set -a; . '$ENV_DIR/$1.env'; set +a; cd '$APP_ROOT/$1/$2' && '$APP_ROOT/$1/venv/bin/python' manage.py shell -c \"\$0\"" "$3"
}

run_py namaa Project "
import os
from decimal import Decimal
from django.contrib.auth.models import User
from accounts.models import InvestorProfile
from wallet.models import Payment
u, _ = User.objects.get_or_create(username=os.environ['DEMO_USER'], defaults={'first_name': 'رغد', 'email': 'raghad.demo@namaa.local'})
# Only change the password when it differs, so an update does not sign the demo user out.
if not u.check_password(os.environ['DEMO_PASSWORD']):
    u.set_password(os.environ['DEMO_PASSWORD'])
u.is_staff = False; u.is_superuser = False; u.save()
InvestorProfile.objects.get_or_create(user=u)
if not Payment.objects.filter(user=u).exists():
    Payment.objects.create(user=u, card_last4='0000', amount=Decimal('50000'), is_successful=True)
a, created = User.objects.get_or_create(username=os.environ['DEMO_USER'] + '_admin', defaults={'email': 'admin@namaa.local'})
# The admin password is set once, when the account is created; a password changed later in the admin is kept.
if created:
    a.set_password(os.environ['ADMIN_PASSWORD'])
a.is_staff = True; a.is_superuser = True; a.save()
"

run_py muzawed Muzawed "
import os
from django.contrib.auth.models import User
from accounts.models import ProfileBeneficiary
u, _ = User.objects.get_or_create(username=os.environ['DEMO_USER'], defaults={'first_name': 'رغد', 'email': 'raghad.demo@muzawed.local'})
# Only change the password when it differs, so an update does not sign the demo user out.
if not u.check_password(os.environ['DEMO_PASSWORD']):
    u.set_password(os.environ['DEMO_PASSWORD'])
u.is_staff = False; u.is_superuser = False; u.save()
ProfileBeneficiary.objects.get_or_create(user=u, defaults={'name': 'رغد', 'contact_info': '0500000000', 'city': 'riyadh'})
a, created = User.objects.get_or_create(username=os.environ['DEMO_USER'] + '_admin', defaults={'email': 'admin@muzawed.local'})
if created:
    a.set_password(os.environ['ADMIN_PASSWORD'])
a.is_staff = True; a.is_superuser = True; a.save()
"

# ---------------------------------------------------------------- https
if [ "$PROXY" = "caddy" ]; then
  log "Configuring HTTPS (Caddy). Other sites in the Caddyfile are kept"
  mkdir -p /etc/caddy/sites
  cat > /etc/caddy/sites/webapps.caddy <<EOF
# Managed by deploy/install.sh (Namaa and Muzawed)
$NAMAA_HOST {
    encode gzip
    header -Server
    reverse_proxy 127.0.0.1:$NAMAA_PORT
}

$MUZAWED_HOST {
    encode gzip
    header -Server
    reverse_proxy 127.0.0.1:$MUZAWED_PORT
}
EOF
  main=/etc/caddy/Caddyfile
  backup=""
  if ! grep -qs '^import sites/\*\.caddy' "$main"; then
    if [ -s "$main" ]; then
      backup="$main.bak-$(date +%Y%m%d-%H%M%S)"
      cp -p "$main" "$backup"
      echo "Backed up the existing Caddyfile to $backup"
    fi
    if [ ! -s "$main" ] || grep -qs '/usr/share/caddy' "$main" || grep -qs "$NAMAA_HOST" "$main"; then
      # Fresh package default, or a file this script wrote earlier: start clean
      # (the backup above keeps the old content).
      echo 'import sites/*.caddy' > "$main"
    else
      printf '\nimport sites/*.caddy\n' >> "$main"
    fi
  fi
  if ! caddy validate --config "$main" --adapter caddyfile >/dev/null 2>&1; then
    [ -n "$backup" ] && cp -p "$backup" "$main"
    fail "The new Caddy config did not validate; the previous Caddyfile was restored."
  fi
  systemctl enable -q caddy
  systemctl reload caddy 2>/dev/null || systemctl restart caddy
else
  log "Adding the two sites to the existing Nginx (other sites are not touched)"
  conf=/etc/nginx/sites-available/webapps-namaa-muzawed.conf
  if [ -f "$conf" ] && grep -q "ssl_certificate" "$conf"; then
    echo "Keeping the existing Nginx config (it already has certificates)."
  else
    : > "$conf"
    for pair in "$NAMAA_HOST:$NAMAA_PORT" "$MUZAWED_HOST:$MUZAWED_PORT"; do
      host="${pair%%:*}"; port="${pair##*:}"
      cat >> "$conf" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $host;
    client_max_body_size 12m;
    server_tokens off;
    location / {
        proxy_pass http://127.0.0.1:$port;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 180s;
    }
}

EOF
    done
  fi
  ln -sf "$conf" /etc/nginx/sites-enabled/webapps-namaa-muzawed.conf
  if ! nginx -t >/dev/null 2>&1; then
    rm -f /etc/nginx/sites-enabled/webapps-namaa-muzawed.conf
    fail "Nginx rejected the new config, so it was removed and the existing site was left unchanged."
  fi
  systemctl reload nginx
  certbot --nginx --non-interactive --agree-tos --register-unsafely-without-email --redirect \
    -d "$NAMAA_HOST" -d "$MUZAWED_HOST" >/dev/null 2>&1 \
    || echo "Certificate request failed for now (ports 80/443 may be closed in Oracle's Security List)."
fi

log "Waiting for the sites and their certificates"
ok=1
for host in "$NAMAA_HOST" "$MUZAWED_HOST"; do
  code=000
  for _ in $(seq 1 30); do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "https://$host/" || true)"
    [ "$code" = "200" ] && break
    sleep 4
  done
  echo "https://$host -> $code"
  [ "$code" = "200" ] || ok=0
done

echo
if [ "$ok" = "1" ]; then
  log "Done"
else
  printf '\n\033[1;33mThe apps are running, but HTTPS is not reachable from outside yet.\033[0m\n'
  echo "In Oracle Cloud: Networking > Virtual cloud networks > your VCN > Security Lists > Default"
  echo "add Ingress rules for TCP ports 80 and 443 from 0.0.0.0/0, then run: sudo systemctl restart caddy"
fi
cat <<EOF

Namaa:    https://$NAMAA_HOST
Muzawed:  https://$MUZAWED_HOST

Demo account (both sites):  $DEMO_USER / (the DEMO_PASSWORD you chose)
Other demo users use the same password:
  Namaa:   investor, qahwa_lab, green_roots, darsak, raseed, masar_physio, tamra_box
  Muzawed: farm_fresh, dairy_hill, nakheel_poultry, new_supplier, burger_truck
Admin account (both sites):  ${DEMO_USER}_admin / $( $FIRST_ADMIN && echo "$ADMIN_PASSWORD  (shown once; also saved in $ADMIN_FILE)" || echo "(password not shown; change it in the admin pages)" )
Admin pages: https://$NAMAA_HOST/admin/  and  https://$MUZAWED_HOST/administration/admin/

To update later, run this script again. Logs: journalctl -u namaa -u muzawed -f
EOF
