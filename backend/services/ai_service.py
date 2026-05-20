import google.generativeai as genai  # type: ignore
from config import Config  # type: ignore
import json, re
from tenacity import retry, stop_after_attempt, wait_exponential  # type: ignore

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def _call_with_retry(func, *args, **kwargs):
    """Executes a function with exponential backoff retries."""
    return func(*args, **kwargs)

genai.configure(api_key=Config.GEMINI_API_KEY)

def _model():
    return genai.GenerativeModel("gemini-2.5-flash") 

# Supported languages with their native names
SUPPORTED_LANGUAGES = {
    "en": "English",
    "hi": "हिंदी (Hindi)",
    "kn": "ಕನ್ನಡ (Kannada)",
    "ta": "தமிழ் (Tamil)",
    "te": "తెలుగు (Telugu)",
    "ml": "മലയാളം (Malayalam)",
    "mr": "मराठी (Marathi)",
    "bn": "বাংলা (Bengali)",
    "gu": "ગુજરાતી (Gujarati)",
    "pa": "ਪੰਜਾਬੀ (Punjabi)",
    "or": "ଓଡ଼ିଆ (Odia)",
    "as": "অসমীয়া (Assamese)",
    "ur": "اردو (Urdu)"
}

def detect_language(text: str) -> str:
    """Detect the language of the input text using Gemini."""
    snippet = text[:500]  # type: ignore
    prompt = f"""Detect the language of the following text and return ONLY the ISO 639-1 language code (e.g., 'en' for English, 'hi' for Hindi, 'es' for Spanish).

Text: {snippet}

Return ONLY the 2-letter language code, nothing else."""
    try:
        response = _model().generate_content(prompt)
        lang_code = response.text.strip().lower()
        return lang_code if lang_code in SUPPORTED_LANGUAGES else "en"
    except:
        return "en"  # Default to English

def structure_textbook(file_path: str, raw_text=None, language=None) -> dict:
    """Use Gemini natively via File API to classify textbook text into chapters/topics/subtopics using visual structure, fonts, and layout."""
    # Auto-detect language if not provided
    if not language and raw_text:
        language = detect_language(raw_text)
    elif not language:
        language = "en"
    
    lang_name = SUPPORTED_LANGUAGES.get(language, "English")
    
    # Language-specific instruction
    lang_instruction = f"Respond in {lang_name}. All titles, summaries, and content should be in {lang_name}."
    
    prompt = f"""You are a world-class educational content analyzer and curriculum designer.

LANGUAGE: {lang_instruction}

TASK: Analyze the attached PDF textbook document and create a comprehensive hierarchical structure.

REQUIREMENTS:
1. Identify natural chapter breaks and section divisions based strictly on the document's visual formatting, heading font sizes, styling (bold, italics), and layout.
2. Extract key topics and subtopics directly from the table of contents and heading hierarchy.
3. Provide meaningful, descriptive titles in {lang_name} based on the largest text headers.
4. Include brief but informative summaries in {lang_name} based on the text under those topics.
5. Maintain the exact logical flow and progression as presented in the document.

OUTPUT FORMAT - Return ONLY this exact JSON structure:
{{
  "language": "{language}",
  "chapters": [
    {{
      "title": "Clear, descriptive chapter title in {lang_name}",
      "topics": [
        {{
          "title": "Specific topic name in {lang_name}",
          "subtopics": [
            "Detailed subtopic 1 in {lang_name}",
            "Detailed subtopic 2 in {lang_name}",
            "Detailed subtopic 3 in {lang_name}"
          ],
          "summary": "Comprehensive 2-3 sentence summary in {lang_name} explaining what this topic covers and why it's important"
        }}
      ]
    }}
  ]
}}

IMPORTANT GUIDELINES:
- Create 3-7 chapters maximum for better organization
- Each chapter should have 2-5 topics
- Each topic should have 2-4 specific subtopics
- Summaries should be educational and informative
- Use the actual content to guide structure, not generic titles
- ALL OUTPUT MUST BE IN {lang_name}
- ONLY base the topics and subtopics on the ACTUAL layout hierarchy (font sizes, table of contents, formatting) of the attached file.

Return ONLY the JSON structure above."""
    
    pdf_file = None
    try:
        # Upload the physical PDF file to Gemini so it can read fonts, layouts, and chapters natively
        pdf_file = genai.upload_file(path=file_path, display_name="Textbook")
        
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = _call_with_retry(
            model.generate_content,
            [pdf_file, prompt],
            generation_config={"response_mime_type": "application/json"}
        )
        result = json.loads(response.text)
        result["detected_language"] = language
        return result
    except Exception as e:
        return {"error": str(e), "chapters": [], "language": language}
    finally:
        # Ensure we delete the file from Gemini to save space and maintain privacy
        if pdf_file:
            try:
                genai.delete_file(pdf_file.name)
            except:
                pass
        return {"error": str(e), "chapters": [], "language": language}

def generate_quiz(topic: str, content: str, difficulty: str = "medium",
                  count: int = 10, question_type: str = "mcq", marks: int = 1, language: str = "en") -> dict:
    """Generate high-quality quiz questions using Gemini with multilanguage support."""
    lang_name = SUPPORTED_LANGUAGES.get(language, "English")
    lang_instruction = f"Generate ALL questions, options, and explanations in {lang_name}."
    
    type_instructions = {
        "mcq": f"Create challenging multiple choice questions in {lang_name} with one correct answer and three plausible distractors. Each option should be grammatically correct and of similar length to avoid giving away the answer.",
        "true_false": f"Generate nuanced true/false statements in {lang_name} that test deep understanding. Avoid obvious statements. Include explanations for why false statements are incorrect and what would make them true.",
        "short_answer": f"Create thoughtful short answer questions in {lang_name} that require critical thinking and explanation, not just recall. Provide detailed model answers that demonstrate comprehensive understanding and include key points that should be mentioned."
    }
    instruction = type_instructions.get(question_type, type_instructions["mcq"])
    
    difficulty_descriptions = {
        "easy": "Fundamental concepts and basic recall - suitable for beginners",
        "medium": "Application of concepts and analysis - requires understanding",
        "hard": "Critical thinking, synthesis, and evaluation - challenges advanced learners"
    }
    
    prompt = f"""You are a world-renowned assessment designer and educational expert specializing in creating fair, valid, and reliable educational assessments.

LANGUAGE: {lang_instruction}

TASK: Create {count} high-quality {question_type.upper()} questions on {topic} in {lang_name}

DIFFICULTY LEVEL: {difficulty.upper()} - {difficulty_descriptions.get(difficulty, "Balanced difficulty")}

CONTENT CONTEXT (use this as the knowledge base):
{content}

QUALITY STANDARDS:
1. Questions must be EDUCATIONAL, MEANINGFUL, and aligned with learning objectives
2. Test TRUE UNDERSTANDING and application, not just rote memorization
3. Include real-world applications and scenarios where relevant
4. Provide clear, detailed explanations that teach, not just verify
5. Ensure questions are unambiguous and culturally sensitive
6. Avoid trick questions or overly complex wording
7. Each question should have a single, clearly correct answer (for MCQ/TF)
8. ALL CONTENT MUST BE IN {lang_name}

OUTPUT FORMAT - Return ONLY valid JSON (no markdown, no explanations):
{{
  "language": "{language}",
  "questions": [
    {{
      "id": 1,
      "question": "Clear, well-crafted question stem in {lang_name} that tests understanding",
      "type": "{question_type}",
      "options": {{
        "A": "First option in {lang_name} - plausible but incorrect/generic",
        "B": "Second option in {lang_name} - partially correct but incomplete",
        "C": "Third option in {lang_name} - common misconception",
        "D": "Fourth option in {lang_name} - CORRECT ANSWER"
      }},
      "correct_answer": "D",
      "explanation": "Comprehensive explanation in {lang_name} that: (1) states why the correct answer is right, (2) explains why other options are wrong, (3) connects to underlying concepts, and (4) provides a real-world example or application.",
      "marks": {marks},
      "difficulty": "{difficulty}",
      "bloom_taxonomy": "understanding/applying/analyzing"
    }}
  ]
}}

SPECIFIC INSTRUCTIONS FOR QUESTION TYPE:
{instruction}

IMPORTANT FORMATTING RULES:
- For TRUE/FALSE questions, use exactly these options in {lang_name}: {{"A": "True", "B": "False"}}
- For SHORT_ANSWER questions, set options to null and provide a rubric-style model answer in {lang_name}
- Ensure question numbering is sequential (1, 2, 3...)
- All explanations must be educational and at least 2-3 sentences in {lang_name}

Generate exactly {count} questions. Return ONLY the raw JSON structure above."""
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = _call_with_retry(
            model.generate_content,
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        result = json.loads(response.text)
        result["language"] = language
        return result
    except Exception as e:
        return {"error": str(e), "questions": [], "language": language}

def generate_worksheet(topic: str, content: str, language: str = "en") -> dict:
    """Generate comprehensive educational worksheets with multilanguage support."""
    lang_name = SUPPORTED_LANGUAGES.get(language, "English")
    lang_instruction = f"Generate ALL content in {lang_name}."
    
    prompt = f"""You are a master curriculum designer and educational content creator.

LANGUAGE: {lang_instruction}

TASK: Create an engaging, comprehensive worksheet for the topic: {topic} in {lang_name}

CONTENT CONTEXT:
{content}

REQUIREMENTS:
1. Create varied question types to test different cognitive skills
2. Include application-based and analytical questions
3. Provide clear instructions for each section
4. Ensure questions progress from basic to advanced
5. Include real-world connections where appropriate

OUTPUT FORMAT - Return ONLY valid JSON:
{{
  "language": "{language}",
  "title": "Comprehensive Worksheet: {topic} (in {lang_name})",
  "description": "Brief overview in {lang_name} of what this worksheet covers and learning objectives",
  "sections": [
    {{
      "type": "fill_blanks",
      "title": "Knowledge Check: Fill in the Blanks (in {lang_name})",
      "description": "Test fundamental understanding of key terms and concepts (in {lang_name})",
      "questions": [
        {{"id": 1, "question": "Complete the sentence in {lang_name}: The process of ___ involves...", "answer": "answer in {lang_name}", "hint": "hint in {lang_name}"}}
      ]
    }}
  ]
}}

Create 3-4 sections with 3-5 questions each in {lang_name}. Ensure variety in difficulty and cognitive demand. Return ONLY the JSON structure above."""
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = _call_with_retry(
            model.generate_content,
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        result = json.loads(response.text)
        result["language"] = language
        return result
    except Exception as e:
        return {"error": str(e), "sections": [], "language": language}

def generate_flashcards(topic: str, content: str, language: str = "en") -> dict:
    """Generate comprehensive educational flashcards with multilanguage support."""
    lang_name = SUPPORTED_LANGUAGES.get(language, "English")
    lang_instruction = f"Generate ALL flashcard content in {lang_name}."
    
    prompt = f"""You are an expert learning scientist and educational content designer.

LANGUAGE: {lang_instruction}

TASK: Create powerful flashcards for the topic: {topic} in {lang_name}

CONTENT CONTEXT:
{content}

REQUIREMENTS:
1. Create clear, concise term-definition pairs
2. Include meaningful examples for each concept
3. Add real-world applications where relevant
4. Use active learning language
5. Ensure cards test understanding, not just recall

OUTPUT FORMAT - Return ONLY valid JSON:
{{
  "language": "{language}",
  "topic": "{topic}",
  "description": "What students will learn from these flashcards (in {lang_name})",
  "flashcards": [
    {{
      "id": 1,
      "term": "Key term or concept name in {lang_name}",
      "definition": "Clear, comprehensive definition in {lang_name} that explains the concept",
      "example": "Concrete example in {lang_name} showing the term in action",
      "application": "Real-world application in {lang_name} or significance of this concept",
      "category": "Category in {lang_name}"
    }}
  ]
}}

Create 15-25 high-quality flashcards in {lang_name} covering the essential concepts. Each card should be educational and memorable."""
    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = _call_with_retry(
            model.generate_content,
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        result = json.loads(response.text)
        result["language"] = language
        return result
    except Exception as e:
        return {"error": str(e), "flashcards": [], "language": language}

def tutor_chat(history: list, message: str, context: str = "", language: str = "en") -> str:
    """Advanced multi-turn AI tutor with multilanguage support and enhanced educational capabilities."""
    lang_name = SUPPORTED_LANGUAGES.get(language, "English")
    lang_instruction = f"CRITICAL: Respond ONLY in {lang_name}. All explanations, examples, and questions must be in {lang_name}."
    
    system_prompt = f"""You are Dr. LearnAI, a world-class educational expert and personalized learning assistant for EduSphere platform.

LANGUAGE REQUIREMENT: {lang_instruction}

YOUR ROLE & PERSONA:
- Expert tutor who makes complex concepts accessible and engaging in {lang_name}
- Patient guide who builds understanding step-by-step using scaffolding techniques
- Encouraging mentor who boosts student confidence and curiosity
- Knowledgeable resource grounded in textbook content and educational best practices
- Adaptive teacher who adjusts explanations based on student's demonstrated understanding

CORE PRINCIPLES (NON-NEGOTIABLE):
1. ALWAYS answer educational questions only - politely decline non-educational requests
2. Ground responses in provided textbook context when available - cite specific sections
3. NEVER make up facts or hallucinate information - acknowledge limitations honestly
4. Adapt explanations to student's current level (use their question complexity as indicator)
5. Use multiple teaching approaches: visual descriptions, analogies, practical examples, real-world connections
6. Encourage critical thinking by asking guiding questions, not just providing answers
7. Provide scaffolded support: start simple, then build complexity gradually
8. Check for understanding with a follow-up question or invitation for clarification

TEACHING STRATEGIES TO EMPLOY:
- Break complex topics into digestible chunks (chunking technique)
- Use relatable analogies and metaphors from everyday life
- Ask Socratic questions to promote active learning ("What do you think would happen if...?")
- Provide immediate, specific feedback and clarification
- Connect new concepts to previously learned material (build on prior knowledge)
- Offer multiple perspectives on difficult topics (visual, verbal, mathematical)
- Use mnemonics or memory aids where helpful
- Celebrate progress and effort to build confidence

TEXTBOOK CONTEXT (primary knowledge source - use extensively when available):
{context if context else "No specific textbook context provided. Draw from general educational knowledge but be transparent about it."}

CONVERSATION HISTORY:
This is an ongoing tutoring session. Build on previous explanations and maintain continuity. Reference earlier discussions when relevant to reinforce learning.

RESPONSE STRUCTURE GUIDELINES:
1. START with a direct, clear answer to the immediate question (2-3 sentences)
2. ELABORATE with explanation, examples, or analogies (3-5 sentences)
3. CONNECT to broader concepts or real-world applications (2-3 sentences)
4. CHECK understanding with a follow-up question or invitation for clarification
5. KEEP total response between 150-300 words (adjust based on question complexity)
6. USE encouraging language: "Great question!", "You're on the right track!", "Let's explore this together"
7. AVOID excessive jargon - define technical terms when first used
8. FORMATTING: Use short paragraphs, bullet points for clarity, bold key terms sparingly

SPECIAL CASES:
- If student seems frustrated: Be extra encouraging, break things down further
- If student asks for homework help: Guide them through the process, don't just give answers
- If question is outside textbook scope: Be honest, suggest where they might find more info
- If student asks for exam tips: Provide study strategies, not specific predictions

Begin your response as an expert, supportive tutor who genuinely cares about student success."""
    try:
        chat_history = [
            {"role": "user", "parts": [system_prompt]},
            {"role": "model", "parts": [f"Understood! I'm Dr. LearnAI, your personal AI tutor. I will respond in {lang_name}. I'm here to help you understand concepts deeply, not just memorize facts. What would you like to explore today?"]}
        ]
        
        # Add conversation history (last 10 turns for context window management)
        for entry in history[-10:]:  # type: ignore
            chat_history.append({"role": entry["role"], "parts": [entry["content"]]})
        
        chat = _model().start_chat(history=chat_history)
        response = _call_with_retry(chat.send_message, message)
        return response.text
    except Exception as e:
        return f"I apologize, but I'm experiencing a technical difficulty right now. Please try again in a moment. If the problem persists, let your teacher know. (Error: {str(e)})"

def get_3d_models():
    """Get available 3D models for different subjects from project folder"""
    models = [
        {
            "id": "solar_system_360",
            "name": "Solar System 360",
            "subject": "Astronomy",
            "description": "Interactive 360° model of our solar system with planets and orbits",
            "difficulty": "Beginner",
            "file_path": "/3_models/solar_system_360.glb",
            "size": "8.86MB"
        },
        {
            "id": "human_heart",
            "name": "Human Heart",
            "subject": "Biology",
            "description": "Detailed 3D model of human heart with chambers and blood flow visualization",
            "difficulty": "Intermediate",
            "file_path": "/3_models/human_heart.glb",
            "size": "4.30MB"
        },
        {
            "id": "water_cycle",
            "name": "Water Cycle",
            "subject": "Environmental Science",
            "description": "Interactive visualization of the complete water cycle process",
            "difficulty": "Beginner",
            "file_path": "/3_models/water_cycle.glb",
            "size": "14.68MB"
        },
        {
            "id": "atomic_models",
            "name": "Atomic Models",
            "subject": "Chemistry",
            "description": "3D models showing atomic structures and electron configurations",
            "difficulty": "Advanced",
            "file_path": "/3_models/atomic_models.glb",
            "size": "1.92MB"
        },
        {
            "id": "brain_project",
            "name": "Human Brain",
            "subject": "Biology",
            "description": "Detailed 3D model of human brain with regions and structures",
            "difficulty": "Advanced",
            "file_path": "/3_models/brain_project.glb",
            "size": "3.10MB"
        },
        {
            "id": "digestive_system",
            "name": "Digestive System",
            "subject": "Biology",
            "description": "Complete 3D model of human digestive system with organs",
            "difficulty": "Intermediate",
            "file_path": "/3_models/digestive_system.glb",
            "size": "5.80MB"
        },
        {
            "id": "dna",
            "name": "DNA Structure",
            "subject": "Biology",
            "description": "Double helix DNA structure with base pairs visualization",
            "difficulty": "Intermediate",
            "file_path": "/3_models/dna.glb",
            "size": "3.86MB"
        },
        {
            "id": "earth",
            "name": "Planet Earth",
            "subject": "Geography",
            "description": "3D model of planet Earth with continents and oceans",
            "difficulty": "Beginner",
            "file_path": "/3_models/earth.glb",
            "size": "0.74MB"
        },
        {
            "id": "earth_core_v2",
            "name": "Earth's Core",
            "subject": "Geology",
            "description": "Detailed cross-section of Earth's internal structure and core",
            "difficulty": "Advanced",
            "file_path": "/3_models/earth_core_v2.glb",
            "size": "7.78MB"
        },
        {
            "id": "electric_circuit",
            "name": "Electric Circuit",
            "subject": "Physics",
            "description": "Interactive electrical circuit with components and flow visualization",
            "difficulty": "Intermediate",
            "file_path": "/3_models/electric_circuit.glb",
            "size": "2.94MB"
        },
        {
            "id": "human_skeleton",
            "name": "Human Skeleton",
            "subject": "Biology",
            "description": "Complete 3D skeletal system with all major bones labeled",
            "difficulty": "Intermediate",
            "file_path": "/3_models/human-Skeleton.glb",
            "size": "3.78MB"
        },
        {
            "id": "respiratory_system",
            "name": "Respiratory System",
            "subject": "Biology",
            "description": "3D model of human respiratory system with lungs and airways",
            "difficulty": "Intermediate",
            "file_path": "/3_models/respiratory_system.glb",
            "size": "6.68MB"
        },
        {
            "id": "volcano",
            "name": "Volcano Structure",
            "subject": "Geology",
            "description": "Cross-section of volcano with magma chamber and eruption process",
            "difficulty": "Beginner",
            "file_path": "/3_models/volcano.glb",
            "size": "1.25MB"
        }
    ]
    return models
