#!/usr/bin/env python3
"""
A-TALK: Conversational Voice/Form Assistant
Follows the exact specification for wake words, flow, and terminal display.
"""

import json
import os
import re
import time
import threading
from typing import Optional, Tuple, List
from datetime import datetime
import logging
import pyaudio
import numpy as np

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import dependencies
try:
    from vosk import Model, KaldiRecognizer
    VOSK_AVAILABLE = True
except ImportError:
    VOSK_AVAILABLE = False
    print("⚠️ Vosk not available")

try:
    import pyttsx3
    PYTTSX3_AVAILABLE = True
except ImportError:
    PYTTSX3_AVAILABLE = False
    print("⚠️ pyttsx3 not available")

class A_TALK_TTS:
    """A-TALK Text-to-Speech with terminal display"""
    
    def __init__(self):
        self.tts = None
        self._initialize_tts()
    
    def _initialize_tts(self):
        """Initialize TTS engine"""
        try:
            if PYTTSX3_AVAILABLE:
                self.tts = pyttsx3.init()
                voices = self.tts.getProperty('voices')
                if voices:
                    self.tts.setProperty('voice', voices[0].id)
                self.tts.setProperty('rate', 150)
                self.tts.setProperty('volume', 0.9)
                logger.info("✅ A-TALK TTS initialized")
            else:
                logger.error("❌ No TTS engine available")
        except Exception as e:
            logger.error(f"❌ Failed to initialize TTS: {e}")
    
    def speak(self, text: str, show_in_terminal: bool = True):
        """Speak text and optionally show in terminal"""
        if not text or not self.tts:
            return
        
        if show_in_terminal:
            print(f"\n🤖 A-TALK: {text}")
        
        try:
            # Clear any pending speech
            self.tts.stop()
            
            # Speak the text
            self.tts.say(text)
            self.tts.runAndWait()
            
            # Small pause to ensure speech is complete
            time.sleep(0.1)
            
        except Exception as e:
            logger.error(f"❌ Error in TTS: {e}")
            # Fallback to terminal output only
            if show_in_terminal:
                print(f"🤖 A-TALK (TTS Error): {text}")

class A_TALK_STT:
    """A-TALK Speech-to-Text with improved accuracy"""
    
    def __init__(self, model_path: str = "models/vosk-model-small-en-us-0.15"):
        self.model_path = model_path
        self.model = None
        self.recognizer = None
        self.audio = pyaudio.PyAudio()
        self.stream = None
        
        self._load_model()
    
    def _load_model(self):
        """Load Vosk model"""
        try:
            if VOSK_AVAILABLE and os.path.exists(self.model_path):
                self.model = Model(self.model_path)
                self.recognizer = KaldiRecognizer(self.model, 16000)
                logger.info(f"✅ Vosk model loaded from: {self.model_path}")
            else:
                logger.error(f"❌ Vosk model not found at: {self.model_path}")
        except Exception as e:
            logger.error(f"❌ Error loading Vosk model: {e}")
    
    def listen(self, timeout: float = 20.0, max_attempts: int = 3) -> Optional[str]:
        """Listen for speech with improved accuracy"""
        if not self.recognizer:
            logger.error("❌ Vosk recognizer not initialized")
            return None
        
        for attempt in range(max_attempts):
            try:
                logger.info(f"🎤 Listening attempt {attempt + 1}/{max_attempts}...")
                
                # Open audio stream
                self.stream = self.audio.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=16000,
                    input=True,
                    frames_per_buffer=1024
                )
                
                # Listen for speech with silence detection
                start_time = time.time()
                frames = []
                silence_start = None
                silence_threshold = 1.5  # 1.5 seconds of silence
                
                while time.time() - start_time < timeout:
                    try:
                        data = self.stream.read(512, exception_on_overflow=False)
                        frames.append(data)
                        
                        # Process with Vosk
                        if self.recognizer.AcceptWaveform(data):
                            result = json.loads(self.recognizer.Result())
                            text = result.get('text', '').strip()
                            
                            if text:
                                logger.info(f"✅ Speech recognized: {text}")
                                return text
                            silence_start = None
                        else:
                            # Track silence
                            if silence_start is None:
                                silence_start = time.time()
                            elif time.time() - silence_start > silence_threshold:
                                # Check for partial results after silence
                                result = json.loads(self.recognizer.FinalResult())
                                text = result.get('text', '').strip()
                                if text:
                                    logger.info(f"✅ Speech detected after silence: {text}")
                                    return text
                                break
                    
                    except Exception as e:
                        logger.warning(f"⚠️ Audio read error: {e}")
                        continue
                
                # Final check
                result = json.loads(self.recognizer.FinalResult())
                text = result.get('text', '').strip()
                
                if text:
                    logger.info(f"✅ Final speech result: {text}")
                    return text
                
                # If no speech detected, try again
                if attempt < max_attempts - 1:
                    logger.info(f"⚠️ No speech detected, trying again... ({attempt + 1}/{max_attempts})")
                    time.sleep(1)
                
            except Exception as e:
                logger.error(f"❌ Error in listening attempt {attempt + 1}: {e}")
                if attempt < max_attempts - 1:
                    time.sleep(1)
            finally:
                if self.stream:
                    try:
                        self.stream.stop_stream()
                        self.stream.close()
                    except:
                        pass
        
        logger.info("❌ No speech detected after all attempts")
        return None

class A_TALK_Validator:
    """A-TALK input validation and parsing"""
    
    def __init__(self):
        self.field_patterns = {
            'name': [
                r'my name is (\w+(?:\s+\w+)*)',
                r'i am (\w+(?:\s+\w+)*)',
                r'call me (\w+(?:\s+\w+)*)',
                r'(\w+(?:\s+\w+)*)'
            ],
            'phone': [
                r'(\d{10})',
                r'(\d{3}[-.\s]?\d{3}[-.\s]?\d{4})',
                r'phone (\d+)',
                r'(\d{3}\s\d{3}\s\d{4})'
            ],
            'email': [
                r'(\w+@\w+\.\w+)',
                r'email (\w+@\w+\.\w+)',
                r'(\w+) at (\w+) dot (\w+)',
                r'(\w+) dot (\w+) at (\w+)'
            ],
            'age': [
                r'(\d+)\s*years?\s*old',
                r'age (\d+)',
                r'i am (\d+)',
                r'(\d+)'
            ],
            'number': [
                r'(\d+(?:\.\d+)?)',  # Matches integers and decimals
                r'(\d+)\s*degrees?',  # Matches "96 degrees"
                r'(\d+)\s*celsius',   # Matches "96 celsius"
                r'(\d+)\s*fahrenheit', # Matches "96 fahrenheit"
                r'(\d+)'
            ],
            'date': [
                r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
                r'(today)',
                r'(tomorrow)',
                r'(next week)'
            ],
            'time': [
                r'(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)',
                r'(morning)',
                r'(afternoon)',
                r'(evening)'
            ]
        }
        
        self.command_patterns = {
            'skip': [r'skip', r'pass', r'next'],
            'back': [r'go back', r'previous', r'before'],
            'repeat': [r'repeat', r'say again'],
            'edit': [r'edit', r'change', r'modify'],
            'submit': [r'submit', r'finish', r'done', r'complete'],
            'quit': [r'quit', r'exit', r'stop', r'cancel'],
            'move': [r'move to', r'switch to', r'other form']
        }
        
        # Dropdown options for various field types
        self.dropdown_options = {
            'blood_group': ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'],
            'gender': ['Male', 'Female', 'Other', 'Prefer not to say'],
            'marital_status': ['Single', 'Married', 'Divorced', 'Widowed', 'Separated', 'Domestic Partnership'],
            'education_level': ['No formal education', 'Primary school', 'High school', 'Bachelor\'s degree', 'Master\'s degree', 'Doctorate', 'Other'],
            'employment_status': ['Employed full-time', 'Employed part-time', 'Self-employed', 'Unemployed', 'Student', 'Retired', 'Disabled'],
            'income_level': ['Less than $25,000', '$25,000 - $50,000', '$50,000 - $75,000', '$75,000 - $100,000', 'More than $100,000', 'Prefer not to say'],
            'smoking_status': ['Never smoked', 'Former smoker', 'Current smoker', 'Occasional smoker'],
            'alcohol_consumption': ['Never', 'Occasionally', 'Moderately', 'Heavily', 'Former drinker'],
            'exercise_frequency': ['Never', 'Rarely', '1-2 times per week', '3-4 times per week', '5+ times per week', 'Daily'],
            'diet_type': ['Omnivore', 'Vegetarian', 'Vegan', 'Pescatarian', 'Keto', 'Paleo', 'Mediterranean', 'Other'],
            'sleep_quality': ['Excellent', 'Good', 'Fair', 'Poor', 'Very poor'],
            'stress_level': ['Very low', 'Low', 'Moderate', 'High', 'Very high'],
            'pain_level': ['No pain', 'Mild', 'Moderate', 'Severe', 'Very severe'],
            'urgency_level': ['Routine', 'Urgent', 'Emergency', 'Critical'],
            'appointment_type': ['Consultation', 'Follow-up', 'Screening', 'Treatment', 'Emergency', 'Routine check-up'],
            'payment_method': ['Cash', 'Credit card', 'Debit card', 'Insurance', 'Medicare', 'Medicaid', 'Other'],
            'language_preference': ['English', 'Spanish', 'French', 'German', 'Chinese', 'Hindi', 'Arabic', 'Other'],
            'contact_preference': ['Phone call', 'Text message', 'Email', 'Mail', 'In-person'],
            'emergency_contact_relationship': ['Spouse', 'Parent', 'Child', 'Sibling', 'Friend', 'Other relative', 'Other'],
            'allergy_severity': ['Mild', 'Moderate', 'Severe', 'Life-threatening'],
            'medication_frequency': ['Once daily', 'Twice daily', 'Three times daily', 'As needed', 'Weekly', 'Monthly'],
            'surgery_type': ['Elective', 'Emergency', 'Diagnostic', 'Therapeutic', 'Cosmetic'],
            'recovery_status': ['Fully recovered', 'Partially recovered', 'Still recovering', 'No improvement', 'Worse'],
            'family_history_relationship': ['Father', 'Mother', 'Sibling', 'Grandparent', 'Aunt/Uncle', 'Cousin', 'Other'],
            'symptom_duration': ['Less than 24 hours', '1-3 days', '1 week', '1 month', '3 months', '6 months', '1 year', 'More than 1 year'],
            'symptom_frequency': ['Constant', 'Daily', 'Weekly', 'Monthly', 'Occasionally', 'Rarely'],
            'medication_compliance': ['Always', 'Usually', 'Sometimes', 'Rarely', 'Never'],
            'side_effects': ['None', 'Mild', 'Moderate', 'Severe', 'Life-threatening'],
            'treatment_effectiveness': ['Very effective', 'Somewhat effective', 'Not very effective', 'Not effective at all', 'Made things worse'],
            'quality_of_life': ['Excellent', 'Good', 'Fair', 'Poor', 'Very poor'],
            'mobility_level': ['Fully mobile', 'Somewhat mobile', 'Limited mobility', 'Wheelchair bound', 'Bedridden'],
            'cognitive_function': ['Excellent', 'Good', 'Fair', 'Poor', 'Very poor'],
            'emotional_wellbeing': ['Excellent', 'Good', 'Fair', 'Poor', 'Very poor'],
            'social_support': ['Excellent', 'Good', 'Fair', 'Poor', 'None'],
            'financial_stress': ['None', 'Low', 'Moderate', 'High', 'Very high'],
            'access_to_care': ['Excellent', 'Good', 'Fair', 'Poor', 'Very poor'],
            'health_literacy': ['Excellent', 'Good', 'Fair', 'Poor', 'Very poor'],
            'technology_comfort': ['Very comfortable', 'Comfortable', 'Somewhat comfortable', 'Uncomfortable', 'Very uncomfortable'],
            'preferred_communication': ['Verbal', 'Written', 'Visual', 'Digital', 'Mixed'],
            'cultural_background': ['White/Caucasian', 'Black/African American', 'Hispanic/Latino', 'Asian', 'Native American', 'Pacific Islander', 'Mixed', 'Other'],
            'religious_preference': ['Christian', 'Muslim', 'Jewish', 'Hindu', 'Buddhist', 'Atheist', 'Agnostic', 'Other', 'Prefer not to say'],
            'sexual_orientation': ['Straight', 'Gay', 'Lesbian', 'Bisexual', 'Pansexual', 'Asexual', 'Other', 'Prefer not to say'],
            'disability_status': ['No disability', 'Physical disability', 'Mental disability', 'Sensory disability', 'Multiple disabilities', 'Prefer not to say'],
            'veteran_status': ['Veteran', 'Active duty', 'Reserve', 'Not a veteran', 'Prefer not to say'],
            'insurance_type': ['Private', 'Medicare', 'Medicaid', 'VA', 'Tricare', 'None', 'Other'],
            'primary_care_provider': ['Yes', 'No', 'Looking for one', 'Prefer not to say'],
            'specialist_care': ['Yes', 'No', 'Sometimes', 'Prefer not to say'],
            'emergency_room_visits': ['None', '1-2 times', '3-5 times', '6-10 times', 'More than 10 times'],
            'hospitalizations': ['None', '1 time', '2-3 times', '4-5 times', 'More than 5 times'],
            'medication_count': ['None', '1-2 medications', '3-5 medications', '6-10 medications', 'More than 10 medications'],
            'supplement_use': ['None', 'Vitamins', 'Herbs', 'Protein', 'Other', 'Multiple'],
            'alternative_medicine': ['None', 'Acupuncture', 'Chiropractic', 'Massage', 'Herbal medicine', 'Other'],
            'mental_health_history': ['None', 'Depression', 'Anxiety', 'Bipolar', 'PTSD', 'Other', 'Prefer not to say'],
            'substance_use': ['None', 'Alcohol', 'Tobacco', 'Marijuana', 'Prescription drugs', 'Illegal drugs', 'Other'],
            'domestic_violence': ['None', 'Current', 'Past', 'Prefer not to say'],
            'housing_status': ['Own home', 'Rent', 'Live with family', 'Homeless', 'Other'],
            'transportation': ['Own vehicle', 'Public transportation', 'Family/friends', 'Walking/biking', 'Other'],
            'food_security': ['Always have enough', 'Usually have enough', 'Sometimes worry', 'Often worry', 'Often go without'],
            'health_goals': ['Weight loss', 'Weight gain', 'Better fitness', 'Better nutrition', 'Stress management', 'Better sleep', 'Other'],
            'barriers_to_care': ['None', 'Cost', 'Transportation', 'Time', 'Language', 'Cultural', 'Other'],
            'health_priorities': ['Physical health', 'Mental health', 'Prevention', 'Treatment', 'Quality of life', 'Other'],
            'service_used': ['Veteran', 'Active duty', 'Reserve', 'Not a veteran', 'Prefer not to say']
        }
    
    def determine_field_type(self, field_name: str, data_type: str) -> str:
        """Determine the field type for dropdown matching"""
        field_name_lower = field_name.lower()
        
        # Map field names to dropdown types
        field_mappings = {
            'serviceused': 'service_used',
            'service_used': 'service_used',
            'veteranstatus': 'veteran_status',
            'veteran_status': 'veteran_status',
            'gender': 'gender',
            'maritalstatus': 'marital_status',
            'marital_status': 'marital_status',
            'educationlevel': 'education_level',
            'education_level': 'education_level',
            'employmentstatus': 'employment_status',
            'employment_status': 'employment_status',
            'incomlevel': 'income_level',
            'income_level': 'income_level',
            'smokingstatus': 'smoking_status',
            'smoking_status': 'smoking_status',
            'alcoholconsumption': 'alcohol_consumption',
            'alcohol_consumption': 'alcohol_consumption',
            'bloodgroup': 'blood_group',
            'blood_group': 'blood_group',
            'bloodgroup': 'blood_group',
            'blood_group': 'blood_group'
        }
        
        # Check for exact matches first
        if field_name_lower in field_mappings:
            return field_mappings[field_name_lower]
        
        # Check for partial matches
        for key, value in field_mappings.items():
            if key in field_name_lower or field_name_lower in key:
                return value
        
        return data_type.lower()
    
    def extract_field_value(self, text: str, field_type: str) -> Optional[str]:
        """Extract field value from text"""
        if not text:
            return None
        
        text = text.lower().strip()
        
        # Check for commands first
        for command, patterns in self.command_patterns.items():
            for pattern in patterns:
                if re.search(pattern, text):
                    return f"COMMAND:{command}"
        
        # Check field-specific patterns
        if field_type in self.field_patterns:
            for pattern in self.field_patterns[field_type]:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    if match.groups():
                        value = match.group(1)
                    else:
                        value = match.group(0)
                    
                    # Special handling for phone numbers
                    if field_type == 'phone':
                        digits_only = re.sub(r'\D', '', value)
                        if len(digits_only) == 10:
                            return f"({digits_only[:3]}) {digits_only[3:6]}-{digits_only[6:]}"
                    
                    # Special handling for email
                    if field_type == 'email' and 'at' in text and 'dot' in text:
                        email_parts = re.findall(r'(\w+)\s+at\s+(\w+)\s+dot\s+(\w+)', text)
                        if email_parts:
                            return f"{email_parts[0][0]}@{email_parts[0][1]}.{email_parts[0][2]}"
                    
                    return value.strip()
        
        # If no pattern matches, return the text as is
        return text.strip()
    
    def is_command(self, text: str) -> Tuple[bool, Optional[str]]:
        """Check if text is a command"""
        if not text:
            return False, None
        
        text = text.lower().strip()
        
        for command, patterns in self.command_patterns.items():
            for pattern in patterns:
                if re.search(pattern, text):
                    return True, command
        
        return False, None

    def _convert_word_ordinal_to_number(self, text: str) -> str:
        """Convert word-based ordinals to numbers"""
        word_to_number = {
            'first': '1', '1st': '1',
            'second': '2', '2nd': '2',
            'third': '3', '3rd': '3',
            'fourth': '4', '4th': '4',
            'fifth': '5', '5th': '5',
            'sixth': '6', '6th': '6',
            'seventh': '7', '7th': '7',
            'eighth': '8', '8th': '8',
            'ninth': '9', '9th': '9',
            'tenth': '10', '10th': '10'
        }
        
        text_lower = text.lower()
        for word, number in word_to_number.items():
            text_lower = text_lower.replace(word, number)
        
        return text_lower
    
    def _normalize_blood_group_name(self, text: str) -> str:
        """Normalize spoken blood group names to their symbols."""
        text_lower = text.lower().strip()
        
        # Handle common variations
        if text_lower in ['a positive', 'a plus', 'a+']: return 'A+'
        if text_lower in ['a negative', 'a minus', 'a-']: return 'A-'
        if text_lower in ['b positive', 'b plus', 'b+', 'be positive', 'be plus']: return 'B+'
        if text_lower in ['b negative', 'b minus', 'b-', 'be negative', 'be minus']: return 'B-'
        if text_lower in ['ab positive', 'ab plus', 'ab+']: return 'AB+'
        if text_lower in ['ab negative', 'ab minus', 'ab-']: return 'AB-'
        if text_lower in ['o positive', 'o plus', 'o+']: return 'O+'
        if text_lower in ['o negative', 'o minus', 'o-']: return 'O-'
        
        return text  # Return original if no match

class A_TALK_Agent:
    """A-TALK Voice/Form Assistant following exact specification"""
    
    def __init__(self, templates_dir: str = "sample_templates"):
        self.templates_dir = templates_dir
        self.templates = {}
        self.current_template = None
        self.current_field_index = 0
        self.form_data = {}
        
        # Initialize components
        self.validator = A_TALK_Validator()
        self.tts = A_TALK_TTS()
        self.stt = A_TALK_STT()
        
        # Load templates
        self._load_templates()
        
        # State
        self.is_awake = False
        self.wake_words = ["hey champ", "hi champ", "hey assistant", "hi assistant"]
        
        logger.info("🎤 A-TALK Voice Agent initialized")
    
    def _load_templates(self):
        """Load available form templates"""
        if not os.path.exists(self.templates_dir):
            logger.error(f"❌ Templates directory not found: {self.templates_dir}")
            return
        
        for filename in os.listdir(self.templates_dir):
            if filename.endswith('.json'):
                try:
                    with open(os.path.join(self.templates_dir, filename), 'r', encoding='utf-8') as f:
                        template_data = json.load(f)
                        
                        # Handle different template name fields
                        template_name = template_data.get('templateName') or template_data.get('name') or filename.replace('.json', '')
                        template_data['name'] = template_name  # Ensure consistent name field
                        
                        self.templates[template_name] = template_data
                        logger.info(f"✅ Loaded template: {template_name}")
                        
                except Exception as e:
                    logger.error(f"❌ Error loading template {filename}: {e}")
        
        logger.info(f"✅ Loaded {len(self.templates)} templates")
    
    def _listen_for_wake_word(self):
        """Listen for wake word"""
        try:
            logger.info("🔇 Listening for wake word...")
            
            for attempt in range(3):
                user_input = self.stt.listen(timeout=10.0, max_attempts=2)
                
                if user_input:
                    user_input_lower = user_input.lower().strip()
                    
                    # Check for wake-up words
                    for wake_word in self.wake_words:
                        if wake_word in user_input_lower:
                            self.is_awake = True
                            self.tts.speak("Hello! I'm A-TALK. What would you like to do? Fill out a form, or just chat?")
                            logger.info(f"✅ Wake-up word detected: {wake_word}")
                            return
                    
                    # Check for exit
                    if any(word in user_input_lower for word in ['goodbye', 'bye', 'exit', 'quit']):
                        self.tts.speak("Goodbye!")
                        return
                
                time.sleep(1)
            
            logger.info("ℹ️ No wake-up word detected")
            
        except Exception as e:
            logger.error(f"❌ Error listening for wake-up word: {e}")
    
    def _get_user_input(self) -> Optional[str]:
        """Get user input with confirmation"""
        try:
            self.tts.speak("Please speak your response.", show_in_terminal=False)
            
            # Try multiple times for better accuracy
            for attempt in range(3):
                user_input = self.stt.listen(timeout=20.0, max_attempts=2)
                
                if user_input:
                    # Show user input in terminal
                    print(f"👤 You: {user_input}")
                    
                    # Confirm what was heard
                    self.tts.speak(f"I heard: {user_input}. Is this correct?", show_in_terminal=False)
                    
                    # Wait for confirmation
                    confirm_input = self.stt.listen(timeout=10.0, max_attempts=2)
                    if confirm_input:
                        confirm_lower = confirm_input.lower()
                        if any(word in confirm_lower for word in ['yes', 'correct', 'right', 'okay', 'yeah', 'sure']):
                            return user_input
                        elif any(word in confirm_lower for word in ['no', 'wrong', 'incorrect', 'not']):
                            self.tts.speak("Please repeat your response.", show_in_terminal=False)
                            continue
                    
                    # If confirmation unclear, ask again
                    self.tts.speak("I didn't hear clearly. Please say yes or no.", show_in_terminal=False)
                    continue
                else:
                    # No input detected
                    if attempt < 2:
                        self.tts.speak("I didn't hear anything. Please try again.", show_in_terminal=False)
                    else:
                        self.tts.speak("I still didn't hear anything. Please speak louder or check your microphone.", show_in_terminal=False)
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Error getting user input: {e}")
            return None
    
    def _process_user_input(self, user_input: str):
        """Process user input"""
        if not user_input:
            return
        
        print(f"\n👤 Processing input: '{user_input}'")
        print(f"📊 Current state: Template={self.current_template.get('name', 'None') if self.current_template else 'None'}, Field={self.current_field_index}")
        
        # Check for sleep commands
        if any(word in user_input.lower() for word in ['go to sleep', 'sleep', 'stop listening', 'goodbye', 'bye']):
            self.is_awake = False
            self.tts.speak("Going to sleep. Say 'hey champ' to wake me up again.")
            return
        
        # Check for commands
        is_command, command_type = self.validator.is_command(user_input)
        if is_command:
            print(f"🔧 Command detected: {command_type}")
            self._handle_command(command_type)
            return
        
        # Handle form filling
        if self.current_template and self.current_field_index < len(self.current_template['fields']):
            current_field = self.current_template['fields'][self.current_field_index]
            field_name = current_field['field']
            field_type = current_field.get('dataType', 'String')
            header_text = current_field.get('headerText', field_name)
            
            print(f"📝 Processing field: {field_name} ({field_type})")
            
            # Check if this is a dropdown field
            validation_field_type = self.validator.determine_field_type(field_name, field_type)
            dropdown_options = self.validator.dropdown_options.get(validation_field_type, [])
            
            if dropdown_options:
                # Handle dropdown selection
                selected_option = None
                
                # First try to match by number
                try:
                    option_number = int(user_input.strip())
                    if 1 <= option_number <= len(dropdown_options):
                        selected_option = dropdown_options[option_number - 1]
                except ValueError:
                    # Not a number, try to match by natural language patterns
                    user_input_lower = user_input.lower().strip()
                    
                    # Convert word-based ordinals to numbers first
                    converted_input = self.validator._convert_word_ordinal_to_number(user_input_lower)
                    
                    # Check for natural language patterns like "the second one", "I'll choose the 5th", etc.
                    ordinal_patterns = [
                        r'the (\d+) one',
                        r'the (\d+) option',
                        r'the (\d+)',
                        r'(\d+) one',
                        r'(\d+) option',
                        r'(\d+)',
                        r'number (\d+)',
                        r'option (\d+)',
                        r'choose (\d+)',
                        r'select (\d+)',
                        r'pick (\d+)',
                        r'i\'ll choose (\d+)',
                        r'i\'ll select (\d+)',
                        r'i\'ll pick (\d+)',
                        r'i choose (\d+)',
                        r'i select (\d+)',
                        r'i pick (\d+)'
                    ]
                    
                    for pattern in ordinal_patterns:
                        match = re.search(pattern, converted_input)
                        if match:
                            try:
                                option_number = int(match.group(1))
                                if 1 <= option_number <= len(dropdown_options):
                                    selected_option = dropdown_options[option_number - 1]
                                    break
                            except ValueError:
                                continue
                    
                    # If no ordinal pattern matched, try to match by name
                    if not selected_option:
                        normalized_user_input = user_input_lower
                        if validation_field_type == 'blood_group':
                            normalized_user_input = self.validator._normalize_blood_group_name(user_input_lower)
                        
                        for option in dropdown_options:
                            if option.lower() == normalized_user_input.lower() or normalized_user_input.lower() in option.lower():
                                selected_option = option
                                break
                
                if selected_option:
                    # Save the selected option
                    self.form_data[field_name] = selected_option
                    
                    print(f"✅ Saved dropdown selection: {field_name} = '{selected_option}'")
                    
                    # Speak confirmation
                    self.tts.speak(f"Selected: {selected_option}")
                    
                    # Move to next field
                    self.current_field_index += 1
                    
                    if self.current_field_index < len(self.current_template['fields']):
                        # Add a small delay to ensure the confirmation is heard
                        time.sleep(0.5)
                        # Ask the next question
                        print(f"🔄 Moving to next field: {self.current_field_index}")
                        self._ask_current_question()
                    else:
                        # Add a small delay before finishing
                        time.sleep(0.5)
                        print("🏁 Form completed, finishing...")
                        self._finish_form()
                else:
                    # Invalid dropdown selection
                    error_msg = f"Invalid selection for {header_text}. Please choose a valid option number or name."
                    print(f"❌ {error_msg}")
                    self.tts.speak(error_msg)
                    # Re-ask the current question
                    time.sleep(0.5)
                    self._ask_current_question()
            else:
                # Regular field processing
                extracted_value = self.validator.extract_field_value(user_input, field_type.lower())
                
                if extracted_value and not extracted_value.startswith('COMMAND:'):
                    # Save the value
                    self.form_data[field_name] = extracted_value
                    
                    print(f"✅ Saved: {field_name} = '{extracted_value}'")
                    
                    # Speak confirmation
                    self.tts.speak(f"Saved as: {extracted_value}")
                    
                    # Move to next field
                    self.current_field_index += 1
                    
                    if self.current_field_index < len(self.current_template['fields']):
                        # Add a small delay to ensure the confirmation is heard
                        time.sleep(0.5)
                        # Ask the next question
                        print(f"🔄 Moving to next field: {self.current_field_index}")
                        self._ask_current_question()
                    else:
                        # Add a small delay before finishing
                        time.sleep(0.5)
                        print("🏁 Form completed, finishing...")
                        self._finish_form()
                else:
                    print(f"❌ Could not extract value from: '{user_input}'")
                    self.tts.speak("I couldn't understand that. Please try again.")
        else:
            # Handle general conversation
            self._handle_general_conversation(user_input)
    
    def _handle_command(self, command_type: str):
        """Handle user commands"""
        if command_type == 'skip':
            self.tts.speak("Skipping this question.")
            self.current_field_index += 1
            if self.current_field_index < len(self.current_template['fields']):
                time.sleep(0.5)
                self._ask_current_question()
            else:
                time.sleep(0.5)
                self._finish_form()
        
        elif command_type == 'back':
            if self.current_field_index > 0:
                self.current_field_index -= 1
                self.tts.speak("Going back to previous question.")
                time.sleep(0.5)
                self._ask_current_question()
            else:
                self.tts.speak("This is the first question.")
        
        elif command_type == 'repeat':
            self._ask_current_question()
        
        elif command_type == 'edit':
            if self.current_field_index > 0:
                self.current_field_index -= 1
                self.tts.speak("Editing previous answer.")
                time.sleep(0.5)
                self._ask_current_question()
            else:
                self.tts.speak("No previous answer to edit.")
        
        elif command_type == 'submit':
            self._finish_form()
        
        elif command_type == 'quit':
            self.tts.speak("Quitting form. Returning to main menu.")
            self.current_template = None
            self.current_field_index = 0
            self.form_data = {}
        
        elif command_type == 'move':
            self.tts.speak("Moving to template selection.")
            self.current_template = None
            self.current_field_index = 0
            self.form_data = {}
            time.sleep(0.5)
            self._select_template()
    
    def _handle_general_conversation(self, user_input: str):
        """Handle general conversation"""
        user_input_lower = user_input.lower()
        
        if any(word in user_input_lower for word in ['hello', 'hi', 'hey']):
            self.tts.speak("Hello! How can I help you today?")
        
        elif any(word in user_input_lower for word in ['form', 'fill', 'template']):
            self._select_template()
        
        elif any(word in user_input_lower for word in ['help', 'what can you do']):
            help_msg = "I can help you fill out forms. I understand natural language and can extract information from your speech. Would you like to start a form?"
            self.tts.speak(help_msg)
        
        else:
            self.tts.speak("I'm here to help you fill out forms. Would you like to start a form?")
    
    def _select_template(self):
        """Select a form template"""
        if not self.templates:
            self.tts.speak("No templates available.")
            return
        
        # Show template count and list in terminal
        template_names = list(self.templates.keys())
        self.tts.speak(f"You have {len(template_names)} available templates. Please choose one by saying the template number or name.")
        
        # Display templates in terminal
        print("\n📋 Available Templates:")
        for i, name in enumerate(template_names, 1):
            print(f"  {i}. {name}")
        
        template_input = self.stt.listen(timeout=15.0, max_attempts=2)
        if template_input:
            print(f"👤 You: {template_input}")
            
            # Clean the input - remove common punctuation and extra spaces
            cleaned_input = template_input.lower().strip()
            # Remove common punctuation that might interfere with number recognition
            cleaned_input = cleaned_input.replace('.', '').replace(',', '').replace('!', '').replace('?', '')
            
            # Try to match template
            for i, name in enumerate(template_names, 1):
                # Check for number match (including with punctuation)
                number_match = (
                    str(i) in cleaned_input or 
                    f"{i}st" in cleaned_input or
                    f"{i}nd" in cleaned_input or
                    f"{i}rd" in cleaned_input or
                    f"{i}th" in cleaned_input or
                    # Also check original input for exact number patterns
                    f"{i}." in template_input.lower() or
                    f"{i}," in template_input.lower() or
                    f"{i}!" in template_input.lower() or
                    f"{i}?" in template_input.lower()
                )
                
                # Check for name match
                name_match = name.lower() in cleaned_input or cleaned_input in name.lower()
                
                if number_match or name_match:
                    self.current_template = self.templates[name]
                    self.current_field_index = 0
                    self.form_data = {}
                    
                    self.tts.speak(f"Starting {name} form.")
                    self._ask_current_question()
                    return
            
            self.tts.speak("I couldn't find that template. Please try again.")
    
    def _ask_current_question(self):
        """Ask the current form question"""
        if not self.current_template or self.current_field_index >= len(self.current_template['fields']):
            return
        
        current_field = self.current_template['fields'][self.current_field_index]
        question = current_field.get('headerText', current_field.get('field', 'Unknown field'))
        field_type = current_field.get('dataType', 'String')
        field_name = current_field.get('field', 'unknown')
        
        # Determine if this is a dropdown field
        validation_field_type = self.validator.determine_field_type(field_name, field_type)
        dropdown_options = self.validator.dropdown_options.get(validation_field_type, [])
        
        if dropdown_options:
            # This is a dropdown field - present options like template selection
            spoken_text = f"Please select your {question.lower()}. You have {len(dropdown_options)} available options."
            
            # Display options in terminal only (not in speech)
            options_list_str = "\n".join([f"  {i+1}. {option}" for i, option in enumerate(dropdown_options)])
            terminal_display_text = (
                f"\n🤖 A-TALK: {spoken_text}\n"
                f"📋 Available Options:\n{options_list_str}\n"
                f"You can say the option number or the option name."
            )
            
            # Speak only the concise message
            self.tts.speak(spoken_text, show_in_terminal=False)
            print(terminal_display_text)
        else:
            # Create a more natural question for regular fields
            if field_type.lower() == 'number':
                question_text = f"Please provide your {question.lower()}. You can say the number."
            elif field_type.lower() == 'date':
                question_text = f"Please provide your {question.lower()}. You can say the date in format like 4/8/2025 or say today or tomorrow."
            elif field_type.lower() == 'time':
                question_text = f"Please provide your {question.lower()}. You can say the time like 9:30 AM or say morning, afternoon, or evening."
            else:
                question_text = f"Please provide your {question.lower()}."
            
            # Speak the question
            self.tts.speak(question_text)
            print(f"\n🤖 A-TALK: {question_text}")
        
        print(f"📝 Field: {current_field.get('field', 'unknown')} | Type: {field_type} | Dropdown: {bool(dropdown_options)}")
        if dropdown_options:
            print(f"📋 Dropdown options: {dropdown_options}")
    
    def _finish_form(self):
        """Finish the form and save results"""
        if not self.current_template:
            return
        
        # Save form data
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        template_name = self.current_template.get('name', 'Unknown_Template').replace(" ", "_")
        filename = f"json_outputs/{template_name}_{timestamp}.json"
        
        # Ensure output directory exists
        os.makedirs("json_outputs", exist_ok=True)
        
        # Save to file
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.form_data, f, indent=2, ensure_ascii=False)
            
            # Confirm completion
            completion_msg = f"Thank you for your cooperation! Your {template_name.replace('_', ' ')} form has been filled successfully and saved as JSON output. Would you like to fill another form or end the session?"
            self.tts.speak(completion_msg)
            
            # Reset form state
            self.current_template = None
            self.current_field_index = 0
            self.form_data = {}
            
        except Exception as e:
            logger.error(f"❌ Error saving form: {e}")
            self.tts.speak("I encountered an error saving your form. Please try again.")
    
    def start(self):
        """Start the A-TALK voice agent"""
        logger.info("🚀 Starting A-TALK Voice Agent...")
        
        # Welcome message
        welcome_msg = "Hello! I'm A-TALK. I'm now listening for wake-up words. Say 'hey champ' or 'hi champ' to start."
        self.tts.speak(welcome_msg)
        
        # Main interaction loop
        while True:
            try:
                # Listen for wake-up word if not awake
                if not self.is_awake:
                    self._listen_for_wake_word()
                    continue
                
                # Get user input when awake
                user_input = self._get_user_input()
                if not user_input:
                    continue
                
                # Process user input
                self._process_user_input(user_input)
                
            except KeyboardInterrupt:
                logger.info("👋 Goodbye!")
                break
            except Exception as e:
                logger.error(f"❌ Error in main loop: {e}")
                self.tts.speak("I encountered an error. Please try again.")

def main():
    """Main function to run the A-TALK voice agent"""
    print("🎤 A-TALK: Conversational Voice/Form Assistant")
    print("=" * 60)
    
    # Check dependencies
    if not VOSK_AVAILABLE:
        print("❌ Vosk is required but not available")
        print("Please install: pip install vosk")
        return
    
    if not PYTTSX3_AVAILABLE:
        print("❌ pyttsx3 is required but not available")
        print("Please install: pip install pyttsx3")
        return
    
    # Create and start agent
    agent = A_TALK_Agent()
    agent.start()

if __name__ == "__main__":
    main() 