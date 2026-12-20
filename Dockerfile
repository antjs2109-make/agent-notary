# Agent Notary — one container that serves the agent site.
#
#   docker build -t agent-notary .
#   docker run --rm -p 8080:8080 agent-notary        # site on http://127.0.0.1:8080/
#
# The prototype has no third-party dependencies: the probe engine is Python 3
# standard library only and the site is static files. The image therefore needs
# nothing but a Python interpreter.
#
# The demo peer is a *second origin* and must run as its own process, because
# P5/P6 are about what crosses an origin boundary. Use docker-compose.yml (both
# origins, ports 8080 and 8081) or:
#
#   docker run --rm -p 8081:8080 agent-notary --root peer-demo
#
# The published peer network names http://127.0.0.1:8081 as its invocation URL,
# so a live CLI check expects the peer on host port 8081.

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    NOTARY_PORT=8080 \
    NOTARY_HOST=0.0.0.0

WORKDIR /app

# Source only. No pip install: there are no third-party packages.
COPY notary/ ./notary/
COPY site/ ./site/
COPY peer-demo/ ./peer-demo/
COPY tools/ ./tools/
COPY fixtures/ ./fixtures/
COPY tests/ ./tests/
COPY run_tests.sh README.md LICENSE ./

# Run as a non-root user; the site is read-only at runtime.
RUN useradd --create-home --uid 10001 notary \
    && chmod +x ./run_tests.sh \
    && chown -R notary:notary /app
USER notary

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python3 -c "import urllib.request,sys; \
r=urllib.request.urlopen('http://127.0.0.1:' + __import__('os').environ['NOTARY_PORT'] + '/agent-manifest.json', timeout=2); \
sys.exit(0 if r.status == 200 and 'Access-Control-Allow-Origin' in r.headers else 1)"

# `docker run agent-notary --root peer-demo` serves the second origin instead.
ENTRYPOINT ["python3", "tools/serve.py"]
CMD ["--root", "site", "--host", "0.0.0.0", "--port", "8080"]
