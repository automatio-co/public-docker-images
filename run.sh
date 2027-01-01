#!/bin/bash
# run.sh <app> <commit> <mode> [image=new ...]
app=$1; python3 render.py "$@" || exit 1
docker network create edge >/dev/null
docker compose -p edge -f run/traefik.yml up -d 2>&1 | tail -1
ip=$(docker inspect edge-traefik-1 --format '{{.NetworkSettings.Networks.edge.IPAddress}}'); [ -n "$ip" ] || exit 1
sed "s/^127.0.0.1/$ip/" run/hosts | sudo tee -a /etc/hosts
H=$(python3 -c "import json;print(json.load(open('run/meta.json'))['hosts'][0])")
cd run/code; docker compose config -q || exit 1; echo "pull $(date +%T)"; timeout 600 docker compose pull -q || echo "PULL FAILED"; echo "pulled $(date +%T)"; docker image ls --format '{{.Repository}}:{{.Tag}} {{.Size}}'
wait_up() { s=$SECONDS; while :; do c=$(curl -sk -A 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36' -m 20 -L -o /tmp/p.html -w '%{http_code} %{url_effective}' https://$H/); case $c in 2*|3*|401*) break;; esac; [ $((SECONDS-s)) -gt 600 ] && { echo "NOT UP after 600 s: $c"; docker compose ps; docker compose logs --tail 400 2>&1 | grep -iE "error|fatal|abort" | cut -c1-300 | tail -40; exit 1; }; sleep 3; done; echo "ANSWERS after $((SECONDS-s)) s: $c  title: $(grep -o '<title[^>]*>[^<]*' /tmp/p.html | head -1)"; }
up() { docker compose up -d 2>&1 | tail -2; wait_up; }
[ -n "$FIRST" ] && { docker compose up -d $FIRST 2>&1 | tail -1; sleep 15; }
echo "== first start"; up; sleep ${SETTLE:-20}; (cd ../..; timeout 300 python3 app.py $app make) ; a=$?
timeout 60 google-chrome --headless=new --no-sandbox --ignore-certificate-errors --window-size=1280,900 --virtual-time-budget=20000 --screenshot=/tmp/shot.png https://$H/ >/dev/null 2>&1
docker stats --no-stream --format '{{.Name}} {{.MemUsage}} pids {{.PIDs}}'
# UPDATE="service=image service=image; service=image": an installed server moves, step by step. Its compose, .env and volumes stay.
u=0; [ -n "$UPDATE" ] && { IFS=';' read -ra STEPS <<< "$UPDATE"; for st in "${STEPS[@]}"; do echo "== update: $st"; python3 ../../setimage.py docker-compose.yml $st || exit 1; docker compose pull -q || echo "PULL FAILED"; up; sleep ${SETTLE:-20}; docker compose ps --format '{{.Service}} {{.Image}} {{.Status}}'; (cd ../..; timeout 600 python3 app.py $app check); x=$?; echo "STEP $st check=$x"; [ $x = 0 ] || { u=$x; docker compose logs --tail 400 2>&1 | grep -iE "error|fatal|abort" | cut -c1-300 | tail -40; break; }; done; }
echo "== restart (containers removed, volumes kept)"; docker compose down 2>&1 | tail -1; up; sleep ${SETTLE:-20}; (cd ../..; timeout 600 python3 app.py $app check); b=$?
docker stats --no-stream --format '{{.Name}} {{.MemUsage}} pids {{.PIDs}}'; docker compose ps --format '{{.Service}} {{.Status}}'
[ -n "$CLOSE" ] && { echo "== $CLOSE in .env, as our Settings tab writes it"; sed -i "s/^${CLOSE%%=*}=.*/$CLOSE/" .env; grep -c "^$CLOSE" .env; up; sleep 15; (cd ../..; CLOSED=1 timeout 300 python3 app.py $app check); b=$?; }
echo "== log lines"; docker compose logs 2>&1 | grep -iE "error|fatal|deprecat|must be set|required|warn" | cut -c1-220 | sort | uniq -c | sort -rn | head -25
echo "RESULT $* ${UPDATE:+update=$u }make=$a check=$b"; [ $a$b$u = 000 ]
