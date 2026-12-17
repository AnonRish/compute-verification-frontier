# cvf-gpt2 adapter image, following RFC-0014 B1-B6 as systems/fake does: B1 every FROM by digest (the python:3.12-slim
# digest the benchmark's systems/fake pins); B2 one `fetch` stage downloading every input in inputs.lock (the numpy
# wheel, by checksum); B3 `RUN --network=none` after it (pip installs the wheel offline); B5 /opt/iproofs/inputs.json;
# B6 the adapter commit and dirty flag as build arguments. The proof system (cvfgpt2/) is part of this directory: the
# image copies it from the build context (README.md, deviations). NOT BUILT: no image has been built or pushed (B7).
# Build with the systems/ directory of a benchmark checkout as context, after copying this folder there:
#   docker build --build-arg IPROOFS_CVF_UPSTREAM=<commit in system.yaml> \
#     --build-arg IPROOFS_ADAPTER_COMMIT=$(git rev-parse HEAD) \
#     --build-arg IPROOFS_ADAPTER_DIRTY=$(test -z "$(git status --porcelain)" && echo false || echo true) \
#     -f systems/cvf-gpt2/Dockerfile systems
FROM docker.io/library/python:3.12-slim@sha256:b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30 AS fetch
COPY cvf-gpt2/inputs.lock /fetch/inputs.lock
ADD --checksum=sha256:3cdec01fa790a186d430433fdd4d4ffb70eed6f0eeb4bf05c8dbe2dce0a9bcb8 https://files.pythonhosted.org/packages/3a/5f/62d28cf019460c7f1394105b4d49d9911a9c444cb77ab0bd95a204c5a6de/numpy-2.5.2-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl /fetch/numpy-2.5.2-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl

FROM docker.io/library/python:3.12-slim@sha256:b18b261e1b4974b4f321451ad5251ded85abb22c2b8b262da527dda1d031ab30
COPY --from=fetch /fetch/ /opt/iproofs/fetch/
COPY cvf-gpt2/entrypoint /opt/cvf-gpt2/entrypoint
COPY cvf-gpt2/cvfgpt2/ /opt/cvf-gpt2/cvfgpt2/
COPY cvf-gpt2/write_inputs.py /opt/iproofs/write_inputs.py
RUN --network=none pip install --no-index --no-deps --no-cache-dir /opt/iproofs/fetch/numpy-2.5.2-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl \
 && rm /opt/iproofs/fetch/numpy-2.5.2-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl \
 && useradd --uid 10001 --no-create-home adapter \
 && python3 /opt/iproofs/write_inputs.py /opt/iproofs/fetch/inputs.lock /opt/iproofs/inputs.json
ARG IPROOFS_CVF_UPSTREAM
ARG IPROOFS_ADAPTER_COMMIT=unknown
ARG IPROOFS_ADAPTER_DIRTY=true
ENV IPROOFS_CVF_UPSTREAM=${IPROOFS_CVF_UPSTREAM} \
    IPROOFS_ADAPTER_COMMIT=${IPROOFS_ADAPTER_COMMIT} IPROOFS_ADAPTER_DIRTY=${IPROOFS_ADAPTER_DIRTY}
USER 10001
ENTRYPOINT ["python3", "/opt/cvf-gpt2/entrypoint"]
