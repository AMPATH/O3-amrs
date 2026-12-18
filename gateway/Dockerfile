# syntax=docker/dockerfile:1.3
FROM nginx:1.25-alpine

ENV FRAME_ANCESTORS ""
# Defaults keep nginx bootable when Odoo is not on the compose network (proxy returns 502 until set).
ENV ODOO_HOST=127.0.0.1
ENV ODOO_PORT=8069

COPY nginx.conf /etc/nginx/nginx.conf
COPY default.conf.template /etc/nginx/conf-templates/
COPY default-ssl.conf.template /etc/nginx/conf-templates/
COPY docker-entrypoint.sh /usr/local/bin/
COPY watch-certs.sh /usr/local/bin/

RUN chmod +x /usr/local/bin/docker-entrypoint.sh /usr/local/bin/watch-certs.sh

RUN apk add --no-cache tzdata
ENV TZ=Africa/Nairobi
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]
