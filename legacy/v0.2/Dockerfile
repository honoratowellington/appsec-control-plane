FROM python:3.13-slim
WORKDIR /opt/appsec
RUN groupadd -g 10001 appsec && useradd -u 10001 -g appsec -M appsec && mkdir /opt/appsec/data && chown appsec:appsec /opt/appsec/data
COPY app app
USER appsec
ENV APPSEC_HOST=0.0.0.0 APPSEC_CONTAINER_LOCAL=1 APPSEC_DB=/opt/appsec/data/appsec.db PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
CMD ["python", "-m", "app.server"]
