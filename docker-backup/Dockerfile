FROM debian:13-slim
RUN install -d -m 0700 -o 1000 -g 1000 /backups && command -v flock
COPY --chmod=0755 backup.sh /usr/local/bin/snapshot
USER 1000:1000
CMD ["snapshot", "schedule"]
