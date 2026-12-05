FROM alpine:latest

RUN apk add --no-cache flock

WORKDIR /work_dir
COPY skript.sh .

RUN chmod +x skript.sh && mkdir -p /data

ENTRYPOINT ["./skript.sh"]
