# strongSwan node for the VPN lab (gateway and peer use the same image, different env).
FROM alpine:3.20
RUN apk add --no-cache strongswan iproute2 iptables
COPY swanctl.conf.tpl /etc/swanctl/swanctl.conf.tpl
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
