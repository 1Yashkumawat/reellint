FROM python:3.12-slim

RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash reellint

WORKDIR /app
COPY pyproject.toml LICENSE README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

USER reellint
WORKDIR /work

ENTRYPOINT ["reellint"]
CMD ["--help"]
