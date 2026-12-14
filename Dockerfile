FROM node:20-slim AS builder

WORKDIR /app
COPY package*.json tsconfig.json ./
RUN npm install
COPY src ./src
RUN npm run build

FROM python:3.11-slim

WORKDIR /app

# Install Node.js for the MCP server layer
RUN apt-get update && apt-get install -y --no-install-recommends \
    nodejs \
    npm \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy built Node files, configs, and Python core
COPY package*.json ./
RUN npm install --omit=dev
COPY --from=builder /app/dist ./dist
COPY pyproject.toml README.md .env.example ./
COPY config ./config
COPY core ./core
COPY records ./records
RUN pip install --no-cache-dir --no-deps -e .

ENV NODE_ENV=production
ENV PYTHONUNBUFFERED=1

CMD ["node", "dist/index.js"]
