# cvf-gpt2 DRAFT adapter image, following RFC-0014 B1-B6 as systems/fake does: B1 every FROM by digest (the same
# python:3.12-slim digest the benchmark's own systems/fake pins); B2 one `fetch` stage downloading every input in
# inputs.lock (none: the entrypoint is standard-library Python); B3 `RUN --network=none` after it; B5
# /opt/iproofs/inputs.json; B6 the adapter commit and dirty flag as build arguments. NOT BUILT YET. Build with the
# systems/ directory of a benchmark checkout as context, after copying this folder there:
#   docker build --build-arg IPROOFS_CVF_UPSTREAM=<commit in system.yaml> \
#     --build-arg IPROOFS_ADAPTER_COMMIT=$(git rev-parse HEAD) \
#     --build-arg IPROOFS_ADAPTER_DIRTY=$(test -z "$(git status --porcelain)" && echo false || echo true) \
#     -f systems/cvf-gpt2/Dockerfile systems
FROM docker.io/library/python:3.12-slim@sha256:b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30 AS fetch
COPY cvf-gpt2/inputs.lock /fetch/inputs.lock

FROM docker.io/library/python:3.12-slim@sha256:b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30
COPY --from=fetch /fetch/inputs.lock /opt/iproofs/inputs.lock
COPY cvf-gpt2/entrypoint /opt/cvf-gpt2/entrypoint
COPY cvf-gpt2/write_inputs.py /opt/iproofs/write_inputs.py
RUN --network=none useradd --uid 10001 --no-create-home adapter \
 && python3 /opt/iproofs/write_inputs.py /opt/iproofs/inputs.lock /opt/iproofs/inputs.json
ARG IPROOFS_CVF_UPSTREAM
ARG IPROOFS_ADAPTER_COMMIT=unknown
ARG IPROOFS_ADAPTER_DIRTY=true
ENV IPROOFS_CVF_UPSTREAM=${IPROOFS_CVF_UPSTREAM} \
    IPROOFS_ADAPTER_COMMIT=${IPROOFS_ADAPTER_COMMIT} IPROOFS_ADAPTER_DIRTY=${IPROOFS_ADAPTER_DIRTY}
USER 10001
ENTRYPOINT ["python3", "/opt/cvf-gpt2/entrypoint"]
