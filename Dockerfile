# The program with its web pages. It holds no data and no keys: those are in /data, which
# compose.yaml puts on the student's own disk.

FROM node:24-slim AS pages
WORKDIR /build/frontend
COPY frontend/.npmrc frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.14-slim
# The daily search starts at a time of day, so the clock has to be the student's.
ENV TZ=Europe/Warsaw \
    INTERNSHIP_AGENT_HOME=/data \
    PYTHONUNBUFFERED=1
WORKDIR /build
COPY constraints.txt pyproject.toml README.md ./
COPY src ./src
COPY --from=pages /build/src/internship_agent/dashboard/static src/internship_agent/dashboard/static
RUN pip install --no-cache-dir --constraint constraints.txt . \
    && rm -rf /build/* \
    && useradd --uid 1000 --no-create-home internos \
    && install --directory --owner internos --mode 700 /data
WORKDIR /data
USER internos
ENTRYPOINT ["internship-agent"]
# Without other words: the demo, with made-up data.
CMD ["dashboard", "--demo", "--container", "--no-browser"]
