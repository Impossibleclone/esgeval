FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json* ./

# CI=true makes npm install reproducible from the lockfile
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]