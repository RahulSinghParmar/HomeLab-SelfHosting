ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ENV NODE_ENV=production PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
WORKDIR /validation
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --omit=dev --fund=false --audit=false && npm cache clean --force
COPY browser-smoke.mjs ./
USER pwuser
ENTRYPOINT ["node", "/validation/browser-smoke.mjs"]
