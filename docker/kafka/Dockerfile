FROM apache/kafka-native:4.4.0
USER root
# Patch Alpine packages flagged by Grype in the stock broker image.
RUN apk upgrade --no-cache
USER appuser
