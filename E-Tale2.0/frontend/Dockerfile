FROM node:22-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Alamat API dibaca saat build.
ARG API_URL=http://api:8000
# Alamat utama; subdomain sekolah ada di depannya.
ARG NEXT_PUBLIC_BASE_DOMAIN=localhost
ENV NEXT_PUBLIC_BASE_DOMAIN=$NEXT_PUBLIC_BASE_DOMAIN
ENV API_URL=$API_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run build
CMD ["npm", "start"]
