# Minimal pinned C++ runner image. Build locally: docker build -t skill-issue-runner:local runner/
# The runner CLI adds: --network none, --read-only, tmpfs scratch, --cap-drop ALL,
# no-new-privileges, pids/memory/cpu/file-size limits and a non-root user.
FROM gcc:13.3.0
COPY entry.sh /opt/runner/entry.sh
RUN chmod 0555 /opt/runner/entry.sh
USER 65534:65534
WORKDIR /tmp
