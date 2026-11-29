# Runs the fdmguard MCP server over stdio. Used by MCP directories to start and inspect the server.
# Mount the meshes to check, e.g.: docker run -i --rm -v "$PWD:/work" fdmguard  (then pass /work/... paths)
FROM python:3.13-slim
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1
RUN useradd --create-home guard
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-compile .
USER guard
WORKDIR /work
# Fail the build if the package cannot load its geometry backends.
RUN fdmguard holes --pin 1.75 --fit slip --json > /dev/null
ENTRYPOINT ["fdmguard", "serve"]
