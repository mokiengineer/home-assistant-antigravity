FROM python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df

ARG AGY_VERSION=1.6.4
ARG AGY_URL_AMD64=https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.4-4620199824064512/linux-x64/cli_linux_x64.tar.gz
ARG AGY_SHA512_AMD64=ec5844c3130cd78b9ccdb10ec9bf6f6ec960933b4cc3efe7c23c6a80b4635591d2a4b3cc9d8e25c5afe0b60adddca3452cbea67112bade42f09240ad5e1d3272
ARG AGY_URL_ARM64=https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.4-4620199824064512/linux-arm/cli_linux_arm64.tar.gz
ARG AGY_SHA512_ARM64=4ccca64dd7eb8aafcc0513350f4d7f3b46c71c2a71751eca329a0c492b4c59fe627d9e741786dcba0fb02c70143747392eb1380573ce0629690868afee409265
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
