#!/bin/sh
# Runner entrypoint for hosts without an internal-only network (docs/DEPLOYMENT.md).
# 1. Block every new outgoing connection, IPv4 and IPv6. Inbound requests from the API
#    and their replies are allowed, so the service works but learner code can't
#    reach the internet, the platform's metadata service or other apps.
# 2. Drop to the "node" user with an empty capability set and no-new-privileges.
# Fails closed: if the firewall can't be set up, the runner does not start.
set -eu

for ipt in iptables ip6tables; do
  $ipt -P OUTPUT DROP
  $ipt -F OUTPUT
  $ipt -A OUTPUT -o lo -j ACCEPT
  $ipt -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
done

# Prove it: an outgoing connection must fail now.
if node -e "require('net').connect({host:'1.1.1.1',port:443,timeout:2000}).on('connect',()=>process.exit(0)).on('error',()=>process.exit(1)).on('timeout',()=>process.exit(1))"; then
  echo "hosted-entrypoint: outbound network still open; refusing to start" >&2
  exit 1
fi

mkdir -p "${WORK_DIR:-/tmp}"
exec setpriv --reuid=node --regid=node --init-groups --inh-caps=-all --bounding-set=-all --no-new-privs "$@"
