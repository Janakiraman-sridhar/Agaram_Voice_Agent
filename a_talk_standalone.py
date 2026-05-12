#!/usr/bin/env python3
"""
A-TALK: Standalone Voice/Form Assistant Server
No Flask dependencies - uses Python built-in http.server
"""

import json
import os
import re
import time
import threading
from typing import Optional, Tuple, List
from datetime import datetime
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse
import socketserver
import ssl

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

class A_TALK_Validator:
    """Validates form inputs and recognizes commands"""
    
    def __init__(self):
        # Field extraction patterns - enhanced to handle punctuation and variations
        self.patterns = {
            'name': [
                r'\b(?:my name is|i am|i\'m|call me|this is|the name is|customer name is|patient name is)\s*([a-zA-Z\s]+?)(?:[.,]|$)',
                r'\b(?:name|customer|patient)\s+(?:is|of)\s*([a-zA-Z\s]+?)(?:[.,]|$)',
                r'^([a-zA-Z\s]+?)(?:[.,]|$)',  # Direct name input
                r'\b(?:it\'s|it is)\s*([a-zA-Z\s]+?)(?:[.,]|$)'
            ],
            'phone': [
                r'\b(?:my phone|my number|call me at|phone number|mobile|cell|contact)\s*(?:is|number|at)?\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',
                r'\b(?:phone|number|mobile)\s+(?:is|of)\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',
                r'^([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',  # Direct phone input
                r'\b(?:it\'s|it is)\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)'
            ],
            'email': [
                r'\b(?:my email|email address|email is|send to|mail)\s*(?:is|address)?\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
                r'\b(?:email|mail)\s+(?:is|of)\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
                r'^([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',  # Direct email input
                r'\b(?:it\'s|it is)\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})'
            ],
            'age': [
                r'\b(?:my age|i am|i\'m)\s*(?:is|years old)?\s*(\d+)\s*(?:years?|y\.?o\.?)?(?:[.,]|$)',
                r'\b(?:age|years)\s+(?:is|of)\s*(\d+)(?:[.,]|$)',
                r'^(\d+)\s*(?:years?|y\.?o\.?)?(?:[.,]|$)',  # Direct age input
                r'\b(?:it\'s|it is)\s*(\d+)(?:[.,]|$)'
            ],
            'blood_group': [
                r'\b(?:blood group|blood type|blood)\s+(?:is|of)?\s*([A-Z][+-]|[A-Z][A-Z][+-]|[A-Z][A-Z]|[A-Z])\b(?:[.,]|$)',
                r'\b(?:my blood|blood group|blood type)\s+(?:is|of)\s*([A-Z][+-]|[A-Z][A-Z][+-]|[A-Z][A-Z]|[A-Z])\b(?:[.,]|$)',
                r'^([A-Z][+-]|[A-Z][A-Z][+-]|[A-Z][A-Z]|[A-Z])\b(?:[.,]|$)',  # Direct blood group input
                r'\b(?:it\'s|it is)\s*([A-Z][+-]|[A-Z][A-Z][+-]|[A-Z][A-Z]|[A-Z])\b(?:[.,]|$)',
                r'\b(?:positive|negative)\b(?:[.,]|$)',  # Just positive/negative
                r'\b(?:a positive|a negative|b positive|b negative|ab positive|ab negative|o positive|o negative)\b(?:[.,]|$)'  # Full blood groups
            ],
            'allergies': [
                r'\b(?:allergies|allergic to|allergy)\s+(?:is|are|to)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my allergies|known allergies)\s+(?:is|are|to)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i am allergic|i\'m allergic)\s+(?:to)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct allergy input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no allergies|not allergic|no allergy)\b(?:[.,]|$)'  # No allergies
            ],
            'medications': [
                r'\b(?:medications|medicines|current medications|current medicines|taking)\s+(?:is|are|include)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my medications|my medicines)\s+(?:is|are|include)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i take|i\'m taking)\s+(?:medicine|medication)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct medication input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no medications|no medicines|not taking)\b(?:[.,]|$)'  # No medications
            ],
            'surgeries': [
                r'\b(?:surgeries|surgery|previous surgeries|previous surgery|operations|operation)\s+(?:is|are|include)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my surgeries|my surgery)\s+(?:is|are|include)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i had|i\'ve had)\s+(?:surgery|operation)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct surgery input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no surgeries|no surgery|no operations|no operation)\b(?:[.,]|$)'  # No surgeries
            ],
            'medical_history': [
                r'\b(?:medical history|family history|family medical|health history)\s+(?:is|includes)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my medical history|my family history)\s+(?:is|includes)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:family has|family had)\s+(?:history of)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct history input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no history|no medical history|no family history)\b(?:[.,]|$)'  # No history
            ],
            'lifestyle': [
                r'\b(?:lifestyle|habits|lifestyle habits|daily habits)\s+(?:is|are|include)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my lifestyle|my habits)\s+(?:is|are|include)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i exercise|i smoke|i drink|i eat)\s+(?:regularly|sometimes|never)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct lifestyle input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:sedentary|active|moderate|healthy|unhealthy)\b(?:[.,]|$)'  # Lifestyle types
            ],
            'date': [
                # Natural language formats
                r'\b(?:on|date|appointment|meeting|birthday|birth date|date of birth)\s+(?:is|for|at)?\s*(\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*,?\s*\d{4})(?:[.,]|$)',
                r'\b(?:date|appointment|birthday|birth date|date of birth)\s+(?:is|of)\s*(\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*,?\s*\d{4})(?:[.,]|$)',
                r'\b(?:my date|my birthday|my birth date)\s+(?:is|of)\s*(\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*,?\s*\d{4})(?:[.,]|$)',
                r'\b(?:it\'s|it is)\s*(\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*,?\s*\d{4})(?:[.,]|$)',
                # Standard formats
                r'\b(?:on|date|appointment|meeting)\s+(?:is|for|at)?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w+\s+\d{1,2},?\s+\d{4}|today|tomorrow|next\s+\w+)(?:[.,]|$)',
                r'\b(?:date|appointment)\s+(?:is|of)\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w+\s+\d{1,2},?\s+\d{4}|today|tomorrow|next\s+\w+)(?:[.,]|$)',
                r'^(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w+\s+\d{1,2},?\s+\d{4}|today|tomorrow|next\s+\w+)(?:[.,]|$)',  # Direct date input
                r'\b(?:it\'s|it is)\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w+\s+\d{1,2},?\s+\d{4}|today|tomorrow|next\s+\w+)(?:[.,]|$)',
                # Month day year format
                r'\b(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s+\d{1,2},?\s+\d{4}(?:[.,]|$)',
                # Day month year format
                r'\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*,?\s*\d{4}(?:[.,]|$)'
            ],
            'time': [
                # Natural language formats
                r'\b(?:at|time|when|appointment time)\s+(?:is|for)?\s*(\d{1,2}:\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.)|morning|afternoon|evening|night|noon|midnight)(?:[.,]|$)',
                r'\b(?:time|appointment|preferred time)\s+(?:is|of)\s*(\d{1,2}:\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.)|morning|afternoon|evening|night|noon|midnight)(?:[.,]|$)',
                r'\b(?:my time|my preferred time)\s+(?:is|of)\s*(\d{1,2}:\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.)|morning|afternoon|evening|night|noon|midnight)(?:[.,]|$)',
                r'\b(?:it\'s|it is)\s*(\d{1,2}:\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.)|morning|afternoon|evening|night|noon|midnight)(?:[.,]|$)',
                # Direct time input
                r'^(\d{1,2}:\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.)|morning|afternoon|evening|night|noon|midnight)(?:[.,]|$)',
                # Time periods
                r'\b(?:early morning|late morning|early afternoon|late afternoon|early evening|late evening|early night|late night)\b(?:[.,]|$)',
                # Specific times
                r'\b(?:around|about|approximately)\s+(\d{1,2}:\d{2}\s*(?:am|pm|a\.m\.|p\.m\.)?|\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.))(?:[.,]|$)'
            ],
            'lab_value': [
                r'\b(?:value|result|level|reading)\s+(?:is|of)?\s*(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l|units)?(?:[.,]|$)',
                r'\b(?:lab|test)\s+(?:value|result)\s+(?:is|of)\s*(\d+(?:\.\d+)?)(?:[.,]|$)',
                r'^(\d+(?:\.\d+)?)(?:[.,]|$)',  # Direct lab value input
                r'\b(?:it\'s|it is)\s*(\d+(?:\.\d+)?)(?:[.,]|$)'
            ],
            'number': [
                r'(\d+(?:\.\d+)?)',  # Matches integers and decimals
                r'(\d+)\s*degrees?',  # Matches "96 degrees"
                r'(\d+)\s*celsius',   # Matches "96 celsius"
                r'(\d+)\s*fahrenheit', # Matches "96 fahrenheit"
                r'(\d+)'
            ],
            # Enhanced laboratory-specific patterns
            'infection': [
                r'\b(?:infection|current infection|active infection)\s+(?:is|are|include)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my infection|current infections)\s+(?:is|are|include)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i have|i\'ve got|suffering from)\s+(?:infection|infections)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct infection input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no infection|no infections|not infected)\b(?:[.,]|$)'  # No infections
            ],
            'disease': [
                r'\b(?:disease|chronic disease|medical condition|health condition)\s+(?:is|are|include)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my disease|my condition|chronic diseases)\s+(?:is|are|include)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i have|i\'ve got|diagnosed with|suffering from)\s+(?:disease|condition)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct disease input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no disease|no condition|no chronic disease)\b(?:[.,]|$)'  # No diseases
            ],
            'preferred_time': [
                r'\b(?:preferred time|preference|favorite time|best time)\s+(?:is|for)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:my preference|my preferred time)\s+(?:is|for)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i prefer|i like|i would like)\s+(?:appointments at|to come at)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct preference input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:morning|afternoon|evening|night|any time|flexible|no preference)\b(?:[.,]|$)'  # Time preferences
            ],
            'emergency_contact': [
                r'\b(?:emergency contact|emergency person|emergency name)\s+(?:is|of)?\s*([a-zA-Z\s]+?)(?:[.,]|$)',
                r'\b(?:my emergency contact|emergency contact name)\s+(?:is|of)\s*([a-zA-Z\s]+?)(?:[.,]|$)',
                r'\b(?:contact person|person to call)\s+(?:is|of)\s*([a-zA-Z\s]+?)(?:[.,]|$)',
                r'^([a-zA-Z\s]+?)(?:[.,]|$)',  # Direct name input
                r'\b(?:it\'s|it is)\s*([a-zA-Z\s]+?)(?:[.,]|$)',
                r'\b(?:spouse|husband|wife|partner|parent|mother|father|child|son|daughter|sibling|brother|sister|friend)\b(?:[.,]|$)'  # Relationship types
            ],
            'emergency_phone': [
                r'\b(?:emergency phone|emergency number|emergency contact phone)\s+(?:is|number)?\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',
                r'\b(?:my emergency phone|emergency contact number)\s+(?:is|number)\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',
                r'\b(?:call|phone|number)\s+(?:at|is)\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',
                r'^([\d\s\+\-\(\)\.]+?)(?:[.,]|$)',  # Direct phone input
                r'\b(?:it\'s|it is)\s*([\d\s\+\-\(\)\.]+?)(?:[.,]|$)'
            ],
            # Laboratory-specific patterns
            'temperature': [
                r'\b(?:temperature|temp|fever)\s+(?:is|of)?\s*(\d+(?:\.\d+)?)\s*(?:degrees?|fahrenheit|f|celcius|c)?(?:[.,]|$)',
                r'\b(?:my temperature|body temperature)\s+(?:is|of)\s*(\d+(?:\.\d+)?)(?:[.,]|$)',
                r'^(\d+(?:\.\d+)?)\s*(?:degrees?|fahrenheit|f|celcius|c)?(?:[.,]|$)',  # Direct temperature input
                r'\b(?:it\'s|it is)\s*(\d+(?:\.\d+)?)\s*(?:degrees?|fahrenheit|f|celcius|c)?(?:[.,]|$)'
            ],
            'blood_pressure': [
                r'\b(?:blood pressure|bp|pressure)\s+(?:is|of)?\s*(\d+)\s*/\s*(\d+)(?:[.,]|$)',
                r'\b(?:my blood pressure|bp reading)\s+(?:is|of)\s*(\d+)\s*/\s*(\d+)(?:[.,]|$)',
                r'^(\d+)\s*/\s*(\d+)(?:[.,]|$)',  # Direct BP input
                r'\b(?:it\'s|it is)\s*(\d+)\s*/\s*(\d+)(?:[.,]|$)'
            ],
            'heart_rate': [
                r'\b(?:heart rate|pulse|bpm|beats per minute)\s+(?:is|of)?\s*(\d+)(?:[.,]|$)',
                r'\b(?:my heart rate|my pulse)\s+(?:is|of)\s*(\d+)(?:[.,]|$)',
                r'^(\d+)\s*(?:bpm|beats)?(?:[.,]|$)',  # Direct heart rate input
                r'\b(?:it\'s|it is)\s*(\d+)(?:[.,]|$)'
            ],
            'weight': [
                r'\b(?:weight|body weight)\s+(?:is|of)?\s*(\d+(?:\.\d+)?)\s*(?:kg|pounds?|lbs)?(?:[.,]|$)',
                r'\b(?:my weight|body weight)\s+(?:is|of)\s*(\d+(?:\.\d+)?)(?:[.,]|$)',
                r'^(\d+(?:\.\d+)?)\s*(?:kg|pounds?|lbs)?(?:[.,]|$)',  # Direct weight input
                r'\b(?:it\'s|it is)\s*(\d+(?:\.\d+)?)\s*(?:kg|pounds?|lbs)?(?:[.,]|$)'
            ],
            'height': [
                r'\b(?:height|body height)\s+(?:is|of)?\s*(\d+(?:\.\d+)?)\s*(?:cm|inches?|feet?|ft)?(?:[.,]|$)',
                r'\b(?:my height|body height)\s+(?:is|of)\s*(\d+(?:\.\d+)?)(?:[.,]|$)',
                r'^(\d+(?:\.\d+)?)\s*(?:cm|inches?|feet?|ft)?(?:[.,]|$)',  # Direct height input
                r'\b(?:it\'s|it is)\s*(\d+(?:\.\d+)?)\s*(?:cm|inches?|feet?|ft)?(?:[.,]|$)'
            ],
            'glucose': [
                r'\b(?:glucose|blood sugar|sugar level)\s+(?:is|of)?\s*(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l)?(?:[.,]|$)',
                r'\b(?:my glucose|blood sugar)\s+(?:is|of)\s*(\d+(?:\.\d+)?)(?:[.,]|$)',
                r'^(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l)?(?:[.,]|$)',  # Direct glucose input
                r'\b(?:it\'s|it is)\s*(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l)?(?:[.,]|$)'
            ],
            'cholesterol': [
                r'\b(?:cholesterol|total cholesterol)\s+(?:is|of)?\s*(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l)?(?:[.,]|$)',
                r'\b(?:my cholesterol|cholesterol level)\s+(?:is|of)\s*(\d+(?:\.\d+)?)(?:[.,]|$)',
                r'^(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l)?(?:[.,]|$)',  # Direct cholesterol input
                r'\b(?:it\'s|it is)\s*(\d+(?:\.\d+)?)\s*(?:mg/dl|mmol/l)?(?:[.,]|$)'
            ],
            'infection': [
                r'\b(?:infection|infected|bacterial|viral|fungal)\s+(?:is|with)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i have|i\'ve got|diagnosed with)\s+(?:an?)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct infection input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no infection|not infected|no bacterial|no viral|no fungal)\b(?:[.,]|$)'  # No infection
            ],
            'disease': [
                r'\b(?:disease|condition|diagnosis|diagnosed)\s+(?:is|with)?\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:i have|i\'ve got|suffering from)\s+(?:a|an)?\s*([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct disease input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:none|no disease|no condition|healthy|no diagnosis)\b(?:[.,]|$)'  # No disease
            ],
            'preferred_time': [
                r'\b(?:preferred time|prefer|favorite time|best time)\s+(?:is|at)?\s*(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)|morning|afternoon|evening|night)(?:[.,]|$)',
                r'\b(?:i prefer|i would prefer|i like)\s+(?:time)?\s*(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)|morning|afternoon|evening|night)(?:[.,]|$)',
                r'^(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)|morning|afternoon|evening|night)(?:[.,]|$)',  # Direct time input
                r'\b(?:it\'s|it is)\s*(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)|morning|afternoon|evening|night)(?:[.,]|$)'
            ],
            'relationship': [
                r'\b(?:relationship|relation)\s+(?:is|to|with)\s*(?:the\s+)?(?:patient|person)?\s*(?:is\s+)?([^.,]+?)(?:[.,]|$)',
                r'\b(?:my relationship|relationship with)\s+(?:the\s+)?(?:patient|person)?\s*(?:is\s+)?([^.,]+?)(?:[.,]|$)',
                r'\b(?:i am|i\'m)\s+(?:the\s+)?([^.,]+?)(?:[.,]|$)',
                r'^([^.,]+?)(?:[.,]|$)',  # Direct relationship input
                r'\b(?:it\'s|it is)\s*([^.,]+?)(?:[.,]|$)',
                r'\b(?:spouse|husband|wife|partner|parent|mother|father|child|son|daughter|sibling|brother|sister|friend|relative|cousin|aunt|uncle|grandparent|grandfather|grandmother)\b(?:[.,]|$)'
            ],
            'number': [
                r'(\d+(?:\.\d+)?)',  # Matches integers and decimals
                r'(\d+)\s*degrees?',  # Matches "96 degrees"
                r'(\d+)\s*celsius',   # Matches "96 celsius"
                r'(\d+)\s*fahrenheit', # Matches "96 fahrenheit"
                r'(\d+)'
            ]
        }
        
        # Command patterns - enhanced to handle natural language edit requests
        self.commands = {
            'skip': r'\b(?:skip|next|pass|move on)\b(?:[.,]|$)',
            'back': r'\b(?:go back|previous|back|last question)\b(?:[.,]|$)',
            'repeat': r'\b(?:repeat|say again|what was that|didn\'t hear)\b(?:[.,]|$)',
            'edit': r'\b(?:edit|change|modify|correct|fix)\b(?:[.,]|$)',
            'edit_request': r'\b(?:i would like to|i want to|can i|please|i need to)\s+(?:edit|change|modify|correct|fix)\s+(?:the\s+)?([^.,]+?)(?:[.,]|$)',
            'edit_spelling': r'\b(?:edit|change|correct|fix)\s+(?:the\s+)?(?:spelling|spell|name|word)\b(?:[.,]|$)',
            'edit_field': r'\b(?:edit|change|correct|fix)\s+(?:the\s+)?(?:name|phone|email|age|date|time|number|temperature|blood pressure|heart rate|weight|height|glucose|cholesterol|infection|disease|preferred time)\b(?:[.,]|$)',
            'edit_name': r'\b(?:edit|change|correct|fix)\s+(?:my\s+)?(?:name)\b(?:[.,]|$)',
            'spell_correction': r'\b(?:it\'s|it is)\s+(?:not|wrong)\s+([a-zA-Z\s]+)\s+(?:it\'s|it is)\s+([a-zA-Z\s]+)\b(?:[.,]|$)',
            'spell_letter': r'\b(?:spell|letter)\s+(?:it|the\s+word|the\s+name)\b(?:[.,]|$)',
            'submit': r'\b(?:submit|finish|done|complete|save)\b(?:[.,]|$)',
            'quit': r'\b(?:quit|exit|stop|end|goodbye|bye)\b(?:[.,]|$)',
            'move': r'\b(?:move to|go to|jump to)\s+(\d+)\b(?:[.,]|$)',
            'help': r'\b(?:help|what can i do|commands|options)\b(?:[.,]|$)',
            'another_value': r'\b(?:another value|different value|new value|provide another|give another)\b(?:[.,]|$)',
            'change_spelling': r'\b(?:change spelling|fix spelling|correct spelling|spell correction|letter by letter)\b(?:[.,]|$)',
            'list_options': r'\b(?:list options|show options|what are the options|available options|choices|drop down|dropdown)\b(?:[.,]|$)',
            'select_option': r'\b(?:select|choose|pick|option|number)\s+(\d+)\b(?:[.,]|$)',
            'yes_no': r'\b(?:yes|no|yep|nope|yeah|nah|sure|not really)\b(?:[.,]|$)',
            'multiple_choice': r'\b(?:a|b|c|d|e|f|g|h|i|j|k|l|m|n|o|p|q|r|s|t|u|v|w|x|y|z)\b(?:[.,]|$)'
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
            'service_used': ['Veteran', 'Active duty', 'Reserve', 'Not a veteran', 'Prefer not to say'],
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
            'health_priorities': ['Physical health', 'Mental health', 'Prevention', 'Treatment', 'Quality of life', 'Other']
        }
    
    def extract_field_value(self, text: str, field_type: str) -> Optional[str]:
        """Extract field value from natural language"""
        text = text.lower().strip()
        
        if field_type in self.patterns:
            for pattern in self.patterns[field_type]:
                match = re.search(pattern, text)
                if match:
                    # Always return the captured group (group 1) if it exists
                    if match.groups():
                        extracted = match.group(1).strip()
                        # Clean up the extracted value
                        extracted = re.sub(r'[.,!?]+$', '', extracted)  # Remove trailing punctuation
                        extracted = re.sub(r'\s+', ' ', extracted)  # Normalize spaces
                        return extracted
                    else:
                        # If no groups, return the entire match but clean it
                        extracted = match.group(0).strip()
                        extracted = re.sub(r'[.,!?]+$', '', extracted)
                        extracted = re.sub(r'\s+', ' ', extracted)
                        return extracted
        
        # If no pattern matches, return the cleaned input text
        cleaned_text = re.sub(r'[.,!?]+$', '', text)
        cleaned_text = re.sub(r'\s+', ' ', cleaned_text)
        return cleaned_text if cleaned_text else None
    
    def recognize_command(self, text: str) -> Tuple[Optional[str], Optional[str]]:
        """Recognize commands in text"""
        text = text.lower().strip()
        
        # Check for spelling correction pattern first
        spell_correction_match = re.search(self.commands['spell_correction'], text)
        if spell_correction_match:
            wrong_word = spell_correction_match.group(1).strip()
            correct_word = spell_correction_match.group(2).strip()
            return 'spell_correction', f"{wrong_word}|{correct_word}"
        
        # Check for natural language edit requests first
        edit_request_match = re.search(self.commands['edit_request'], text)
        if edit_request_match:
            field_name = edit_request_match.group(1).strip()
            return 'edit_request', field_name
        
        # Check for other commands
        for command, pattern in self.commands.items():
            if command in ['spell_correction', 'edit_request']:  # Skip as we already checked
                continue
            match = re.search(pattern, text)
            if match:
                if command == 'move' and match.groups():
                    return command, match.group(1)
                return command, None
        
        return None, None
    
    def validate_field(self, value: str, field_type: str) -> Tuple[bool, str]:
        """Validate field values"""
        if not value or not value.strip():
            return False, f"{field_type.title()} cannot be empty"
        
        # Clean up the value - remove trailing punctuation and extra spaces
        value = value.strip()
        value = re.sub(r'[.,!?]+$', '', value)  # Remove trailing punctuation
        value = re.sub(r'\s+', ' ', value)  # Normalize spaces
        
        # Map common field types to validation rules
        field_type = field_type.lower()
        
        if field_type in ['name', 'fullname', 'firstname', 'lastname', 'string']:
            if len(value) < 2:
                return False, "Name must be at least 2 characters long"
            if not re.match(r'^[a-zA-Z\s]+$', value):
                return False, "Name should only contain letters and spaces"
        
        elif field_type in ['doctor_name', 'doctor', 'physician']:
            if len(value) < 2:
                return False, "Doctor name must be at least 2 characters long"
            if not re.match(r'^[a-zA-Z\s]+$', value):
                return False, "Doctor name should only contain letters and spaces"
        
        elif field_type in ['phone', 'phonenumber', 'mobile', 'cell', 'contact', 'number']:
            # Convert word numbers and clean up
            value = self._convert_word_numbers(value)
            # Remove all non-digit characters
            digits_only = re.sub(r'\D', '', value)
            
            if len(digits_only) < 10:
                return False, "Phone number must be at least 10 digits"
            if len(digits_only) > 15:
                return False, "Phone number is too long"
            
            # Format the phone number nicely
            if len(digits_only) == 10:
                formatted = f"({digits_only[:3]}) {digits_only[3:6]}-{digits_only[6:]}"
            else:
                formatted = digits_only
            
            return True, formatted
        
        elif field_type in ['email', 'emailaddress', 'mail']:
            # Convert common spoken patterns
            value = value.lower()
            value = value.replace(' dot ', '.').replace(' at ', '@')
            value = value.replace(' underscore ', '_').replace(' dash ', '-')
            
            # Remove extra spaces
            value = re.sub(r'\s+', '', value)
            
            if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', value):
                return False, "Please provide a valid email address"
        
        elif field_type in ['blood_group', 'bloodgroup', 'blood_type', 'bloodtype']:
            # Normalize blood group input
            value = value.upper().strip()
            
            # Handle common variations
            if value in ['POSITIVE', 'NEGATIVE']:
                return False, "Please specify the blood group (e.g., A positive, B negative, etc.)"
            
            # Valid blood group patterns
            valid_patterns = [
                r'^[ABO][+-]$',  # A+, B-, O+, etc.
                r'^[ABO][ABO][+-]$',  # AB+, AB-, etc.
                r'^[ABO]\s*[+-]$',  # A +, B -, etc.
                r'^[ABO][ABO]\s*[+-]$',  # AB +, AB -, etc.
            ]
            
            for pattern in valid_patterns:
                if re.match(pattern, value):
                    # Format consistently
                    if ' ' in value:
                        value = value.replace(' ', '')
                    return True, value
            
            return False, "Please provide a valid blood group (e.g., A+, B-, AB+, O-)"
        
        elif field_type in ['allergies', 'allergy', 'allergic']:
            # Handle "none" responses
            if value.lower() in ['none', 'no allergies', 'not allergic', 'no allergy', 'n/a', 'na']:
                return True, "None"
            
            # Check for reasonable allergy input (not too short, not random words)
            if len(value) < 3:
                return False, "Please provide more details about your allergies"
            
            # Check for common allergy keywords
            allergy_keywords = ['peanuts', 'nuts', 'dairy', 'milk', 'eggs', 'shellfish', 'fish', 'wheat', 'soy', 'gluten', 'penicillin', 'aspirin', 'latex', 'dust', 'pollen', 'pet', 'cat', 'dog']
            has_allergy_keyword = any(keyword in value.lower() for keyword in allergy_keywords)
            
            if not has_allergy_keyword and len(value) < 10:
                return False, "Please specify what you are allergic to (e.g., peanuts, penicillin, dust)"
            
            return True, value
        
        elif field_type in ['medications', 'medicines', 'medication', 'medicine']:
            # Handle "none" responses
            if value.lower() in ['none', 'no medications', 'no medicines', 'not taking', 'n/a', 'na']:
                return True, "None"
            
            # Check for reasonable medication input
            if len(value) < 3:
                return False, "Please provide more details about your medications"
            
            # Check for common medication keywords
            med_keywords = ['aspirin', 'ibuprofen', 'paracetamol', 'acetaminophen', 'vitamin', 'insulin', 'metformin', 'atorvastatin', 'amlodipine', 'lisinopril', 'omeprazole', 'pills', 'tablets', 'capsules']
            has_med_keyword = any(keyword in value.lower() for keyword in med_keywords)
            
            if not has_med_keyword and len(value) < 10:
                return False, "Please specify what medications you are taking"
            
            return True, value
        
        elif field_type in ['surgeries', 'surgery', 'operations', 'operation']:
            # Handle "none" responses
            if value.lower() in ['none', 'no surgeries', 'no surgery', 'no operations', 'no operation', 'n/a', 'na']:
                return True, "None"
            
            # Check for reasonable surgery input
            if len(value) < 3:
                return False, "Please provide more details about your surgeries"
            
            # Check for common surgery keywords
            surgery_keywords = ['appendectomy', 'tonsillectomy', 'hernia', 'gallbladder', 'knee', 'hip', 'heart', 'brain', 'cataract', 'dental', 'wisdom', 'tonsils', 'appendix']
            has_surgery_keyword = any(keyword in value.lower() for keyword in surgery_keywords)
            
            if not has_surgery_keyword and len(value) < 10:
                return False, "Please specify what surgeries you have had"
            
            return True, value
        
        elif field_type in ['medical_history', 'family_history', 'family_medical', 'health_history']:
            # Handle "none" responses
            if value.lower() in ['none', 'no history', 'no medical history', 'no family history', 'n/a', 'na']:
                return True, "None"
            
            # Check for reasonable history input
            if len(value) < 3:
                return False, "Please provide more details about your medical history"
            
            # Check for common medical history keywords
            history_keywords = ['diabetes', 'heart', 'cancer', 'stroke', 'hypertension', 'high blood pressure', 'asthma', 'arthritis', 'depression', 'anxiety', 'thyroid', 'kidney', 'liver']
            has_history_keyword = any(keyword in value.lower() for keyword in history_keywords)
            
            if not has_history_keyword and len(value) < 10:
                return False, "Please specify what medical conditions run in your family"
            
            return True, value
        
        elif field_type in ['lifestyle', 'habits', 'lifestyle_habits']:
            # Handle common lifestyle responses
            if value.lower() in ['sedentary', 'active', 'moderate', 'healthy', 'unhealthy', 'exercise', 'smoking', 'drinking', 'diet']:
                return True, value
            
            # Check for reasonable lifestyle input
            if len(value) < 3:
                return False, "Please provide more details about your lifestyle"
            
            # Check for common lifestyle keywords
            lifestyle_keywords = ['exercise', 'workout', 'gym', 'running', 'walking', 'smoking', 'drinking', 'alcohol', 'diet', 'vegetarian', 'vegan', 'sedentary', 'active', 'healthy']
            has_lifestyle_keyword = any(keyword in value.lower() for keyword in lifestyle_keywords)
            
            if not has_lifestyle_keyword and len(value) < 10:
                return False, "Please describe your lifestyle habits (exercise, smoking, diet, etc.)"
            
            return True, value
        
        elif field_type in ['age', 'years']:
            try:
                age = int(value)
                if age < 1 or age > 120:
                    return False, "Age must be between 1 and 120 years"
                return True, str(age)
            except ValueError:
                return False, "Age must be a number"
        
        elif field_type in ['employeeid', 'emp_id', 'employee_id', 'id']:
            if len(value) < 3:
                return False, "Employee ID must be at least 3 characters"
            if not re.match(r'^[a-zA-Z0-9_-]+$', value):
                return False, "Employee ID should only contain letters, numbers, hyphens, and underscores"
        
        elif field_type in ['lab_value', 'labvalue', 'value', 'result']:
            try:
                num_value = float(value)
                if num_value < 0:
                    return False, "Lab value cannot be negative"
                if num_value > 1000:
                    return False, "Lab value seems too high, please check"
                return True, str(num_value)
            except ValueError:
                return False, "Lab value must be a number"
        
        elif field_type in ['date', 'appointment_date', 'meeting_date']:
            # Enhanced date validation with natural language support
            value = value.strip()
            
            # Handle common date formats
            if value.lower() in ['today', 'now']:
                from datetime import date
                return True, date.today().strftime('%m/%d/%Y')
            
            if value.lower() == 'tomorrow':
                from datetime import date, timedelta
                return True, (date.today() + timedelta(days=1)).strftime('%m/%d/%Y')
            
            # Handle natural language formats like "5th of September, 2003"
            natural_date_match = re.match(r'^(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s*,?\s*(\d{4})$', value.lower())
            if natural_date_match:
                try:
                    from datetime import datetime
                    day, month, year = natural_date_match.groups()
                    
                    # Convert month abbreviations to full names
                    month_map = {
                        'jan': 'january', 'feb': 'february', 'mar': 'march', 'apr': 'april',
                        'may': 'may', 'jun': 'june', 'jul': 'july', 'aug': 'august',
                        'sep': 'september', 'oct': 'october', 'nov': 'november', 'dec': 'december'
                    }
                    month = month_map.get(month, month)
                    
                    # Parse the date
                    date_obj = datetime.strptime(f"{day} {month} {year}", "%d %B %Y")
                    return True, date_obj.strftime('%m/%d/%Y')
                except ValueError:
                    return False, "Please provide a valid date (e.g., 5th of September, 2003 or 4/8/2025)"
            
            # Handle month day year format like "September 5, 2003"
            month_day_year_match = re.match(r'^(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\s+(\d{1,2}),?\s+(\d{4})$', value.lower())
            if month_day_year_match:
                try:
                    from datetime import datetime
                    month, day, year = month_day_year_match.groups()
                    
                    # Convert month abbreviations to full names
                    month_map = {
                        'jan': 'january', 'feb': 'february', 'mar': 'march', 'apr': 'april',
                        'may': 'may', 'jun': 'june', 'jul': 'july', 'aug': 'august',
                        'sep': 'september', 'oct': 'october', 'nov': 'november', 'dec': 'december'
                    }
                    month = month_map.get(month, month)
                    
                    # Parse the date
                    date_obj = datetime.strptime(f"{day} {month} {year}", "%d %B %Y")
                    return True, date_obj.strftime('%m/%d/%Y')
                except ValueError:
                    return False, "Please provide a valid date (e.g., September 5, 2003 or 4/8/2025)"
            
            # Validate MM/DD/YYYY format
            if re.match(r'^\d{1,2}/\d{1,2}/\d{2,4}$', value):
                try:
                    from datetime import datetime
                    # Parse the date to validate it
                    if len(value.split('/')[-1]) == 2:
                        # Convert 2-digit year to 4-digit
                        parts = value.split('/')
                        year = int(parts[2])
                        if year < 50:  # Assume 20xx for years < 50
                            year += 2000
                        elif year < 100:  # Assume 19xx for years 50-99
                            year += 1900
                        value = f"{parts[0]}/{parts[1]}/{year}"
                    
                    datetime.strptime(value, '%m/%d/%Y')
                    return True, value
                except ValueError:
                    return False, "Please provide a valid date (e.g., 5th of September, 2003 or 4/8/2025)"
            
            return False, "Please provide a valid date (e.g., 5th of September, 2003 or 4/8/2025)"
        
        elif field_type in ['time', 'appointment_time', 'meeting_time', 'preferred_time']:
            # Enhanced time validation
            value = value.strip()
            
            # Handle time periods
            if value.lower() in ['morning', 'am']:
                return True, "9:00 AM"
            elif value.lower() in ['afternoon']:
                return True, "2:00 PM"
            elif value.lower() in ['evening', 'pm']:
                return True, "6:00 PM"
            elif value.lower() in ['night']:
                return True, "8:00 PM"
            
            # Validate HH:MM AM/PM format
            time_patterns = [
                r'^(\d{1,2}):(\d{2})\s*(am|pm)$',  # 9:30 AM
                r'^(\d{1,2})\s*(am|pm)$',  # 9 AM
                r'^(\d{1,2}):(\d{2})$',  # 9:30 (assume AM)
            ]
            
            for pattern in time_patterns:
                match = re.match(pattern, value.lower())
                if match:
                    if len(match.groups()) == 3:  # HH:MM AM/PM
                        hour, minute, period = match.groups()
                        hour = int(hour)
                        minute = int(minute)
                    elif len(match.groups()) == 2 and ':' in value:  # HH:MM
                        hour, minute = match.groups()
                        hour = int(hour)
                        minute = int(minute)
                        period = 'am'
                    else:  # HH AM/PM
                        hour, period = match.groups()
                        hour = int(hour)
                        minute = 0
                    
                    # Validate hour and minute
                    if hour < 1 or hour > 12:
                        return False, "Hour must be between 1 and 12"
                    if minute < 0 or minute > 59:
                        return False, "Minute must be between 0 and 59"
                    
                    # Format consistently
                    formatted_time = f"{hour:02d}:{minute:02d} {period.upper()}"
                    return True, formatted_time
            
            return False, "Please provide a valid time (e.g., 9:30 AM, 2:00 PM)"
        
        # Laboratory-specific validations
        elif field_type in ['temperature', 'temp']:
            try:
                # Remove units and convert to float
                temp_value = re.sub(r'\s*(degrees?|fahrenheit|f|celcius|c)\s*', '', value.lower())
                temp_value = float(temp_value)
                
                # Validate temperature ranges
                if temp_value < 90 or temp_value > 110:  # Fahrenheit range
                    return False, "Temperature must be between 90 and 110 degrees Fahrenheit"
                
                return True, f"{temp_value:.1f}°F"
            except ValueError:
                return False, "Please provide a valid temperature (e.g., 98.6)"
        
        elif field_type in ['blood_pressure', 'bp']:
            # Validate blood pressure format (systolic/diastolic)
            bp_match = re.match(r'^(\d+)\s*/\s*(\d+)$', value)
            if bp_match:
                systolic = int(bp_match.group(1))
                diastolic = int(bp_match.group(2))
                
                if systolic < 70 or systolic > 200:
                    return False, "Systolic pressure must be between 70 and 200"
                if diastolic < 40 or diastolic > 130:
                    return False, "Diastolic pressure must be between 40 and 130"
                if systolic <= diastolic:
                    return False, "Systolic pressure must be higher than diastolic pressure"
                
                return True, f"{systolic}/{diastolic}"
            
            return False, "Please provide blood pressure in format systolic/diastolic (e.g., 120/80)"
        
        elif field_type in ['heart_rate', 'pulse', 'bpm']:
            try:
                # Remove units and convert to int
                hr_value = re.sub(r'\s*(bpm|beats?|per minute)\s*', '', value.lower())
                hr_value = int(hr_value)
                
                if hr_value < 40 or hr_value > 200:
                    return False, "Heart rate must be between 40 and 200 beats per minute"
                
                return True, f"{hr_value} BPM"
            except ValueError:
                return False, "Please provide a valid heart rate (e.g., 72)"
        
        elif field_type in ['weight']:
            try:
                # Remove units and convert to float
                weight_value = re.sub(r'\s*(kg|pounds?|lbs)\s*', '', value.lower())
                weight_value = float(weight_value)
                
                if weight_value < 10 or weight_value > 500:
                    return False, "Weight must be between 10 and 500 pounds"
                
                return True, f"{weight_value:.1f} lbs"
            except ValueError:
                return False, "Please provide a valid weight (e.g., 150)"
        
        elif field_type in ['height']:
            try:
                # Remove units and convert to float
                height_value = re.sub(r'\s*(cm|inches?|feet?|ft)\s*', '', value.lower())
                height_value = float(height_value)
                
                if height_value < 30 or height_value > 250:
                    return False, "Height must be between 30 and 250 inches"
                
                return True, f"{height_value:.1f} inches"
            except ValueError:
                return False, "Please provide a valid height (e.g., 70)"
        
        elif field_type in ['glucose', 'blood_sugar']:
            try:
                # Remove units and convert to float
                glucose_value = re.sub(r'\s*(mg/dl|mmol/l)\s*', '', value.lower())
                glucose_value = float(glucose_value)
                
                if glucose_value < 20 or glucose_value > 600:
                    return False, "Glucose level must be between 20 and 600 mg/dL"
                
                return True, f"{glucose_value:.1f} mg/dL"
            except ValueError:
                return False, "Please provide a valid glucose level (e.g., 120)"
        
        elif field_type in ['cholesterol']:
            try:
                # Remove units and convert to float
                chol_value = re.sub(r'\s*(mg/dl|mmol/l)\s*', '', value.lower())
                chol_value = float(chol_value)
                
                if chol_value < 50 or chol_value > 500:
                    return False, "Cholesterol level must be between 50 and 500 mg/dL"
                
                return True, f"{chol_value:.1f} mg/dL"
            except ValueError:
                return False, "Please provide a valid cholesterol level (e.g., 200)"
        
        elif field_type in ['infection']:
            # Handle "none" responses
            if value.lower() in ['none', 'no infection', 'not infected', 'no bacterial', 'no viral', 'no fungal', 'n/a', 'na']:
                return True, "None"
            
            # Check for reasonable infection input
            if len(value) < 3:
                return False, "Please provide more details about the infection"
            
            # Check for common infection keywords
            infection_keywords = ['bacterial', 'viral', 'fungal', 'uti', 'pneumonia', 'bronchitis', 'sinus', 'ear', 'throat', 'skin', 'wound', 'respiratory', 'urinary', 'gastrointestinal']
            has_infection_keyword = any(keyword in value.lower() for keyword in infection_keywords)
            
            if not has_infection_keyword and len(value) < 10:
                return False, "Please specify the type of infection (e.g., bacterial, viral, UTI)"
            
            return True, value
        
        elif field_type in ['disease', 'condition']:
            # Handle "none" responses
            if value.lower() in ['none', 'no disease', 'no condition', 'healthy', 'no diagnosis', 'n/a', 'na']:
                return True, "None"
            
            # Check for reasonable disease input
            if len(value) < 3:
                return False, "Please provide more details about the disease or condition"
            
            # Check for common disease keywords
            disease_keywords = ['diabetes', 'hypertension', 'asthma', 'arthritis', 'depression', 'anxiety', 'thyroid', 'kidney', 'liver', 'heart', 'cancer', 'stroke', 'copd', 'ibd', 'celiac']
            has_disease_keyword = any(keyword in value.lower() for keyword in disease_keywords)
            
            if not has_disease_keyword and len(value) < 10:
                return False, "Please specify the disease or condition (e.g., diabetes, hypertension)"
            
            return True, value
        
        # Dropdown field validations
        elif field_type in ['gender']:
            options = self.dropdown_options.get('gender', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['marital_status']:
            options = self.dropdown_options.get('marital_status', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['education_level']:
            options = self.dropdown_options.get('education_level', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['employment_status']:
            options = self.dropdown_options.get('employment_status', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['income_level']:
            options = self.dropdown_options.get('income_level', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['smoking_status']:
            options = self.dropdown_options.get('smoking_status', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['alcohol_consumption']:
            options = self.dropdown_options.get('alcohol_consumption', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['exercise_frequency']:
            options = self.dropdown_options.get('exercise_frequency', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['diet_type']:
            options = self.dropdown_options.get('diet_type', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['sleep_quality', 'stress_level', 'pain_level', 'urgency_level']:
            # Handle quality/level fields
            if field_type == 'sleep_quality':
                options = self.dropdown_options.get('sleep_quality', [])
            elif field_type == 'stress_level':
                options = self.dropdown_options.get('stress_level', [])
            elif field_type == 'pain_level':
                options = self.dropdown_options.get('pain_level', [])
            elif field_type == 'urgency_level':
                options = self.dropdown_options.get('urgency_level', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['appointment_type', 'payment_method', 'language_preference', 'contact_preference']:
            # Handle preference/type fields
            if field_type == 'appointment_type':
                options = self.dropdown_options.get('appointment_type', [])
            elif field_type == 'payment_method':
                options = self.dropdown_options.get('payment_method', [])
            elif field_type == 'language_preference':
                options = self.dropdown_options.get('language_preference', [])
            elif field_type == 'contact_preference':
                options = self.dropdown_options.get('contact_preference', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        # Complex data type validations
        elif field_type in ['address']:
            # Address validation
            if len(value) < 10:
                return False, "Please provide a complete address"
            
            # Check for address components
            address_components = ['street', 'avenue', 'road', 'drive', 'lane', 'place', 'court', 'way', 'boulevard']
            has_address_component = any(component in value.lower() for component in address_components)
            
            if not has_address_component and len(value) < 15:
                return False, "Please provide a valid street address"
            
            return True, value
        
        elif field_type in ['emergency_contact']:
            # Emergency contact validation
            if len(value) < 2:
                return False, "Emergency contact name must be at least 2 characters"
            
            if not re.match(r'^[a-zA-Z\s]+$', value):
                return False, "Emergency contact name should only contain letters and spaces"
            
            return True, value
        
        elif field_type in ['emergency_contact_relationship']:
            options = self.dropdown_options.get('emergency_contact_relationship', [])
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['allergy_severity', 'medication_frequency', 'surgery_type', 'recovery_status']:
            # Handle medical-specific dropdowns
            if field_type == 'allergy_severity':
                options = self.dropdown_options.get('allergy_severity', [])
            elif field_type == 'medication_frequency':
                options = self.dropdown_options.get('medication_frequency', [])
            elif field_type == 'surgery_type':
                options = self.dropdown_options.get('surgery_type', [])
            elif field_type == 'recovery_status':
                options = self.dropdown_options.get('recovery_status', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['family_history_relationship', 'symptom_duration', 'symptom_frequency']:
            # Handle family history and symptom fields
            if field_type == 'family_history_relationship':
                options = self.dropdown_options.get('family_history_relationship', [])
            elif field_type == 'symptom_duration':
                options = self.dropdown_options.get('symptom_duration', [])
            elif field_type == 'symptom_frequency':
                options = self.dropdown_options.get('symptom_frequency', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['medication_compliance', 'side_effects', 'treatment_effectiveness']:
            # Handle medication and treatment fields
            if field_type == 'medication_compliance':
                options = self.dropdown_options.get('medication_compliance', [])
            elif field_type == 'side_effects':
                options = self.dropdown_options.get('side_effects', [])
            elif field_type == 'treatment_effectiveness':
                options = self.dropdown_options.get('treatment_effectiveness', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['quality_of_life', 'mobility_level', 'cognitive_function', 'emotional_wellbeing']:
            # Handle quality assessment fields
            if field_type == 'quality_of_life':
                options = self.dropdown_options.get('quality_of_life', [])
            elif field_type == 'mobility_level':
                options = self.dropdown_options.get('mobility_level', [])
            elif field_type == 'cognitive_function':
                options = self.dropdown_options.get('cognitive_function', [])
            elif field_type == 'emotional_wellbeing':
                options = self.dropdown_options.get('emotional_wellbeing', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['social_support', 'financial_stress', 'access_to_care', 'health_literacy']:
            # Handle social and access fields
            if field_type == 'social_support':
                options = self.dropdown_options.get('social_support', [])
            elif field_type == 'financial_stress':
                options = self.dropdown_options.get('financial_stress', [])
            elif field_type == 'access_to_care':
                options = self.dropdown_options.get('access_to_care', [])
            elif field_type == 'health_literacy':
                options = self.dropdown_options.get('health_literacy', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['technology_comfort', 'preferred_communication', 'cultural_background', 'religious_preference']:
            # Handle personal preference fields
            if field_type == 'technology_comfort':
                options = self.dropdown_options.get('technology_comfort', [])
            elif field_type == 'preferred_communication':
                options = self.dropdown_options.get('preferred_communication', [])
            elif field_type == 'cultural_background':
                options = self.dropdown_options.get('cultural_background', [])
            elif field_type == 'religious_preference':
                options = self.dropdown_options.get('religious_preference', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['sexual_orientation', 'disability_status', 'veteran_status', 'insurance_type']:
            # Handle demographic fields
            if field_type == 'sexual_orientation':
                options = self.dropdown_options.get('sexual_orientation', [])
            elif field_type == 'disability_status':
                options = self.dropdown_options.get('disability_status', [])
            elif field_type == 'veteran_status':
                options = self.dropdown_options.get('veteran_status', [])
            elif field_type == 'insurance_type':
                options = self.dropdown_options.get('insurance_type', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['primary_care_provider', 'specialist_care', 'emergency_room_visits', 'hospitalizations']:
            # Handle healthcare access fields
            if field_type == 'primary_care_provider':
                options = self.dropdown_options.get('primary_care_provider', [])
            elif field_type == 'specialist_care':
                options = self.dropdown_options.get('specialist_care', [])
            elif field_type == 'emergency_room_visits':
                options = self.dropdown_options.get('emergency_room_visits', [])
            elif field_type == 'hospitalizations':
                options = self.dropdown_options.get('hospitalizations', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['medication_count', 'supplement_use', 'alternative_medicine', 'mental_health_history']:
            # Handle medication and health history fields
            if field_type == 'medication_count':
                options = self.dropdown_options.get('medication_count', [])
            elif field_type == 'supplement_use':
                options = self.dropdown_options.get('supplement_use', [])
            elif field_type == 'alternative_medicine':
                options = self.dropdown_options.get('alternative_medicine', [])
            elif field_type == 'mental_health_history':
                options = self.dropdown_options.get('mental_health_history', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['substance_use', 'domestic_violence', 'housing_status', 'transportation']:
            # Handle social determinants fields
            if field_type == 'substance_use':
                options = self.dropdown_options.get('substance_use', [])
            elif field_type == 'domestic_violence':
                options = self.dropdown_options.get('domestic_violence', [])
            elif field_type == 'housing_status':
                options = self.dropdown_options.get('housing_status', [])
            elif field_type == 'transportation':
                options = self.dropdown_options.get('transportation', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['food_security', 'health_goals', 'barriers_to_care', 'health_priorities']:
            # Handle health and social fields
            if field_type == 'food_security':
                options = self.dropdown_options.get('food_security', [])
            elif field_type == 'health_goals':
                options = self.dropdown_options.get('health_goals', [])
            elif field_type == 'barriers_to_care':
                options = self.dropdown_options.get('barriers_to_care', [])
            elif field_type == 'health_priorities':
                options = self.dropdown_options.get('health_priorities', [])
            
            if value.lower() in [opt.lower() for opt in options]:
                return True, value.title()
            return False, f"Please select from: {', '.join(options)}"
        
        elif field_type in ['preferred_time']:
            # Handle preferred time validation
            if value.lower() in ['morning', 'afternoon', 'evening', 'night', 'any time', 'flexible', 'no preference', 'early morning', 'late morning', 'early afternoon', 'late afternoon', 'early evening', 'late evening']:
                return True, value.title()
            
            # Check for specific time formats
            time_patterns = [
                r'^(\d{1,2}):(\d{2})\s*(am|pm)$',  # 9:30 AM
                r'^(\d{1,2})\s*(am|pm)$',  # 9 AM
                r'^(\d{1,2}):(\d{2})$',  # 9:30 (assume AM)
            ]
            
            for pattern in time_patterns:
                if re.match(pattern, value.lower()):
                    return True, value.title()
            
            return False, "Please provide a valid time preference (e.g., morning, 9:30 AM, or any time)"
        
        elif field_type in ['emergency_contact']:
            # Handle emergency contact name validation
            if len(value) < 2:
                return False, "Emergency contact name must be at least 2 characters long"
            if not re.match(r'^[a-zA-Z\s]+$', value):
                return False, "Emergency contact name should only contain letters and spaces"
            
            # Check for relationship keywords
            relationship_keywords = ['spouse', 'husband', 'wife', 'partner', 'parent', 'mother', 'father', 'child', 'son', 'daughter', 'sibling', 'brother', 'sister', 'friend']
            has_relationship = any(keyword in value.lower() for keyword in relationship_keywords)
            
            if has_relationship and len(value) < 10:
                return False, "Please provide the full name of your emergency contact"
            
            return True, value.title()
        
        elif field_type in ['emergency_phone']:
            # Handle emergency phone validation (similar to regular phone)
            value = self._convert_word_numbers(value)
            digits_only = re.sub(r'\D', '', value)
            
            if len(digits_only) < 10:
                return False, "Emergency phone number must be at least 10 digits"
            if len(digits_only) > 15:
                return False, "Emergency phone number is too long"
            
            # Format the phone number nicely
            if len(digits_only) == 10:
                formatted = f"({digits_only[:3]}) {digits_only[3:6]}-{digits_only[6:]}"
            else:
                formatted = digits_only
            
            return True, formatted
        
        # Default validation for other field types - ALL FIELDS ARE MANDATORY
        if len(value) < 1:
            return False, f"{field_type.title()} cannot be empty - this field is mandatory"
        
        return True, value
    
    def _convert_word_numbers(self, text: str) -> str:
        """Convert word numbers to digits"""
        word_to_num = {
            'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
            'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
            'oh': '0', 'o': '0', 'double': '', 'triple': ''
        }
        
        # Convert word numbers
        for word, num in word_to_num.items():
            text = text.replace(word, num)
        
        # Handle double/triple patterns
        text = re.sub(r'(\d)\1', r'\1\1', text)  # Handle "double 5" -> "55"
        text = re.sub(r'(\d)\1\1', r'\1\1\1', text)  # Handle "triple 5" -> "555"
        
        return text
    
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

class A_TALK_Session:
    """A-TALK session management"""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.templates = {}
        self.current_template = None
        self.current_field_index = 0
        self.form_data = {}
        self.is_awake = False
        self.is_listening = False
        self.wake_words = ["hey champ", "hi champ", "hey assistant", "hi assistant"]
        self.validator = A_TALK_Validator()
        self.conversation_state = "waiting_for_wake"
        
        # Edit state management
        self.edit_mode = False
        self.edit_field_name = None
        self.edit_type = None  # 'spelling', 'field', 'general'
        self.spelling_mode = False
        self.current_spelling = ""

        self._load_templates()

    def _load_templates(self):
        """Load available form templates"""
        templates_dir = "sample_templates"
        if os.path.exists(templates_dir):
            for filename in os.listdir(templates_dir):
                if filename.endswith('.json'):
                    try:
                        with open(os.path.join(templates_dir, filename), 'r') as f:
                            template_data = json.load(f)
                            template_name = template_data.get('name', filename.replace('.json', ''))
                            self.templates[template_name] = template_data
                    except Exception as e:
                        logger.error(f"Error loading template {filename}: {e}")
        
        logger.info(f"✅ Loaded {len(self.templates)} templates for session {self.session_id}")

    def process_input(self, user_input: str) -> dict:
        """Process user input based on current conversation state"""
        user_input = user_input.strip()
        
        # Check for wake words
        if self.conversation_state == "waiting_for_wake":
            user_input_lower = user_input.lower()
            wake_word_detected = False
            
            # Check for exact wake words
            for wake_word in self.wake_words:
                if wake_word in user_input_lower:
                    wake_word_detected = True
                    break
            
            # Check for variations
            if not wake_word_detected:
                wake_variations = [
                    "hello champ", "hello assistant", "hi champ", "hi assistant",
                    "hey champ", "hey assistant", "good morning champ", "good afternoon champ",
                    "wake up", "start", "begin", "activate"
                ]
                for variation in wake_variations:
                    if variation in user_input_lower:
                        wake_word_detected = True
                        break
            
            if wake_word_detected:
                self.is_awake = True
                self.conversation_state = "choosing_action"
                return {
                    "type": "wake",
                    "message": "Hello! I'm A-TALK. What would you like to do? Fill out a form, or just chat?",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            else:
                return {
                    "type": "waiting",
                    "message": "I'm listening for wake-up words. Say 'hey champ' or 'hi champ' to start.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        # Check for sleep command
        sleep_commands = [
            "go to sleep", "sleep", "goodbye", "bye", "quit", "stop", "end", 
            "end the session", "end session", "close session", "exit", "exit session",
            "finish", "done", "that's all", "that is all", "complete", "terminate",
            "end the session", "finish session", "close", "terminate session"
        ]
        if user_input.lower() in sleep_commands:
            self.is_awake = False
            self.conversation_state = "waiting_for_wake"
            self.is_listening = False
            return {
                "type": "sleep",
                "message": "Goodbye! I'm going to sleep. Say 'hey champ' to wake me up again.",
                "conversation_state": self.conversation_state,
                "is_listening": False
            }
        
        # Handle commands (but skip if we're in form filling mode and it might be a dropdown selection)
        if self.conversation_state != "filling_form":
            command, param = self.validator.recognize_command(user_input)
            if command:
                return self._handle_command(command, param, user_input)
        else:
            # In form filling mode, only handle specific commands that aren't dropdown selections
            command, param = self.validator.recognize_command(user_input)
            if command and command not in ['select_option', 'multiple_choice']:
                return self._handle_command(command, param, user_input)
        
        # Handle based on conversation state
        if self.conversation_state == "choosing_action":
            return self._handle_action_selection(user_input)
        elif self.conversation_state == "selecting_template":
            return self._select_template(user_input)
        elif self.conversation_state == "filling_form":
            return self._handle_form_input(user_input)
        elif self.conversation_state == "general_chat":
            return self._handle_general_conversation(user_input)
        
        return {
            "type": "error",
            "message": "I'm not sure what to do. Please say 'hey champ' to start over.",
            "conversation_state": self.conversation_state,
            "is_listening": True
        }

    def _handle_action_selection(self, user_input: str) -> dict:
        """Handle user's choice of action"""
        if "form" in user_input.lower() or "fill" in user_input.lower():
            self.conversation_state = "selecting_template"
            return self._select_template()
        elif "chat" in user_input.lower() or "talk" in user_input.lower():
            self.conversation_state = "general_chat"
            return {
                "type": "general_chat",
                "message": "Great! Let's chat. What would you like to talk about?",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        else:
            return {
                "type": "clarification",
                "message": "I didn't understand. Please say 'fill out a form' or 'just chat'.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }

    def _handle_command(self, command_type: str, param: Optional[str] = None, user_input: str = "") -> dict:
        """Handle user commands"""
        if command_type == "skip":
            if self.conversation_state == "filling_form":
                self.current_field_index += 1
                if self.current_field_index >= len(self.current_template['fields']):
                    return self._finish_form()
                return self._ask_current_question()
            else:
                return {
                    "type": "error",
                    "message": "Nothing to skip right now.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        elif command_type == "back":
            if self.conversation_state == "filling_form" and self.current_field_index > 0:
                self.current_field_index -= 1
                return self._ask_current_question()
            else:
                return {
                    "type": "error",
                    "message": "Can't go back further.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        elif command_type == "repeat":
            if self.conversation_state == "filling_form":
                return self._ask_current_question()
            else:
                return {
                    "type": "error",
                    "message": "Nothing to repeat.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        elif command_type == "edit":
            if self.conversation_state == "filling_form":
                # Check if we're currently on a field that has been filled
                current_field = self.current_template['fields'][self.current_field_index]
                field_name = current_field.get('field', 'unknown')
                
                # If current field is not filled, check previous fields
                if field_name not in self.form_data:
                    # Look for the most recently filled field
                    for i in range(self.current_field_index - 1, -1, -1):
                        prev_field = self.current_template['fields'][i]
                        prev_field_name = prev_field.get('field', 'unknown')
                        if prev_field_name in self.form_data:
                            self.current_field_index = i
                            field_name = prev_field_name
                            break
                
                if field_name in self.form_data:
                    self.edit_mode = True
                    self.edit_field_name = field_name
                    self.edit_type = 'general'
                    current_value = self.form_data[field_name]
                    field_header = next((f.get('headerText', f.get('field', 'unknown')) for f in self.current_template['fields'] if f.get('field') == field_name), field_name)
                    return {
                        "type": "edit",
                        "message": f"Okay, let's edit {field_header}. Current value is '{current_value}'. What's the new value?",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            return {
                "type": "error",
                "message": "Nothing to edit right now.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "edit_name":
            if self.conversation_state == "filling_form":
                # Find the name field in the form
                for i, field in enumerate(self.current_template['fields']):
                    field_name = field.get('field', 'unknown')
                    field_type = field.get('dataType', 'String').lower()
                    if 'name' in field_name.lower() or field_type in ['name', 'string']:
                        if field_name in self.form_data:
                            self.current_field_index = i
                            self.edit_mode = True
                            self.edit_field_name = field_name
                            self.edit_type = 'general'
                            current_value = self.form_data[field_name]
                            field_header = field.get('headerText', field_name)
                            return {
                                "type": "edit",
                                "message": f"Okay, let's edit the {field_header}. Current value is '{current_value}'. What's the new name?",
                                "conversation_state": self.conversation_state,
                                "is_listening": True
                            }
                return {
                    "type": "error",
                    "message": "No name field found to edit.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            return {
                "type": "error",
                "message": "Nothing to edit right now.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "edit_spelling":
            if self.conversation_state == "filling_form":
                current_field = self.current_template['fields'][self.current_field_index]
                field_name = current_field.get('field', 'unknown')
                if field_name in self.form_data:
                    self.edit_mode = True
                    self.edit_field_name = field_name
                    self.edit_type = 'spelling'
                    self.spelling_mode = True
                    current_value = self.form_data[field_name]
                    return {
                        "type": "edit_spelling",
                        "message": f"Let's fix the spelling of {field_name}. Current value is '{current_value}'. You can spell it letter by letter or say 'it's not X, it's Y'. What would you like to do?",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            return {
                "type": "error",
                "message": "Nothing to edit right now.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "edit_field":
            if self.conversation_state == "filling_form":
                # Extract field name from command
                field_match = re.search(r'\b(?:edit|change|correct|fix)\s+(?:the\s+)?(name|phone|email|age|date|time|number|temperature|blood pressure|heart rate|weight|height|glucose|cholesterol|infection|disease|preferred time)\b', user_input.lower())
                if field_match:
                    field_type = field_match.group(1)
                    # Find the field with this type
                    for i, field in enumerate(self.current_template['fields']):
                        if field.get('dataType', '').lower() == field_type or field.get('field', '').lower() == field_type:
                            self.current_field_index = i
                            field_name = field.get('field', 'unknown')
                            if field_name in self.form_data:
                                self.edit_mode = True
                                self.edit_field_name = field_name
                                self.edit_type = 'field'
                                current_value = self.form_data[field_name]
                                return {
                                    "type": "edit_field",
                                    "message": f"Let's edit the {field_type}. Current value is '{current_value}'. What's the new value?",
                                    "conversation_state": self.conversation_state,
                                    "is_listening": True
                                }
                return {
                    "type": "error",
                    "message": "Field not found or not filled yet.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            return {
                "type": "error",
                "message": "Nothing to edit right now.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "spell_correction":
            if self.edit_mode and self.edit_type == 'spelling':
                wrong_word, correct_word = param.split('|')
                # Apply the correction
                current_value = self.form_data[self.edit_field_name]
                corrected_value = current_value.replace(wrong_word, correct_word)
                self.form_data[self.edit_field_name] = corrected_value
                self.edit_mode = False
                self.edit_field_name = None
                self.edit_type = None
                self.spelling_mode = False
                return {
                    "type": "spell_corrected",
                    "message": f"Corrected! The {self.edit_field_name} is now '{corrected_value}'. Is this correct?",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            return {
                "type": "error",
                "message": "No spelling correction in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "spell_letter":
            if self.edit_mode and self.edit_type == 'spelling':
                self.spelling_mode = True
                return {
                    "type": "spell_letter",
                    "message": f"Please spell the {self.edit_field_name} letter by letter. Say each letter clearly.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            return {
                "type": "error",
                "message": "No spelling correction in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "submit":
            if self.conversation_state == "filling_form":
                return self._finish_form()
            else:
                return {
                    "type": "error",
                    "message": "No form to submit.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        elif command_type == "quit":
            self.is_awake = False
            self.conversation_state = "waiting_for_wake"
            self.is_listening = False
            return {
                "type": "quit",
                "message": "Goodbye! Say 'hey champ' to start again.",
                "conversation_state": self.conversation_state,
                "is_listening": False
            }
        
        elif command_type == "move" and param:
            try:
                target_index = int(param) - 1
                if self.conversation_state == "filling_form" and 0 <= target_index < len(self.current_template['fields']):
                    self.current_field_index = target_index
                    return self._ask_current_question()
                else:
                    return {
                        "type": "error",
                        "message": f"Invalid field number. Please choose between 1 and {len(self.current_template['fields'])}.",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            except ValueError:
                return {
                    "type": "error",
                    "message": "Please specify a valid field number.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        elif command_type == "help":
            help_text = "Available commands: skip, go back, repeat, edit, submit, quit, move to [number], help"
            return {
                "type": "help",
                "message": help_text,
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "edit_request":
            if self.conversation_state == "filling_form":
                # Extract the field name from the request
                field_name = param.strip() if param else ""
                
                # Find the field in the template
                target_field = None
                target_field_index = -1
                
                for i, field in enumerate(self.current_template['fields']):
                    field_header = field.get('headerText', field.get('field', '')).lower()
                    field_field = field.get('field', '').lower()
                    
                    # Check if the requested field matches
                    if (field_name in field_header or 
                        field_name in field_field or 
                        field_header in field_name or 
                        field_field in field_name):
                        target_field = field
                        target_field_index = i
                        break
                
                if target_field and target_field.get('field') in self.form_data:
                    self.current_field_index = target_field_index
                    self.edit_mode = True
                    self.edit_field_name = target_field.get('field')
                    self.edit_type = 'request'
                    current_value = self.form_data[self.edit_field_name]
                    field_header = target_field.get('headerText', target_field.get('field'))
                    
                    return {
                        "type": "edit_request",
                        "message": f"I found the {field_header} field. Current value is '{current_value}'. Would you like to provide another value or change the spelling?",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
                else:
                    # List available fields for editing
                    filled_fields = []
                    for field in self.current_template['fields']:
                        if field.get('field') in self.form_data:
                            filled_fields.append(field.get('headerText', field.get('field')))
                    
                    if filled_fields:
                        field_list = ", ".join(filled_fields)
                        return {
                            "type": "edit_request",
                            "message": f"I couldn't find '{field_name}' to edit. Available fields for editing are: {field_list}. Which field would you like to edit?",
                            "conversation_state": self.conversation_state,
                            "is_listening": True
                        }
                    else:
                        return {
                            "type": "error",
                            "message": "No fields have been filled yet. Please complete some fields first before editing.",
                            "conversation_state": self.conversation_state,
                            "is_listening": True
                        }
            return {
                "type": "error",
                "message": "Nothing to edit right now.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "another_value":
            if self.edit_mode and self.edit_type == 'request':
                # User wants to provide another value
                self.edit_type = 'general'
                current_value = self.form_data[self.edit_field_name]
                field_header = next((f.get('headerText', f.get('field', 'unknown')) for f in self.current_template['fields'] if f.get('field') == self.edit_field_name), self.edit_field_name)
                return {
                    "type": "edit_general",
                    "message": f"Okay, let's change the {field_header}. Current value is '{current_value}'. What's the new value?",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            return {
                "type": "error",
                "message": "No edit in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "change_spelling":
            if self.edit_mode and self.edit_type == 'request':
                # User wants to change spelling
                self.edit_type = 'spelling'
                self.spelling_mode = True
                current_value = self.form_data[self.edit_field_name]
                field_header = next((f.get('headerText', f.get('field', 'unknown')) for f in self.current_template['fields'] if f.get('field') == self.edit_field_name), self.edit_field_name)
                return {
                    "type": "edit_spelling",
                    "message": f"Let's fix the spelling of {field_header}. Current value is '{current_value}'. You can spell it letter by letter or say 'it's not X, it's Y'. What would you like to do?",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            return {
                "type": "error",
                "message": "No edit in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "list_options":
            if self.edit_mode and self.edit_type == 'request':
                field_type = self.edit_field_name
                if field_type in self.dropdown_options:
                    options = self.dropdown_options[field_type]
                    return {
                        "type": "list_options",
                        "message": f"Here are the options for {field_type}: {', '.join(options)}",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            return {
                "type": "error",
                "message": "No options available for listing.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "select_option":
            # Handle dropdown selection during form filling
            if self.conversation_state == "filling_form" and not self.edit_mode:
                current_field = self.current_template['fields'][self.current_field_index]
                field_name = current_field.get('field', 'unknown')
                field_type = current_field.get('dataType', 'String')
                validation_field_type = self._determine_field_type(field_name, field_type)
                dropdown_options = self.validator.dropdown_options.get(validation_field_type, [])
                
                if dropdown_options:
                    try:
                        option_index = int(param) - 1
                        if 0 <= option_index < len(dropdown_options):
                            selected_option = dropdown_options[option_index]
                            self.form_data[field_name] = selected_option
                            self.current_field_index += 1
                            
                            confirmation_message = f"Selected: {selected_option}"
                            
                            if self.current_field_index >= len(self.current_template['fields']):
                                return self._finish_form()
                            else:
                                # Get the next question
                                next_question = self._ask_current_question()
                                next_message = next_question["message"]
                                
                                # Combine confirmation and next question for audio
                                combined_message = f"{confirmation_message}. {next_message}"
                                
                                return {
                                    "type": "dropdown_selected",
                                    "message": combined_message,
                                    "next_question": next_message,
                                    "field_name": next_question["field_name"],
                                    "field_type": next_question["field_type"],
                                    "dropdown_options": next_question.get("dropdown_options", []),
                                    "conversation_state": self.conversation_state,
                                    "is_listening": True
                                }
                    except ValueError:
                        return {
                            "type": "error",
                            "message": "Please provide a valid option number.",
                            "conversation_state": self.conversation_state,
                            "is_listening": True
                        }
            
            # Handle dropdown selection during edit mode
            elif self.edit_mode and self.edit_type == 'request':
                try:
                    option_index = int(param) - 1
                    if 0 <= option_index < len(self.dropdown_options[self.edit_field_name]):
                        selected_option = self.dropdown_options[self.edit_field_name][option_index]
                        self.form_data[self.edit_field_name] = selected_option
                        self.edit_mode = False
                        self.edit_field_name = None
                        self.edit_type = None
                        return {
                            "type": "selected_option",
                            "message": f"Selected option: {selected_option}",
                            "conversation_state": self.conversation_state,
                            "is_listening": True
                        }
                except ValueError:
                    return {
                        "type": "error",
                        "message": "Please provide a valid option number.",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            return {
                "type": "error",
                "message": "No option selection in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "yes_no":
            if self.edit_mode and self.edit_type == 'request':
                if param.lower() in ['yes', 'no', 'yep', 'nope', 'yeah', 'nah', 'sure', 'not really']:
                    self.form_data[self.edit_field_name] = param.lower()
                    self.edit_mode = False
                    self.edit_field_name = None
                    self.edit_type = None
                    return {
                        "type": "yes_no_response",
                        "message": f"Received response: {param}",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            return {
                "type": "error",
                "message": "No yes/no response in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        elif command_type == "multiple_choice":
            if self.edit_mode and self.edit_type == 'request':
                if param.lower() in ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z']:
                    self.form_data[self.edit_field_name] = param.lower()
                    self.edit_mode = False
                    self.edit_field_name = None
                    self.edit_type = None
                    return {
                        "type": "multiple_choice_response",
                        "message": f"Received response: {param}",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            return {
                "type": "error",
                "message": "No multiple choice response in progress.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        return {
            "type": "error",
            "message": "Unknown command.",
            "conversation_state": self.conversation_state,
            "is_listening": True
        }

    def _select_template(self, user_input: str = None) -> dict:
        """Handle template selection"""
        if user_input is None:
            template_names = list(self.templates.keys())
            return {
                "type": "template_selection",
                "message": f"You have {len(template_names)} available templates. Please choose one by saying the template number or name.",
                "templates": template_names,
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        user_input = user_input.lower().strip()
        
        # Clean the input - remove common punctuation and extra spaces
        cleaned_input = user_input.replace('.', '').replace(',', '').replace('!', '').replace('?', '')
        
        # Try to match by number (including ordinal numbers)
        try:
            ordinal_to_number = {
                'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5,
                'sixth': 6, 'seventh': 7, 'eighth': 8, 'ninth': 9, 'tenth': 10,
                '1st': 1, '2nd': 2, '3rd': 3, '4th': 4, '5th': 5,
                '6th': 6, '7th': 7, '8th': 8, '9th': 9, '10th': 10
            }
            
            template_index = None
            
            # Check for ordinal words
            for ordinal, number in ordinal_to_number.items():
                if ordinal in cleaned_input:
                    template_index = number - 1
                    break
            
            # If no ordinal found, try direct number
            if template_index is None:
                template_index = int(cleaned_input) - 1
            
            template_names = list(self.templates.keys())
            if 0 <= template_index < len(template_names):
                selected_template = template_names[template_index]
                return self._start_template(selected_template)
        except ValueError:
            pass
        
        # Try to match by name
        for template_name in self.templates.keys():
            if template_name.lower() in cleaned_input or cleaned_input in template_name.lower():
                return self._start_template(template_name)
        
        return {
            "type": "error",
            "message": "Template not found. Please choose from the available templates.",
            "conversation_state": self.conversation_state,
            "is_listening": True
        }

    def _start_template(self, template_name: str) -> dict:
        """Start a specific template"""
        self.current_template = self.templates[template_name]
        self.current_field_index = 0
        self.form_data = {}
        self.conversation_state = "filling_form"
        
        # Get the first question to ask
        return self._ask_current_question()

    def _ask_current_question(self) -> dict:
        """Ask the current question"""
        if not self.current_template or self.current_field_index >= len(self.current_template['fields']):
            return self._finish_form()
        
        current_field = self.current_template['fields'][self.current_field_index]
        field_name = current_field.get('field', 'unknown')
        field_type = current_field.get('dataType', 'String')
        header_text = current_field.get('headerText', field_name)
        
        # Check if this is a dropdown field
        validation_field_type = self._determine_field_type(field_name, field_type)
        dropdown_options = self.validator.dropdown_options.get(validation_field_type, [])
        
        if dropdown_options:
            # This is a dropdown field - present concise message for speech, detailed for terminal
            spoken_message = f"Please select your {header_text.lower()}. You have {len(dropdown_options)} available options."
            options_list = "\n".join([f"  {i+1}. {option}" for i, option in enumerate(dropdown_options)])
            terminal_message = f"{spoken_message}\n📋 Available Options:\n{options_list}\nYou can say the option number or the option name."
            message = terminal_message  # For HTTP response, use the full message
        else:
            # Regular field
            message = f"Please provide your {header_text.lower()}."
        
        return {
            "type": "question",
            "message": message,
            "field_name": field_name,
            "field_type": validation_field_type,
            "dropdown_options": dropdown_options,
            "conversation_state": self.conversation_state,
            "is_listening": True
        }

    def _handle_form_input(self, user_input: str) -> dict:
        """Handle form field input"""
        if not self.current_template:
            return {
                "type": "error",
                "message": "No active form. Please select a template first.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        # Handle edit mode first
        if self.edit_mode:
            return self._handle_edit_input(user_input)
        
        if self.current_field_index >= len(self.current_template['fields']):
            return self._finish_form()
        
        current_field = self.current_template['fields'][self.current_field_index]
        field_name = current_field.get('field', 'unknown')
        field_type = current_field.get('dataType', 'String')
        header_text = current_field.get('headerText', field_name)
        
        # Log the current field being processed
        logger.info(f"Processing field: {field_name} ({field_type}) with input: '{user_input}'")
        
        # Check for minimum input length to prevent premature processing
        if len(user_input.strip()) < 2:
            return {
                "type": "validation_error",
                "message": f"Please provide a complete answer for {header_text}.",
                "field_name": field_name,
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        # Commands are already handled in process_input method
        
        # Check if this is a dropdown field and user provided a number
        validation_field_type = self._determine_field_type(field_name, field_type)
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
                    r'the\s+(\d+)(?:st|nd|rd|th)?\s+one',
                    r'option\s+(\d+)',
                    r'choice\s+(\d+)',
                    r'i\'ll\s+choose\s+(?:the\s+)?(\d+)(?:st|nd|rd|th)?',
                    r'i\s+choose\s+(?:the\s+)?(\d+)(?:st|nd|rd|th)?',
                    r'(\d+)(?:st|nd|rd|th)?\s+option',
                    r'(\d+)(?:st|nd|rd|th)?\s+choice',
                    r'(\d+)(?:st|nd|rd|th)?\s+one',
                    r'(\d+)(?:st|nd|rd|th)?',
                    r'(\d+)',
                    r'option\s+(\d+)',
                    r'third\s+option',
                    r'second\s+option',
                    r'first\s+option',
                    r'fourth\s+option',
                    r'fifth\s+option'
                ]
                
                # Handle special ordinal words first
                ordinal_words = {
                    'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5,
                    'sixth': 6, 'seventh': 7, 'eighth': 8, 'ninth': 9, 'tenth': 10
                }
                
                for word, number in ordinal_words.items():
                    if word in converted_input:
                        if 1 <= number <= len(dropdown_options):
                            selected_option = dropdown_options[number - 1]
                            break
                
                # If no ordinal word matched, try regex patterns
                if not selected_option:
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
                self.form_data[field_name] = selected_option
                self.current_field_index += 1
                
                confirmation_message = f"Selected: {selected_option}"
                
                if self.current_field_index >= len(self.current_template['fields']):
                    return self._finish_form()
                else:
                    # Get the next question
                    next_question = self._ask_current_question()
                    next_message = next_question["message"]
                    
                    # Combine confirmation and next question for audio
                    combined_message = f"{confirmation_message}. {next_message}"
                    
                    return {
                        "type": "dropdown_selected",
                        "message": combined_message,
                        "next_question": next_message,
                        "field_name": next_question["field_name"],
                        "field_type": next_question["field_type"],
                        "dropdown_options": next_question.get("dropdown_options", []),
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
            else:
                # Invalid dropdown selection
                return {
                    "type": "validation_error",
                    "message": f"Invalid selection for {header_text}. Please choose a valid option number or name.",
                    "field_name": field_name,
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        
        # Determine the appropriate field type for validation
        validation_field_type = self._determine_field_type(field_name, field_type)
        
        # Extract value using intent recognition
        extracted_value = self.validator.extract_field_value(user_input, validation_field_type)
        if not extracted_value:
            extracted_value = user_input
        
        logger.info(f"Extracted value: '{extracted_value}' for field type: {validation_field_type}")
        
        # Validate the value
        is_valid, result = self.validator.validate_field(extracted_value, validation_field_type)
        
        if not is_valid:
            logger.info(f"Validation failed: {result}")
            return {
                "type": "validation_error",
                "message": f"Invalid {header_text}: {result}. Please try again.",
                "field_name": field_name,
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        # Save the value
        self.form_data[field_name] = result
        logger.info(f"Saved field {field_name}: '{result}'")
        
        # Create confirmation message with options
        confirmation_message = f"Saved as: '{result}'."
        
        # Move to next field
        self.current_field_index += 1
        
        if self.current_field_index >= len(self.current_template['fields']):
            # All fields completed
            return {
                "type": "field_saved",
                "message": confirmation_message,
                "next_action": "form_complete",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        else:
            # Get the next question
            next_question = self._ask_current_question()
            next_message = next_question["message"]
            
            # Combine confirmation and next question for audio
            combined_message = f"{confirmation_message} {next_message}"
            
            return {
                "type": "field_saved",
                "message": combined_message,
                "next_question": next_message,
                "field_name": next_question["field_name"],
                "field_type": next_question["field_type"],
                "dropdown_options": next_question.get("dropdown_options", []),
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
    
    def _determine_field_type(self, field_name: str, data_type: str) -> str:
        """Determine the appropriate field type for validation based on field name and data type"""
        field_name_lower = field_name.lower()
        data_type_lower = data_type.lower()
        
        # Check for specific field types based on field name
        if any(keyword in field_name_lower for keyword in ['blood', 'bloodgroup', 'blood_type']):
            return 'blood_group'
        elif any(keyword in field_name_lower for keyword in ['allerg', 'allergy']):
            return 'allergies'
        elif any(keyword in field_name_lower for keyword in ['medication', 'medicine', 'medicines', 'drug']):
            return 'medications'
        elif any(keyword in field_name_lower for keyword in ['surgery', 'surgeries', 'operation', 'operations']):
            return 'surgeries'
        elif any(keyword in field_name_lower for keyword in ['history', 'medical_history', 'family']):
            return 'medical_history'
        elif any(keyword in field_name_lower for keyword in ['lifestyle', 'habits', 'habit']):
            return 'lifestyle'
        elif any(keyword in field_name_lower for keyword in ['name', 'fullname', 'firstname', 'lastname']):
            return 'name'
        elif any(keyword in field_name_lower for keyword in ['phone', 'mobile', 'cell', 'contact', 'number']):
            return 'phone'
        elif any(keyword in field_name_lower for keyword in ['email', 'mail']):
            return 'email'
        elif any(keyword in field_name_lower for keyword in ['age', 'years']):
            return 'age'
        elif any(keyword in field_name_lower for keyword in ['date', 'appointment_date']):
            return 'date'
        elif any(keyword in field_name_lower for keyword in ['time', 'appointment_time', 'preferred_time']):
            return 'time'
        elif any(keyword in field_name_lower for keyword in ['value', 'result', 'lab_value']):
            return 'lab_value'
        # Laboratory-specific field types
        elif any(keyword in field_name_lower for keyword in ['temperature', 'temp', 'fever']):
            return 'temperature'
        elif any(keyword in field_name_lower for keyword in ['blood_pressure', 'bp', 'pressure']):
            return 'blood_pressure'
        elif any(keyword in field_name_lower for keyword in ['heart_rate', 'pulse', 'bpm', 'beats']):
            return 'heart_rate'
        elif any(keyword in field_name_lower for keyword in ['weight', 'body_weight']):
            return 'weight'
        elif any(keyword in field_name_lower for keyword in ['height', 'body_height']):
            return 'height'
        elif any(keyword in field_name_lower for keyword in ['glucose', 'blood_sugar', 'sugar']):
            return 'glucose'
        elif any(keyword in field_name_lower for keyword in ['cholesterol', 'chol']):
            return 'cholesterol'
        elif any(keyword in field_name_lower for keyword in ['infection', 'infected', 'bacterial', 'viral', 'fungal']):
            return 'infection'
        elif any(keyword in field_name_lower for keyword in ['disease', 'condition', 'diagnosis', 'diagnosed']):
            return 'disease'
        elif any(keyword in field_name_lower for keyword in ['doctor', 'physician', 'doctorpreference']):
            return 'doctor_name'
        elif any(keyword in field_name_lower for keyword in ['preferred_time', 'prefer', 'favorite_time', 'best_time']):
            return 'preferred_time'
        elif any(keyword in field_name_lower for keyword in ['emergency_contact', 'emergency_person', 'emergency_name']):
            return 'emergency_contact'
        elif any(keyword in field_name_lower for keyword in ['emergency_phone', 'emergency_number', 'emergency_contact_phone']):
            return 'emergency_phone'
        
        # Dropdown field types
        elif any(keyword in field_name_lower for keyword in ['gender', 'sex']):
            return 'gender'
        elif any(keyword in field_name_lower for keyword in ['marital', 'marriage', 'relationship_status']):
            return 'marital_status'
        elif any(keyword in field_name_lower for keyword in ['education', 'degree', 'schooling']):
            return 'education_level'
        elif any(keyword in field_name_lower for keyword in ['employment', 'job', 'work', 'occupation']):
            return 'employment_status'
        elif any(keyword in field_name_lower for keyword in ['income', 'salary', 'earnings']):
            return 'income_level'
        elif any(keyword in field_name_lower for keyword in ['smoking', 'smoke', 'tobacco']):
            return 'smoking_status'
        elif any(keyword in field_name_lower for keyword in ['alcohol', 'drinking', 'beverage']):
            return 'alcohol_consumption'
        elif any(keyword in field_name_lower for keyword in ['exercise', 'workout', 'fitness', 'activity']):
            return 'exercise_frequency'
        elif any(keyword in field_name_lower for keyword in ['diet', 'nutrition', 'eating']):
            return 'diet_type'
        elif any(keyword in field_name_lower for keyword in ['sleep', 'rest']):
            return 'sleep_quality'
        elif any(keyword in field_name_lower for keyword in ['stress', 'anxiety', 'pressure']):
            return 'stress_level'
        elif any(keyword in field_name_lower for keyword in ['pain', 'discomfort']):
            return 'pain_level'
        elif any(keyword in field_name_lower for keyword in ['urgency', 'emergency', 'priority']):
            return 'urgency_level'
        elif any(keyword in field_name_lower for keyword in ['appointment_type', 'visit_type', 'consultation_type']):
            return 'appointment_type'
        elif any(keyword in field_name_lower for keyword in ['payment', 'billing', 'insurance_payment']):
            return 'payment_method'
        elif any(keyword in field_name_lower for keyword in ['language', 'tongue', 'speak']):
            return 'language_preference'
        elif any(keyword in field_name_lower for keyword in ['contact', 'communication', 'reach']):
            return 'contact_preference'
        elif any(keyword in field_name_lower for keyword in ['emergency_contact', 'emergency_relationship', 'contact_relationship']):
            return 'emergency_contact_relationship'
        elif any(keyword in field_name_lower for keyword in ['allergy_severity', 'allergy_level']):
            return 'allergy_severity'
        elif any(keyword in field_name_lower for keyword in ['medication_frequency', 'med_frequency', 'dosage_frequency']):
            return 'medication_frequency'
        elif any(keyword in field_name_lower for keyword in ['surgery_type', 'operation_type']):
            return 'surgery_type'
        elif any(keyword in field_name_lower for keyword in ['recovery', 'healing', 'improvement']):
            return 'recovery_status'
        elif any(keyword in field_name_lower for keyword in ['family_history', 'family_relationship', 'relative']):
            return 'family_history_relationship'
        elif any(keyword in field_name_lower for keyword in ['symptom_duration', 'duration', 'how_long']):
            return 'symptom_duration'
        elif any(keyword in field_name_lower for keyword in ['symptom_frequency', 'frequency', 'how_often']):
            return 'symptom_frequency'
        elif any(keyword in field_name_lower for keyword in ['medication_compliance', 'compliance', 'adherence']):
            return 'medication_compliance'
        elif any(keyword in field_name_lower for keyword in ['side_effects', 'side_effect', 'reaction']):
            return 'side_effects'
        elif any(keyword in field_name_lower for keyword in ['treatment_effectiveness', 'effectiveness', 'working']):
            return 'treatment_effectiveness'
        elif any(keyword in field_name_lower for keyword in ['quality_of_life', 'life_quality']):
            return 'quality_of_life'
        elif any(keyword in field_name_lower for keyword in ['mobility', 'movement', 'walking']):
            return 'mobility_level'
        elif any(keyword in field_name_lower for keyword in ['cognitive', 'thinking', 'memory']):
            return 'cognitive_function'
        elif any(keyword in field_name_lower for keyword in ['emotional', 'mood', 'feelings']):
            return 'emotional_wellbeing'
        elif any(keyword in field_name_lower for keyword in ['social_support', 'support', 'family_support']):
            return 'social_support'
        elif any(keyword in field_name_lower for keyword in ['financial', 'money', 'economic']):
            return 'financial_stress'
        elif any(keyword in field_name_lower for keyword in ['access_to_care', 'healthcare_access', 'care_access']):
            return 'access_to_care'
        elif any(keyword in field_name_lower for keyword in ['health_literacy', 'literacy', 'understanding']):
            return 'health_literacy'
        elif any(keyword in field_name_lower for keyword in ['technology', 'tech', 'digital']):
            return 'technology_comfort'
        elif any(keyword in field_name_lower for keyword in ['preferred_communication', 'communication_preference']):
            return 'preferred_communication'
        elif any(keyword in field_name_lower for keyword in ['cultural', 'ethnicity', 'background']):
            return 'cultural_background'
        elif any(keyword in field_name_lower for keyword in ['religious', 'religion', 'faith']):
            return 'religious_preference'
        elif any(keyword in field_name_lower for keyword in ['sexual_orientation', 'orientation', 'sexual']):
            return 'sexual_orientation'
        elif any(keyword in field_name_lower for keyword in ['disability', 'disabled', 'handicap']):
            return 'disability_status'
        elif any(keyword in field_name_lower for keyword in ['veteran', 'military', 'service']):
            return 'veteran_status'
        elif any(keyword in field_name_lower for keyword in ['serviceused', 'service_used', 'service used']):
            return 'service_used'
        elif any(keyword in field_name_lower for keyword in ['insurance', 'coverage', 'policy']):
            return 'insurance_type'
        elif any(keyword in field_name_lower for keyword in ['primary_care', 'pcp', 'family_doctor']):
            return 'primary_care_provider'
        elif any(keyword in field_name_lower for keyword in ['specialist', 'specialist_care']):
            return 'specialist_care'
        elif any(keyword in field_name_lower for keyword in ['emergency_room', 'er', 'emergency_visits', 'internal_notes']):
            return 'emergency_room_visits'
        elif any(keyword in field_name_lower for keyword in ['hospitalization', 'hospital', 'admitted']):
            return 'hospitalizations'
        elif any(keyword in field_name_lower for keyword in ['medication_count', 'number_of_medications', 'med_count']):
            return 'medication_count'
        elif any(keyword in field_name_lower for keyword in ['supplement', 'vitamin', 'herb']):
            return 'supplement_use'
        elif any(keyword in field_name_lower for keyword in ['alternative_medicine', 'alternative', 'complementary']):
            return 'alternative_medicine'
        elif any(keyword in field_name_lower for keyword in ['mental_health', 'psychiatric', 'psychological']):
            return 'mental_health_history'
        elif any(keyword in field_name_lower for keyword in ['substance', 'drug', 'alcohol_use']):
            return 'substance_use'
        elif any(keyword in field_name_lower for keyword in ['domestic_violence', 'abuse', 'violence']):
            return 'domestic_violence'
        elif any(keyword in field_name_lower for keyword in ['housing', 'home', 'residence']):
            return 'housing_status'
        elif any(keyword in field_name_lower for keyword in ['transportation', 'transport', 'travel']):
            return 'transportation'
        elif any(keyword in field_name_lower for keyword in ['food_security', 'food', 'hunger']):
            return 'food_security'
        elif any(keyword in field_name_lower for keyword in ['health_goals', 'goals', 'objectives']):
            return 'health_goals'
        elif any(keyword in field_name_lower for keyword in ['barriers', 'obstacles', 'challenges']):
            return 'barriers_to_care'
        elif any(keyword in field_name_lower for keyword in ['health_priorities', 'priorities', 'focus']):
            return 'health_priorities'
        
        # Complex data types
        elif any(keyword in field_name_lower for keyword in ['address', 'street', 'location']):
            return 'address'
        elif any(keyword in field_name_lower for keyword in ['emergency_contact', 'emergency_name', 'contact_name']):
            return 'emergency_contact'
        
        # Fall back to data type
        return data_type_lower

    def _handle_edit_input(self, user_input: str) -> dict:
        """Handle input during edit mode"""
        if self.edit_type == 'request':
            # User is in edit request mode - they need to choose edit type or specify field
            command, param = self.validator.recognize_command(user_input)
            
            if command == 'another_value':
                # User wants to provide another value
                self.edit_type = 'general'
                current_value = self.form_data[self.edit_field_name]
                field_header = next((f.get('headerText', f.get('field', 'unknown')) for f in self.current_template['fields'] if f.get('field') == self.edit_field_name), self.edit_field_name)
                return {
                    "type": "edit_general",
                    "message": f"Okay, let's change the {field_header}. Current value is '{current_value}'. What's the new value?",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            
            elif command == 'change_spelling':
                # User wants to change spelling
                self.edit_type = 'spelling'
                self.spelling_mode = True
                current_value = self.form_data[self.edit_field_name]
                field_header = next((f.get('headerText', f.get('field', 'unknown')) for f in self.current_template['fields'] if f.get('field') == self.edit_field_name), self.edit_field_name)
                return {
                    "type": "edit_spelling",
                    "message": f"Let's fix the spelling of {field_header}. Current value is '{current_value}'. You can spell it letter by letter or say 'it's not X, it's Y'. What would you like to do?",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            
            else:
                # User might be specifying a field name to edit
                # Try to find the field they want to edit
                for field in self.current_template['fields']:
                    field_header = field.get('headerText', field.get('field', '')).lower()
                    field_field = field.get('field', '').lower()
                    
                    if (user_input.lower() in field_header or 
                        user_input.lower() in field_field or 
                        field_header in user_input.lower() or 
                        field_field in user_input.lower()):
                        
                        if field.get('field') in self.form_data:
                            self.edit_field_name = field.get('field')
                            current_value = self.form_data[self.edit_field_name]
                            field_header = field.get('headerText', field.get('field'))
                            
                            return {
                                "type": "edit_request",
                                "message": f"I found the {field_header} field. Current value is '{current_value}'. Would you like to provide another value or change the spelling?",
                                "conversation_state": self.conversation_state,
                                "is_listening": True
                            }
                
                # If no field found, list available fields
                filled_fields = []
                for field in self.current_template['fields']:
                    if field.get('field') in self.form_data:
                        filled_fields.append(field.get('headerText', field.get('field')))
                
                if filled_fields:
                    field_list = ", ".join(filled_fields)
                    return {
                        "type": "edit_request",
                        "message": f"I couldn't find '{user_input}' to edit. Available fields for editing are: {field_list}. Which field would you like to edit?",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
                else:
                    return {
                        "type": "error",
                        "message": "No fields have been filled yet. Please complete some fields first before editing.",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
        
        elif self.edit_type == 'spelling':
            if self.spelling_mode:
                # Append the new letter to the current spelling
                self.current_spelling += user_input.strip()
                return {
                    "type": "spell_letter_input",
                    "message": f"You've spelled {self.current_spelling}. Say 'it's not X, it's Y' to correct, or continue spelling.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            else:
                # Spell correction command
                spell_correction_match = re.search(self.validator.commands['spell_correction'], user_input.lower())
                if spell_correction_match:
                    wrong_word = spell_correction_match.group(1).strip()
                    correct_word = spell_correction_match.group(2).strip()
                    # Apply the correction
                    current_value = self.form_data[self.edit_field_name]
                    corrected_value = current_value.replace(wrong_word, correct_word)
                    self.form_data[self.edit_field_name] = corrected_value
                    self.edit_mode = False
                    self.edit_field_name = None
                    self.edit_type = None
                    self.spelling_mode = False
                    self.current_spelling = ""
                    return {
                        "type": "spell_correction_input",
                        "message": f"Corrected! The {self.edit_field_name} is now '{corrected_value}'.",
                        "conversation_state": self.conversation_state,
                        "is_listening": True
                    }
                else:
                    # If not a spell correction command, assume it's the new value
                    # Validate and save the new value
                    field_type = self._determine_field_type_for_edit(self.edit_field_name)
                    is_valid, result = self.validator.validate_field(user_input, field_type)
                    if is_valid:
                        self.form_data[self.edit_field_name] = result
                        self.edit_mode = False
                        self.edit_field_name = None
                        self.edit_type = None
                        self.spelling_mode = False
                        self.current_spelling = ""
                        return {
                            "type": "edit_field_input",
                            "message": f"Updated! The {self.edit_field_name} is now '{result}'.",
                            "conversation_state": self.conversation_state,
                            "is_listening": True
                        }
                    else:
                        return {
                            "type": "validation_error",
                            "message": f"Invalid input: {result}. Please try again.",
                            "conversation_state": self.conversation_state,
                            "is_listening": True
                        }
        elif self.edit_type == 'field':
            # If in field edit mode, validate and save the new value
            field_type = self._determine_field_type_for_edit(self.edit_field_name)
            is_valid, result = self.validator.validate_field(user_input, field_type)
            if is_valid:
                self.form_data[self.edit_field_name] = result
                self.edit_mode = False
                self.edit_field_name = None
                self.edit_type = None
                return {
                    "type": "edit_field_input",
                    "message": f"Updated! The {self.edit_field_name} is now '{result}'.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            else:
                return {
                    "type": "validation_error",
                    "message": f"Invalid input: {result}. Please try again.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        elif self.edit_type == 'general':
            # If in general edit mode, validate and save the new value
            field_type = self._determine_field_type_for_edit(self.edit_field_name)
            is_valid, result = self.validator.validate_field(user_input, field_type)
            if is_valid:
                self.form_data[self.edit_field_name] = result
                self.edit_mode = False
                self.edit_field_name = None
                self.edit_type = None
                return {
                    "type": "edit_general_input",
                    "message": f"Updated! The {self.edit_field_name} is now '{result}'.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
            else:
                return {
                    "type": "validation_error",
                    "message": f"Invalid input: {result}. Please try again.",
                    "conversation_state": self.conversation_state,
                    "is_listening": True
                }
        return {
            "type": "error",
            "message": "Edit mode not active.",
            "conversation_state": self.conversation_state,
            "is_listening": True
        }
    
    def _determine_field_type_for_edit(self, field_name: str) -> str:
        """Determine field type for edit validation"""
        # Find the field in the current template
        for field in self.current_template['fields']:
            if field.get('field') == field_name:
                return self._determine_field_type(field_name, field.get('dataType', 'String'))
        return 'string'  # Default fallback

    def _finish_form(self) -> dict:
        """Finish the form and save data"""
        if not self.current_template:
            return {
                "type": "error",
                "message": "No active form to finish.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        # Save form data to JSON
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        template_name = self.current_template['name']
        filename = f"form_data_{template_name.replace(' ', '_')}_{timestamp}.json"
        
        # Create json_outputs folder if it doesn't exist
        json_outputs_dir = "json_outputs"
        if not os.path.exists(json_outputs_dir):
            os.makedirs(json_outputs_dir)
        
        # Save file in json_outputs folder
        filepath = os.path.join(json_outputs_dir, filename)
        
        form_data = {
            "template": template_name,
            "timestamp": timestamp,
            "data": self.form_data
        }
        
        try:
            with open(filepath, 'w') as f:
                json.dump(form_data, f, indent=2)
            
            # Reset form state
            self.current_template = None
            self.current_field_index = 0
            self.form_data = {}
            self.conversation_state = "choosing_action"
            
            return {
                "type": "form_completed",
                "message": f"Thank you for your cooperation! Your form has been filled successfully and saved as {filepath}. Would you like to fill another form or chat?",
                "filename": filepath,
                "conversation_state": self.conversation_state,
                "is_listening": True
            }
        
        except Exception as e:
            logger.error(f"Error saving form data: {e}")
            return {
                "type": "error",
                "message": "Error saving form data. Please try again.",
                "conversation_state": self.conversation_state,
                "is_listening": True
            }

    def _handle_general_conversation(self, user_input: str) -> dict:
        """Handle general conversation"""
        responses = [
            "That's interesting! Tell me more.",
            "I understand. How can I help you with that?",
            "That sounds great! Is there anything specific you'd like to discuss?",
            "I'm here to help! What else would you like to talk about?",
            "That's a good point. Would you like to fill out a form instead?"
        ]
        
        import random
        response = random.choice(responses)
        
        return {
            "type": "general_chat",
            "message": response,
            "conversation_state": self.conversation_state,
            "is_listening": True
        }

# Global session storage
sessions = {}

class A_TALK_HTTPHandler(BaseHTTPRequestHandler):
    """HTTP request handler for A-TALK"""
    
    def do_GET(self):
        """Handle GET requests"""
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            
            # Read and serve the HTML file
            try:
                with open('templates/a_talk.html', 'r', encoding='utf-8') as f:
                    html_content = f.read()
                self.wfile.write(html_content.encode('utf-8'))
            except FileNotFoundError:
                self.wfile.write(b"Error: templates/a_talk.html not found")
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")
    
    def do_POST(self):
        """Handle POST requests"""
        if self.path == '/api/process':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.end_headers()
            
            try:
                content_length = int(self.headers['Content-Length'])
                post_data = self.rfile.read(content_length)
                data = json.loads(post_data.decode('utf-8'))
                
                user_input = data.get('input', '').strip()
                session_id = data.get('session_id', 'default')
                
                if not user_input:
                    response = {
                        "type": "error",
                        "message": "No input provided",
                        "conversation_state": "waiting_for_wake",
                        "is_listening": True
                    }
                else:
                    # Get or create session
                    if session_id not in sessions:
                        sessions[session_id] = A_TALK_Session(session_id)
                    
                    session_obj = sessions[session_id]
                    response = session_obj.process_input(user_input)
                
                self.wfile.write(json.dumps(response).encode('utf-8'))
                
            except Exception as e:
                logger.error(f"Error processing request: {e}")
                error_response = {
                    "type": "error",
                    "message": "An error occurred. Please try again.",
                    "conversation_state": "waiting_for_wake",
                    "is_listening": True
                }
                self.wfile.write(json.dumps(error_response).encode('utf-8'))
        
        elif self.path == '/api/templates':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            
            try:
                session_id = 'default'
                if session_id not in sessions:
                    sessions[session_id] = A_TALK_Session(session_id)
                
                session_obj = sessions[session_id]
                templates = list(session_obj.templates.keys())
                
                response = {
                    "templates": templates,
                    "count": len(templates)
                }
                
                self.wfile.write(json.dumps(response).encode('utf-8'))
                
            except Exception as e:
                logger.error(f"Error getting templates: {e}")
                error_response = {"error": "An error occurred"}
                self.wfile.write(json.dumps(error_response).encode('utf-8'))
        
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")
    
    def do_OPTIONS(self):
        """Handle CORS preflight requests"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
    def log_message(self, format, *args):
        """Custom logging"""
        logger.info(f"HTTP {format % args}")

def run_server(port=5000):
    """Run the A-TALK server"""
    server_address = ('', port)
    httpd = HTTPServer(server_address, A_TALK_HTTPHandler)
    
    print(f"🎤 A-TALK: Standalone Server Starting...")
    print("=" * 60)
    print(f"🌐 Server running on http://localhost:{port}")
    print(f"📱 Open http://localhost:{port} in your browser")
    print("=" * 60)
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Shutting down A-TALK server...")
        httpd.shutdown()

if __name__ == '__main__':
    print("🎤 A-TALK: Standalone Voice/Form Assistant")
    print("=" * 60)

    # Check dependencies
    if not VOSK_AVAILABLE:
        print("⚠️ Vosk not available - voice features limited")

    if not PYTTSX3_AVAILABLE:
        print("⚠️ pyttsx3 not available - TTS features limited")

    print("🚀 Starting standalone server...")
    run_server(5000) 