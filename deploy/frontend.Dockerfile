# RecruitShield release frontend (Next.js). The browser only ever calls same-origin /api/*; Next.js proxies it server-side
# to RECRUITSHIELD_API_URL, which is fixed at BUILD time (rewrites are compiled into the build). Never a localhost URL in the browser.
#   docker build -f deploy/frontend.Dockerfile --build-arg RECRUITSHIELD_API_URL=http://backend:8000 -t recruitshield-frontend .
FROM node:22-slim AS build
ARG RECRUITSHIELD_API_URL=http://backend:8000
ENV RECRUITSHIELD_API_URL=$RECRUITSHIELD_API_URL NEXT_TELEMETRY_DISABLED=1
WORKDIR /repo
# sync-data.mjs compiles committed reports/demo cases into the build: copy only what it reads
COPY reports reports
COPY demo demo
COPY configs configs
COPY frontend-stitch/package.json frontend-stitch/package-lock.json frontend-stitch/
RUN cd frontend-stitch && npm ci
COPY frontend-stitch frontend-stitch
RUN cd frontend-stitch && npm run build

FROM node:22-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
COPY --from=build /repo/frontend-stitch /app
USER node
EXPOSE 3000
CMD ["npx", "--no-install", "next", "start", "-p", "3000", "-H", "0.0.0.0"]
