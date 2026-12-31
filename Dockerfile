FROM node:24-bookworm-slim AS ui
WORKDIR /ui
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package*.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm test && npm run build && npm run check

FROM maven:3.9-eclipse-temurin-25 AS plugin
WORKDIR /build
COPY plugin/ .
RUN --mount=type=cache,target=/root/.m2 mvn -B -ntp package

FROM eclipse-temurin:25-jre-noble
RUN apt-get -o Acquire::Retries=4 update && apt-get -o Acquire::Retries=4 install -y --no-install-recommends \
    python3 ca-certificates sox libsox-fmt-mp3 python3-mutagen python3-yaml && rm -rf /var/lib/apt/lists/* \
    && install -d -o 1000 -g 1000 -m 700 /state
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY fetch.py .
COPY panel/paper.py panel/
RUN python3 fetch.py

COPY bundle.py .
COPY panel/addons.py panel/addons.json panel/
COPY presets/ presets/
RUN python3 bundle.py

COPY --from=plugin /build/target/chank.jar /app/Chank.jar
COPY panel/ panel/
# Source checkouts can use a restrictive umask. The runtime has no root access.
RUN chmod -R a+rX panel presets
RUN --mount=type=bind,source=tests,target=/app/tests \
    --mount=type=bind,source=plugin/src/main/resources,target=/app/plugin/src/main/resources \
    PYTHONPATH=panel python3 -m unittest discover -s tests -v
COPY --from=ui /ui/out/ web/
USER 1000:1000
ENTRYPOINT ["python3","/app/panel/main.py"]
