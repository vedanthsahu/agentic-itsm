#Agentic ITSM

Agentic ITSM is a Retrieval-Augmented Generation (RAG) powered enterprise assistant that transforms static documents into intelligent, searchable knowledge. Upload PDFs, DOC, or DOCX files and ask natural questions to get accurate, context-aware answers derived from your data. It supports multi-turn conversations and feels like chatting with a knowledgeable colleague who never forgets.

**Key Features**

• Upload documents and query knowledge directly from content
• Retrieval based on embeddings for grounded answers
• Multi-turn conversation memory
• Supports multiple document formats (PDF, DOC, DOCX)
• Clean modular architecture with separate client and server
• Cloud-ready with CI/CD automation
• Future-ready to add more LLM or DB providers


## Tech Stack:
 
Frontend Framework: Angular 18.2
UI Components: PrimeNG 17.18.9
Styling: Tailwind CSS 3.4.10

## Prerequisites

Install the following before setup:
 npm, Angular CLI

## Install frontend dependencies

npm install

npm install -g @angular/cli
 
## Monorepo Structure:
 
This project is organized as a monorepo with the following structure:
 
client/ - Angular frontend application
server/ - NestJS backend API
Root - Shared configuration and workspace management
 
## Installation & Setup
1. Clone the repository:
 git clone <repository-url>
 cd agentic-itsm
 
2. Install all dependencies:
  npm run install:server
  npm run install:client
 
3. Set up environment variables:
  cp .env.example .env
  # Edit .env with your configuration
 
4. Start development servers:
  npm run start:server
  npm run start:client
 
## Project Structure:
ai-foundry/
├── client/                    # Angular frontend application
│   ├── src/
│   ├── package.json
│   └── README.md
├── server/                    # NestJS backend API
│   ├── src/
│   ├── package.json
│   └── README.md
├── package.json               # Root workspace configuration
└── README.md                  # This file
 
## Development:
  # Individual Workspace Scripts
    ## Client (Angular):
      - `npm run start` - Start the Angular development server
      - `npm run build` - Build the Angular application
    ## Server (NestJS):
      - `npm run start:dev` - Start the NestJS server in development mode
      - `npm run build` - Build the NestJS application
 
## Github Workflows:
  - deploy-be  : Deploy backend to production environment
  - deploy-ui  : Deploy frontend to production environment

