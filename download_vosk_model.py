#!/usr/bin/env python3
"""
Download Vosk Model Script
Downloads the Vosk model for offline speech recognition.
"""

import os
import sys
import urllib.request
import zipfile
import shutil

def download_vosk_model():
    """Download Vosk model for offline speech recognition"""
    print("🎤 Downloading Vosk Model for Offline Speech Recognition")
    print("=" * 60)
    
    # Model URL and details
    model_url = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
    model_name = "vosk-model-small-en-us-0.15"
    zip_file = f"{model_name}.zip"
    models_dir = "models"
    
    # Create models directory if it doesn't exist
    if not os.path.exists(models_dir):
        os.makedirs(models_dir)
        print(f"✅ Created directory: {models_dir}")
    
    # Check if model already exists
    model_path = os.path.join(models_dir, model_name)
    if os.path.exists(model_path):
        print(f"✅ Vosk model already exists at: {model_path}")
        return True
    
    try:
        print(f"📥 Downloading Vosk model from: {model_url}")
        print("⏳ This may take a few minutes...")
        
        # Download the model
        urllib.request.urlretrieve(model_url, zip_file)
        print(f"✅ Downloaded: {zip_file}")
        
        # Extract the model
        print("📦 Extracting model...")
        with zipfile.ZipFile(zip_file, 'r') as zip_ref:
            zip_ref.extractall(".")
        
        # Move to models directory
        if os.path.exists(model_name):
            if os.path.exists(model_path):
                shutil.rmtree(model_path)
            shutil.move(model_name, model_path)
            print(f"✅ Model moved to: {model_path}")
        
        # Clean up zip file
        if os.path.exists(zip_file):
            os.remove(zip_file)
            print(f"🧹 Cleaned up: {zip_file}")
        
        print("🎉 Vosk model downloaded successfully!")
        print(f"📁 Model location: {model_path}")
        return True
        
    except Exception as e:
        print(f"❌ Error downloading Vosk model: {e}")
        print("\n🔧 Manual Download Instructions:")
        print("1. Visit: https://alphacephei.com/vosk/models")
        print("2. Download: vosk-model-small-en-us-0.15.zip")
        print("3. Extract to: models/vosk-model-small-en-us-0.15/")
        return False

def main():
    """Main function"""
    success = download_vosk_model()
    
    if success:
        print("\n✅ Vosk model is ready for offline speech recognition!")
        print("🚀 You can now run: python enhanced_voice_agent.py")
    else:
        print("\n❌ Failed to download Vosk model")
        print("Please follow the manual instructions above.")

if __name__ == "__main__":
    main() 