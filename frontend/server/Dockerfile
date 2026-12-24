# Step 1: Base image
FROM node:20-alpine
 
# Step 2: Create app directory
WORKDIR /usr/src/app
 
# Step 3: Copy package files
COPY package*.json ./
 
# Step 4: Install dependencies
RUN npm ci --omit=dev
 
# Step 5: Copy source code
COPY . .
 
# Step 6: Re-install TypeScript locally to fix permissions and ensure binary availability
RUN npm install typescript --save-dev && chmod +x ./node_modules/.bin/tsc
 
# Step 7: Build TypeScript
# RUN npx tsc
RUN npx tsc -p tsconfig.build.json
 
# Step 8: Expose app port
EXPOSE 3000
 
# Step 9: Environment and start command
ENV NODE_ENV=production
CMD ["npm", "start"]
 
