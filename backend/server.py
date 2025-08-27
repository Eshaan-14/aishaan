import os
import json
import requests
import re
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
import firebase_admin
from firebase_admin import credentials, firestore
import google.generativeai as genai


load_dotenv()

try:
    
    cred = credentials.Certificate("aishaan-firebase-adminsdk.json") 
    firebase_admin.initialize_app(cred)
    print("Firebase Admin SDK initialized successfully.")
except Exception as e:
    # This handles cases where the app is reloaded; prevents re-initialization error.
    if not firebase_admin._apps:
        print(f"Error initializing Firebase Admin SDK: {e}")
    else:
        print("Firebase Admin SDK already initialized.")


db = firestore.client()
app = Flask(__name__)
CORS(app)

USER_ID = "user_123"  # Replace with actual user ID or authentication mechanism

def parse_whatsapp_chat(file_content):
    """
    Parses WhatsApp chat export data into a structured list of messages.
    Assumes a formate like: [DD/MM/YYYY, HH:MM] Sender: Message

    """
    pattern= re.compile(r'^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s(\d{1,2}:\d{2}(?::\d{2})?\s?[AP]?M?)\]\s([^:]+):\s(.+)')

    lines = file_content.split('\n')
    chat_data = []
    
    for line in lines:
        match = pattern.match(line)
        if match:
            sender = match.group(3).strip()
            message = match.group(4).strip()
            chat_data.append({"sender": sender, "message": message})
        elif chat_data:
            # Handle multiline messages
            chat_data[-1]["message"] += "\n" + line.strip()
    return chat_data

def generate_bot_response(persona_data, user_message):
    """
    Generates a bot response using the official Google Gemini SDK.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')

    prompt = f"""You are a chatbot. Your persona is based on the following chat history excerpts.
    Analyze the style, tone, and common phrases from this data to respond authentically.

    Persona Data:
    {json.dumps(persona_data, indent=2)}

    ---
    Now, respond to the following user message in a manner consistent with the persona:
    User: "{user_message}"
    Bot:"""

    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        # The SDK handles many errors, but this will catch others
        print(f"Gemini API request failed: {e}")
        return "Sorry, I encountered an error trying to connect to the AI service."


# API endpoints

@app.route('/upload-chat', methods=['POST'])
def upload_chat():
    """
    Endpoint to upload and parse WhatsApp chat file.
    """
    if 'chatfile' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400
    file = request.files['chatfile']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    if file:
        file_content = file.read().decode('utf-8')
        parsed_data = parse_whatsapp_chat(file_content)
        
        if not parsed_data:
            return jsonify({"error": "Failed to parse chat data. Please ensure the file format is correct."}), 400
         
        try:
            doc_ref = db.collection('personas').document(USER_ID)
            doc_ref.set({"chat_history": parsed_data})
            return jsonify({"message": "Chat data uploaded and parsed successfully for {USERID}"}), 200
        except Exception as e:
            return jsonify({"error": f"Failed to save data to Firestore: {e}"}), 500
        
    return jsonify({"error": "Unknown error occurred"}), 500

@app.route('/chat', methods=['POST'])
def chat():
    """
    Endpoint to handle chat messages and generate bot responses.
    """
    data = request.json
    user_message = data.get('message', '').strip()
    print(f"Received message: '{user_message}'")
    if not user_message:
        return jsonify({"error": "Message is required"}), 400
    
    try:
        doc_ref = db.collection('personas').document(USER_ID)
        doc = doc_ref.get()
        print(f"Received message:2 '{user_message}'")
        if not doc.exists:
            return jsonify({"error": "No persona data found. Please upload chat history first."}), 404
        persona_data = doc.to_dict().get('chat_history', [])
        

        print(f"Received message:3 '{persona_data}'")
        persona_sample = persona_data[:50] # Use a sample of 50 messages for the prompt

        bot_message = generate_bot_response(persona_sample, user_message)
        print(f"Received this is the sample: '{persona_sample}'")
        return jsonify({"response": bot_message})
    except Exception as e:
        return jsonify({"error": f"Failed to retrieve persona data: {e}"}), 500
    
if __name__ == '__main__':
    app.run(debug=True, port=5001)