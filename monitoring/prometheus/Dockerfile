# ==============================================================================
# Imagem Prometheus para AWS ECS Fargate (leitura dinâmica via /sd/prometheus.yml)
# ==============================================================================
FROM prom/prometheus:latest

EXPOSE 9090

CMD [ \
  "--config.file=/sd/prometheus.yml", \
  "--storage.tsdb.path=/prometheus", \
  "--storage.tsdb.retention.time=15d", \
  "--web.enable-lifecycle" \
]
