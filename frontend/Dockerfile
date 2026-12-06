# Stage 1: Build
FROM node:22-alpine AS build

WORKDIR /app

# Copy package descriptors and install dependencies
COPY package*.json ./
RUN npm ci

# Copy sources and build the production bundle
COPY . .
RUN npm run build

# Stage 2: Serve with official Nginx
FROM nginx:alpine

# Remove default html files
RUN rm -rf /usr/share/nginx/html/*

# Copy build artifacts to nginx web root
COPY --from=build /app/dist /usr/share/nginx/html

# Copy custom nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Expose HTTP port
EXPOSE 80

# Healthcheck definition
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD wget --quiet --tries=1 --spider http://localhost/health || exit 1

CMD ["nginx", "-g", "daemon off;"]
