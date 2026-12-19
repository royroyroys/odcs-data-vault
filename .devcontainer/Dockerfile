FROM mcr.microsoft.com/devcontainers/python:3.11-bookworm

RUN apt-get update \
    && apt-get install --yes --no-install-recommends make postgresql-client \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv
