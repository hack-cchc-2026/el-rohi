#!/bin/bash
# Solo consultas HTTPS. No crea trabajos ni llama a modelos.
set -euo pipefail
cd "$(dirname "$0")"
url=$(aws cloudformation describe-stacks --stack-name faena-corinto --query 'Stacks[0].Outputs[0].OutputValue' --output text)
[[ "$url" == https://*.execute-api.us-east-2.amazonaws.com ]] || exit 1
: "${TOKEN_FILE:?Indicar ruta privada del token de acceso}"
post() {
  printf 'header = "X-Vision: %s"\n' "$(cat "$TOKEN_FILE")" |
    curl -fsS -K - -H "X-Id: ${id:-}" -H "X-Frame: ${frame:-0}" -H "Content-Type: application/json" --data-binary "$2" "$url/v2/$1"
}
curl -fsS "$url/camara" | grep -q '/v2/session'
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$url/v2/session")" = 403
post session '{}' | jq -e '.ready'
curl -fsS "$url/camara?ready=1" | cmp - ../plataforma.html
curl -fsS "$url/sw.js" | cmp - sw.js
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$url/v2/list")" = 403
list=$(post list '{}')
echo "$list" | jq -e '(.materiales|length)==41'
for id in $(echo "$list"|jq -r '.jobs[].id'); do
  job=$(post job '{}')
  echo "$job" | jq -e '(.frames|length)>0 and all(.frames[].items[]; if .acuerdo then .piezas==(.figuras|length) else .piezas==null end)'
  post plan '{"fecha":"2027-03-22","semana":true}' |
    jq -e '.inicio=="2027-03-22" and .fin=="2027-03-28" and any(.filas[]; (.material|startswith("M-047")) and .esperado=="7488")'
  post frame '{}' | wc -c
done
