# Keycloak built once for PostgreSQL, so the container starts with --optimized
# (faster and lighter than building at every start). Multi-arch (x86-64 and ARM64).
FROM quay.io/keycloak/keycloak:26.8.2 AS build
ENV KC_DB=postgres KC_HEALTH_ENABLED=true
RUN /opt/keycloak/bin/kc.sh build

FROM quay.io/keycloak/keycloak:26.8.2
COPY --from=build /opt/keycloak/ /opt/keycloak/
COPY deploy/keycloak/acp-realm.json deploy/keycloak/configure-realm.sh \
     deploy/keycloak/add-saml-idp.sh /opt/keycloak/data/import/
