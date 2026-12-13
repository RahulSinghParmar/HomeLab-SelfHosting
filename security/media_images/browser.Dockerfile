ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ENV NODE_ENV=production PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
WORKDIR /validation
COPY --chmod=0444 package.json package-lock.json ./
RUN npm ci --ignore-scripts --omit=dev --fund=false --audit=false && npm cache clean --force \
    && chmod a+rx /validation
COPY --chown=pwuser:pwuser browser-smoke.mjs ./
USER pwuser
ENTRYPOINT ["/bin/sh", "-ec", "exec node /validation/browser-smoke.mjs"]
