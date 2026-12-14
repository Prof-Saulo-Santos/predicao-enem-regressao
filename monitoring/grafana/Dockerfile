# ==============================================================================
# Imagem Grafana OSS provisionada para AWS ECS Express Mode
# Carrega os 13 painéis de equidade/latência e aponta dinamicamente via PROMETHEUS_URL.
# ==============================================================================
FROM grafana/grafana:latest

ENV PROMETHEUS_URL="http://prometheus:9090" \
    GF_USERS_ALLOW_SIGN_UP="false" \
    GF_SECURITY_DISABLE_GRAVATAR="true"

COPY provisioning/dashboards /etc/grafana/provisioning/dashboards
COPY provisioning/datasources/datasource.aws.yml /etc/grafana/provisioning/datasources/datasource.yml

EXPOSE 3000
