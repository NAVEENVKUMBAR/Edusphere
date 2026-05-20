# EduSphere - Immersive and AI-powered Platform

An intelligent educational platform combining AI-powered content generation with interactive 3D visualization for enhanced learning experiences.

## 🚀 Features

### Core Functionality
- **AI-Powered Content Generation**: Automatically create MCQs, worksheets, and flashcards from PDF textbooks
- **Interactive 3D Learning**: Subject-specific 3D models for immersive education
- **Smart Classroom Management**: Virtual classrooms with progress tracking
- **Role-Based Access**: Student, Teacher, and Admin dashboards
- **Analytics Dashboard**: Comprehensive learning analytics and insights

### Technical Highlights 
- Modern Flask backend with RESTful APIs
- Responsive HTML/CSS/JavaScript frontend
- JWT authentication and authorization
- MongoDB database integration
- AI service integration (Gemini Flash)

## 📁 Project Structure

```
Bagalkot/
├── backend/                 # Python Flask Backend
│   ├── routes/             # API route handlers
│   ├── services/           # Business logic services
│   ├── app.py             # Main Flask application
│   ├── config.py          # Configuration settings
│   └── requirements.txt   # Python dependencies
├── frontend/               # HTML/CSS/JavaScript Frontend
│   ├── css/               # Stylesheets
│   ├── js/                # JavaScript files
│   ├── pages/             # HTML pages by role
│   ├── index.html         # Landing page
│   ├── login.html         # Authentication page
│   └── register.html      # Registration page
├── PRD.txt                # Product Requirements Document
└── start.bat              # Windows startup script
```

## 🛠️ Quick Start

### Prerequisites
- Python 3.8+
- MongoDB (local or remote instance)
- Git

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd Bagalkot
```

2. **Setup Backend**
```bash
cd backend
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

3. **Configure Environment**
Create `backend/.env` file:
```env
MONGO_URI=mongodb://localhost:27017/
MONGO_DB=EduSphere
JWT_SECRET_KEY=your-jwt-secret-here-change-in-production
GEMINI_API_KEY=your-gemini-api-key
DEBUG=false
CORS_ORIGINS=http://localhost:3000
API_HOST=0.0.0.0
API_PORT=5000
MODEL_MAX_CONTENT_LENGTH=104857600  # 100MB
TEXTBOOK_RAW_TEXT_LIMIT=50000
```

4. **Start MongoDB**
```bash
# MongoDB should be running on localhost:27017
# If using MongoDB Atlas, update MONGO_URI in .env
# Collections are created automatically on first use
```

5. **Start the Application**
```bash
# Method 1: Using startup script
start.bat

# Method 2: Manual start
# Terminal 1 - Backend
cd backend
venv\Scripts\activate
python app.py

# Terminal 2 - Frontend
cd frontend
python server.py 3000
```

6. **Access the Application**
- Frontend: http://localhost:3000
- Backend API: http://localhost:5000/api
- Health Check: http://localhost:5000/api/health

## 🔧 API Endpoints

### Authentication
- `POST /api/auth/register` - User registration
- `POST /api/auth/login` - User login
- `GET /api/auth/profile` - Get user profile
- `PUT /api/auth/profile` - Update profile

### Content Management
- `POST /api/textbook/upload` - Upload PDF textbook
- `GET /api/textbook/{id}` - Get textbook details
- `POST /api/mcq/generate` - Generate MCQs
- `POST /api/worksheet/generate` - Generate worksheets
- `POST /api/flashcard/generate` - Generate flashcards

### 3D Models
- `GET /api/models` - List available 3D models
- `GET /api/models/{id}` - Get specific model
- `POST /api/models` - Upload new model (Admin)

### Classroom
- `POST /api/classroom` - Create classroom
- `GET /api/classroom/{id}` - Get classroom details
- `POST /api/classroom/{id}/join` - Join classroom
- `GET /api/classroom/{id}/students` - List students

### Analytics
- `GET /api/analytics/dashboard` - Get dashboard data
- `GET /api/analytics/progress` - Get progress reports

## 🎯 User Roles

### Student
- Access learning materials
- Generate study content
- Join virtual classrooms
- Track learning progress
- Interact with 3D models

### Teacher
- Create and manage classrooms
- Upload educational content
- Generate assessments
- Monitor student progress
- Access analytics dashboard

### Admin
- User management
- Content moderation
- System configuration
- 3D model management
- Platform analytics

## 🔒 Security Features

- JWT token-based authentication
- Password encryption with bcrypt
- Role-based authorization
- Input validation and sanitization
- Secure file handling
- CORS protection

## 📊 Performance Metrics

- API response time: < 2 seconds
- Concurrent user support: 1000+
- File upload limit: 50MB
- System uptime: 99.5%+
- Database query performance: < 500ms

## 🤖 AI Integration

### Current AI Services
- **Google Gemini Flash**: Content generation and natural language processing
- **PDF Processing**: Text extraction and analysis using PyPDF2

### AI-Powered Features
- Automatic MCQ generation from textbooks
- Personalized worksheet creation
- Smart flashcard generation
- AI tutoring assistance
- Content difficulty adaptation

## 🚀 Deployment

### Development
```bash
# Use the provided startup script
start.bat
```

### Production (Recommended)
1. Use Docker containerization
2. Deploy to cloud platform (AWS/Azure/GCP)
3. Setup MongoDB (Atlas recommended for production)
4. Configure environment variables
5. Implement CI/CD pipeline
6. Enable HTTPS

## 📈 Future Enhancements

### Planned Features
- Mobile application development
- AR/VR integration for immersive learning
- Multi-language support
- Offline mode capability
- Advanced collaborative learning tools
- Voice-based interaction
- Personalized learning paths
- Predictive learning analytics

## 📞 Support

For issues, questions, or contributions:
- Create an issue in the repository
- Contact the development team
- Check the documentation

## 📄 License

This project is proprietary and confidential. All rights reserved.

## 🙏 Acknowledgments

- Google Gemini for AI services
- Three.js for 3D visualization
- Flask community for web framework
- MongoDB for database management

---

*Transforming education through intelligent technology and immersive experiences*