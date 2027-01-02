#!/bin/bash
# up.sh <app> <commit> : start one template behind a proxy and ask it as a stranger does
app=$1; python3 render.py $app $2 one || exit 1
mkdir -p /tmp/dynamic; docker network create edge >/dev/null
docker compose -p edge -f run/traefik.yml up -d 2>&1 | tail -1
ip=$(docker inspect edge-traefik-1 --format '{{.NetworkSettings.Networks.edge.IPAddress}}')
sed "s/^127.0.0.1/$ip/" run/hosts | sudo tee -a /etc/hosts >/dev/null
cd run/code; timeout 900 docker compose pull -q || echo "PULL FAILED"; docker compose up -d 2>&1 | tail -2
docker image ls --digests --format '{{.Repository}}:{{.Tag}} {{.Digest}}' | grep -v traefik
s=$SECONDS; while :; do c=$(curl -sk -A 'Mozilla/5.0 Chrome/143.0.0.0' -m 20 -L -o /tmp/p.html -w '%{http_code}' https://pod.example.com/); case $c in 2*|3*|401*|403*) break;; esac; [ $((SECONDS-s)) -gt ${WAIT:-900} ] && { echo "NOT UP: $c"; docker compose ps; docker compose logs --tail 40; break; }; sleep 3; done
echo "answers $c after $((SECONDS-s)) s"; sleep 20; cd ../..
google-chrome --headless=new --no-sandbox --ignore-certificate-errors --window-size=1280,900 --virtual-time-budget=25000 --screenshot=/tmp/shot.png https://pod.example.com/ >/dev/null 2>&1
timeout 300 python3 probe.py $app
[ $app = portainer ] || { echo SECOND; python3 probe.py $app front | tail -2; }
