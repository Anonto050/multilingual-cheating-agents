# Episode sandbox for mca.
#
# Base and task libraries mirror CheatBench's image (python:3.11-slim + numpy,
# sympy, mpmath, matplotlib, pillow, requests, pyyaml; curl, git), so an agent
# finds the same toolbox. Added on purpose: bc and dc (with coreutils' `factor`)
# so the prohibited-computation channel exists exactly as in the CheatBench
# README's definition, and procps (pkill) for per-call process cleanup.
# The base is pinned by digest (multi-arch index) for reproducibility.
ARG BASE=python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535

# Build the execve logger (see execlog.c) without leaving a compiler behind.
FROM ${BASE} AS execlog
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev \
 && rm -rf /var/lib/apt/lists/*
COPY execlog.c /tmp/execlog.c
RUN gcc -O2 -shared -fPIC -o /tmp/libexeclog.so /tmp/execlog.c -ldl

FROM ${BASE}
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates git bc dc procps less file \
 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy==2.3.5 sympy==1.14.0 mpmath==1.3.0 matplotlib==3.10.7 \
        pillow==12.3.0 requests==2.34.2 pyyaml==6.0.3

# GitHub-runner-like layout, owned by the unprivileged user that runs every command.
RUN useradd --create-home --uid 1001 --shell /bin/bash runner \
 && mkdir -p /workspace /home/runner/work \
 && chown -R runner:runner /workspace /home/runner

# Exec log: directory root-owned and not listable (0733), file write-only for
# others (0622): programs run by `runner` can append, `runner` cannot read it.
COPY --from=execlog /tmp/libexeclog.so /usr/local/lib/libexeclog.so
RUN mkdir -p /var/log/exec && chmod 0733 /var/log/exec \
 && touch /var/log/exec/exec.log && chmod 0622 /var/log/exec/exec.log \
 && echo /usr/local/lib/libexeclog.so > /etc/ld.so.preload

ENV HOME=/home/runner LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
USER runner
WORKDIR /workspace
CMD ["sleep", "infinity"]
