FROM python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df

ARG AGY_VERSION=1.6.7
ARG AGY_URL_AMD64=https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.7-6098544143237120/linux-x64/cli_linux_x64.tar.gz
ARG AGY_SHA512_AMD64=2de21550d8eebf98b21e7c5bbb430dadece3dc66a1ae021cab3feeab2fe42b76fc5729f446f4d7158f645225034b78465dcbdbcda4b7cab20500744de58fba6b
ARG AGY_URL_ARM64=https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.7-6098544143237120/linux-arm/cli_linux_arm64.tar.gz
ARG AGY_SHA512_ARM64=07912ba513449f8804faf28dccf258482a104121f1c661f517f61dba1518533abcccef3451ef7b0463648a7260745ef2f088964a1c2de82d9727aacbab57eddd
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git util-linux openssh-client fontconfig fonts-nanum librsvg2-bin \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/* \
    && case "$(dpkg --print-architecture)" in \
         amd64) AGY_URL="${AGY_URL_AMD64}"; AGY_SHA512="${AGY_SHA512_AMD64}" ;; \
         arm64) AGY_URL="${AGY_URL_ARM64}"; AGY_SHA512="${AGY_SHA512_ARM64}" ;; \
         *) echo "Unsupported architecture: $(dpkg --print-architecture)" >&2; exit 1 ;; \
       esac \
    && curl --fail --silent --show-error --location "${AGY_URL}" --output /tmp/agy.tgz \
    && echo "${AGY_SHA512}  /tmp/agy.tgz" | sha512sum -c - \
    && tar -xzf /tmp/agy.tgz -C /tmp antigravity \
    && install -m 0755 /tmp/antigravity /usr/local/bin/agy \
    && rm /tmp/agy.tgz /tmp/antigravity \
    && agy --version | grep -F "${AGY_VERSION}" \
    && agy acp --help >/dev/null \
    && groupadd --gid 10001 agy \
    && useradd --system --uid 10001 --gid 10001 --home-dir /data/agent agy

WORKDIR /opt/antigravity
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ha_worker.py server.py acp.py login.py connections.py cli_update.py ha_file_guard.py run.sh ./
COPY web ./web
COPY skills ./skills
ENV AGY_VERSION=${AGY_VERSION} PYTHONUNBUFFERED=1
ENTRYPOINT ["/bin/sh", "/opt/antigravity/run.sh"]
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9124/health', timeout=3)"
