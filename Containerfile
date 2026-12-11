# Kwesto as a container. Build in the project folder:
#   podman build -t localhost/kwesto:latest .
# Base: the official Python image, slim variant. No further packages needed.
FROM docker.io/library/python:3.14-slim
# Links the image on ghcr.io to the repository and names the license
LABEL org.opencontainers.image.source="https://github.com/malikwachter/kwesto" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"

WORKDIR /app
COPY app/ /app/

# Runs as a normal user (UID 1000 = your user on the server, thanks to UserNS=keep-id).
RUN useradd --uid 1000 --create-home kw && mkdir /data && chown kw /data
USER 1000

ENV KW_DATA=/data KW_PORT=8080 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
CMD ["python3", "server.py"]
