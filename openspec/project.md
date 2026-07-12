# Project Context

## Purpose
Hubei Historical Map Resource Library (湖北历史地图资源库) - A web application for viewing and comparing historical maps. The system allows users to interact with historical maps, compare different time periods, and manage map resources through a user-friendly interface.

## Tech Stack
- **Frontend**: Vue 3, TypeScript, Vite, Element Plus UI framework
- **Backend**: Django 5.1.3, Django REST Framework
- **Database**: SQLite (development and production)
- **Maps**: Leaflet.js with leaflet.sync for map synchronization
- **State Management**: Pinia
- **Routing**: Vue Router 4
- **Styling**: Element Plus components with custom CSS
- **Deployment**: Docker with Nginx reverse proxy
- **Authentication**: Django session-based auth with simple captcha
- **File Handling**: Pillow for image processing

## Project Conventions

### Code Style
- **TypeScript**: Strict mode enabled, ESNext target
- **Vue 3**: Composition API with `<script setup>` syntax
- **CSS**: Scoped styles in Vue components, global styles in main.css
- **Chinese Localization**: Primary language is Chinese (zh-hans), Element Plus configured with zh-cn locale
- **File Organization**:
  - Frontend components in `src/components/`
  - Views/pages in `src/views/`
  - Stores in `src/stores/`
  - Backend Django app: `map_api`

### Architecture Patterns
- **Frontend**: Single Page Application (SPA) with Vue 3
- **Backend**: Django REST API with Django REST Framework
- **API Design**: RESTful endpoints under `/api/`
- **State Management**: Pinia stores for centralized state
- **Routing**: Vue Router with named routes and navigation guards
- **CORS**: Configured for development and production origins
- **Docker**: Multi-stage builds for production deployment

### Testing Strategy
- No formal testing framework currently configured
- ESLint for code quality with Vue and TypeScript configs
- Prettier for code formatting
- Development server with hot reload for manual testing

### Git Workflow
- No specific branching strategy documented
- Commit messages should follow conventional format (inferred from Chinese project context)

## Domain Context
This is a historical map visualization and comparison system. Key domain concepts:
- **Historical Maps**: Digital representations of maps from different time periods
- **Map Comparison**: Side-by-side or synchronized viewing of maps from different eras
- **Geospatial Data**: Maps with geographic coordinates and spatial information
- **Resource Management**: Upload, storage, and organization of map files
- **User Authentication**: Session-based login system for accessing features

## Important Constraints
- **File Upload Size**: Maximum 5GB per file (configured in Django settings)
- **Database**: SQLite only (suitable for the current scale)
- **Deployment**: Designed for Docker containerization
- **Browser Compatibility**: Modern browsers supporting ESNext
- **Language**: Primarily Chinese interface (zh-hans)
- **Timezone**: Asia/Shanghai timezone
- **CORS**: Restricted to specific origins in production

## External Dependencies
- **Map Services**: Leaflet.js for interactive map rendering
- **CDN**: Element Plus assets and icons
- **Docker**: nginx:stable-alpine for reverse proxy
- **Python Packages**: Django ecosystem with REST framework, CORS headers, filters, and captcha
- **Node.js**: Vite build tool and development server
