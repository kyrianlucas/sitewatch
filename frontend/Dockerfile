FROM node:22-alpine

WORKDIR /code

# Same trick as the backend: install libraries first so Docker can reuse this step.
# "npm ci" installs the exact versions listed in package-lock.json.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN chown node:node /code

# Avoid running as the root (administrator) user
USER node

EXPOSE 5173
CMD ["npm", "run", "dev"]
