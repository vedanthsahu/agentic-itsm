# Agentic-ITSM - Server Application

This is the NestJS backend API for the Agentic-ITSM project, providing a robust server-side application for AI chat functionality with database support (MongoDB), real-time streaming, content moderation, and advanced AI features.

## 🏗️ Architecture

- **Framework**: NestJS 10.0.0
- **Language**: TypeScript
- **Database**: MongoDB
- **Testing**: Jest
- **API**: RESTful + WebSocket support

## 🚀 Development

### Prerequisites

- Node.js 16+
- npm 8+
- MongoDB 5.0+

### Quick Start

From the project root:

```bash
# Install dependencies (if not already done)
npm install

# Start the development server
npm run dev:server
```

Or from the server directory:

```bash
cd server
npm install
npm run start:dev
```

The API will be available at `http://localhost:3000/`.

### Available Scripts

```bash
npm run start              # Start production server
npm run start:dev          # Start development server with watch mode
npm run start:debug        # Start with debug mode
npm run start:prod         # Start production server
npm run build              # Build the application
npm run format             # Format code with Prettier
npm run lint               # Lint code with ESLint
npm test                   # Run unit tests
npm run test:watch         # Run tests in watch mode
npm run test:cov           # Run tests with coverage
npm run test:debug         # Run tests in debug mode
npm run test:e2e           # Run end-to-end tests
```

### Development Server

Run `npm run start:dev` for a dev server. The application will automatically reload if you change any of the source files.

### Build

Run `npm run build` to build the project. The build artifacts will be stored in the `dist/` directory.

### Running Tests

```bash
# Unit tests
npm test

# Test coverage
npm run test:cov

# E2E tests
npm run test:e2e

# Test in watch mode
npm run test:watch
```

## 📁 Project Structure

```
server/
├── src/
│   ├── app/                    # Application source code
│   │   ├── controllers/        # API controllers
│   │   ├── services/           # Business logic services
│   │   ├── modules/            # Feature modules
│   │   ├── guards/             # Authentication guards
│   │   ├── interceptors/       # Request/response interceptors
│   │   ├── pipes/              # Validation pipes
│   │   ├── access/             # Who may use which route, and which tenant (AD-14)
│   │   └── dto/                # Data transfer objects
│   ├── config/                 # Configuration files
│   ├── database/               # Database connections and models
│   └── utils/                  # Utility functions
├── test/                       # Test files
├── nest-cli.json              # NestJS CLI configuration
├── package.json               # Dependencies and scripts
├── tsconfig.json             # TypeScript configuration
└── README.md                 # This file
```

## 🔧 Configuration:

### Environment Variables

Create a `.env` file in the server directory:

```bash
# Server Configuration
PORT=3000
NODE_ENV=development

# PostgreSQL Configuration
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=agentic-itsm
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password

# MongoDB Configuration
MONGODB_URI=mongodb://localhost:27017/agentic-itsm
MONGODB_DB=agentic-itsm

# Login: create both with "npm run --silent create-secrets". See .env.example
JWT_SECRET=
LOGIN_PRIVATE_KEY=

# AI Service Configuration
OPENAI_API_KEY=your-openai-api-key
AI_MODEL=gpt-4
```

### Database Setup

The server uses a hybrid database approach:

1. **PostgreSQL**: For structured, relational data
2. **MongoDB**: For flexible, document-based storage

See the main [README.md](../README.md) for database setup instructions.

## 🎯 Features

### Core API Features

- **User Authentication**: Login with cookies and sessions that can be ended at any time
- **Prompt Processing**: Handle text, voice, and image inputs
- **AI Integration**: Connect to various AI services
- **Real-time Streaming**: WebSocket support for live responses
- **Content Moderation**: Built-in content filtering

### Advanced Features

- **Hybrid Database**: Seamless PostgreSQL + MongoDB integration
- **Audit Logging**: Comprehensive activity tracking
- **Rate Limiting**: API rate limiting and throttling
- **Caching**: Redis-based caching for performance
- **File Upload**: Support for image and audio file uploads
- **WebSocket**: Real-time communication with clients

## 🧪 Testing

### Unit Tests

```bash
npm test
```

### Integration Tests

```bash
npm run test:e2e
```

### Test Coverage

```bash
npm run test:cov
```

## 📦 Build and Deployment

### Development Build

```bash
npm run build
```

### Production Build

```bash
npm run build
npm run start:prod
```

The built application will be in the `dist/` directory.

### Docker Deployment

```dockerfile
FROM node:18-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production
COPY dist ./dist
EXPOSE 3000
CMD ["node", "dist/main"]
```

## 🔗 API Endpoints

### Authentication

- `POST /auth/login` - User login
- `POST /auth/register` - User registration, only with `ALLOW_SIGN_UP=true`
- `POST /auth/refresh` - Continue the session
- `POST /auth/logout` - End the session
- `GET /auth/me` - The logged-in person
- `GET /auth/profile`, `PATCH /auth/profile` - Read the own profile, change the own name
- `POST /auth/forgot-password`, `POST /auth/reset-password` - Reset a password with a code sent by e-mail

### Chat

- `POST /chat/prompt` - Send prompt to AI
- `GET /chat/stream/:id` - Stream AI response
- `POST /chat/feedback` - Submit feedback

### Files

- `POST /files/upload` - Upload image/audio files
- `GET /files/:id` - Get file details

## 🔗 Integration

This server application is designed to work with:

- **Frontend**: Angular client application (see `../client/README.md`)
- **Database**: Hybrid PostgreSQL + MongoDB setup (see `../db/`)

## 🤝 Contributing

1. Follow the NestJS style guide
2. Write unit tests for new features
3. Ensure all tests pass before submitting PRs
4. Update API documentation as needed

## 📚 Resources

- [NestJS Documentation](https://docs.nestjs.com/)
- [NestJS Deployment Guide](https://docs.nestjs.com/deployment)
- [NestJS Testing](https://docs.nestjs.com/fundamentals/testing)

## 📄 License

See the main [README.md](../../README.md#license).
